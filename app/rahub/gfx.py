"""Drawing helpers on top of an SDL2 renderer: cached text, rounded shapes, images."""
import ctypes
import os
import queue
import threading
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

import sdl2
import sdl2.sdlttf as ttf
from PIL import Image, ImageDraw, ImageFilter, ImageOps


class LRU(OrderedDict):
    """Texture cache that destroys textures it evicts."""

    def __init__(self, limit):
        super().__init__()
        self.limit = limit

    def get(self, key):
        val = super().get(key)
        if val is not None:
            self.move_to_end(key)
        return val

    def put(self, key, val):
        self[key] = val
        self.move_to_end(key)
        while len(self) > self.limit:
            _k, old = self.popitem(last=False)
            if old and old[0]:
                sdl2.SDL_DestroyTexture(old[0])

    def clear_all(self):
        for v in self.values():
            if v and v[0]:
                sdl2.SDL_DestroyTexture(v[0])
        self.clear()


class Gfx:
    def __init__(self, renderer, font_dir, width, height):
        self.r = renderer
        self.w, self.h = width, height
        self.font_dir = font_dir
        self.fonts = {}
        self.glyph_fonts = {}  # (character, weight) -> font key that has it
        self.text_cache = LRU(600)
        self.shape_cache = {}
        self.clip_stack = []
        self.images = None  # ImageCache, set by the app
        self.alpha = 1.0  # global fade for screen transitions

    # ---------- colors ----------
    def _set_color(self, color):
        r, g, b = color[0], color[1], color[2]
        a = color[3] if len(color) > 3 else 255
        sdl2.SDL_SetRenderDrawColor(self.r, r, g, b, int(a * self.alpha))

    # ---------- fonts & text ----------
    FONT_FILES = {
        "regular": "NotoSans-Regular.ttf",
        "medium": "NotoSans-Medium.ttf",
        "bold": "NotoSans-Bold.ttf",
        "symbol": "NotoSansSymbols2-Regular.ttf",
        "emoji": "NotoEmoji-Regular.ttf",
    }
    FALLBACKS = ("symbol", "emoji")  # tried in order for characters the main font lacks
    INVISIBLE = {0xFE0E, 0xFE0F, 0x200D}  # emoji style selectors and joiners: nothing to draw

    def _font_for(self, ch, weight):
        """Which font draws this character: weight, a fallback, or None (left out)."""
        key = (ch, weight)
        hit = self.glyph_fonts.get(key)
        if hit is not None or key in self.glyph_fonts:
            return hit
        code = ord(ch)
        pick = None
        if code not in self.INVISIBLE:
            for k in (weight,) + self.FALLBACKS:
                if ttf.TTF_GlyphIsProvided32(self.font(20, k), code):
                    pick = k
                    break
        self.glyph_fonts[key] = pick
        return pick

    def runs(self, s, weight):
        """Splits s into [(text, font key)] so each piece is drawn by a font that has it.
        Plain text (the usual case) comes back as a single run."""
        if s.isascii():
            return [(s, weight)]
        out = []
        for ch in s:
            k = self._font_for(ch, weight)
            if k is None:
                continue
            if out and out[-1][1] == k:
                out[-1] = (out[-1][0] + ch, k)
            else:
                out.append((ch, k))
        return out

    def font(self, size, weight="regular"):
        key = (weight, size)
        f = self.fonts.get(key)
        if f is None:
            path = os.path.join(self.font_dir, self.FONT_FILES[weight]).encode()
            f = ttf.TTF_OpenFont(path, size)
            if not f:
                raise RuntimeError("font load failed: %s" % ttf.TTF_GetError())
            self.fonts[key] = f
        return f

    def text_size(self, s, size, weight="regular"):
        if not s:
            return 0, 0
        tw = th = 0
        w, h = ctypes.c_int(), ctypes.c_int()
        for part, k in self.runs(s, weight):
            ttf.TTF_SizeUTF8(self.font(size, k), part.encode("utf-8"), ctypes.byref(w), ctypes.byref(h))
            tw += w.value
            th = max(th, h.value)
        return tw, th

    def fit(self, s, size, weight, max_w):
        """Shorten s with an ellipsis so it fits in max_w pixels."""
        if max_w is None or self.text_size(s, size, weight)[0] <= max_w:
            return s
        lo, hi = 0, len(s)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.text_size(s[:mid].rstrip() + "…", size, weight)[0] <= max_w:
                lo = mid
            else:
                hi = mid - 1
        return s[:lo].rstrip() + "…"

    def wrap(self, s, size, weight, max_w, max_lines=None):
        words, lines, cur = (s or "").split(), [], ""
        for word in words:
            trial = (cur + " " + word).strip()
            if self.text_size(trial, size, weight)[0] <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        if max_lines and len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = self.fit(lines[-1] + " …", size, weight, max_w)
        return lines

    def _text_tex(self, s, size, weight, color):
        key = (s, size, weight, tuple(color[:3]))
        hit = self.text_cache.get(key)
        if hit:
            return hit
        c = sdl2.SDL_Color(color[0], color[1], color[2], 255)
        surf = self._render_runs(self.runs(s, weight), size, c)
        if not surf:
            return (None, 0, 0)
        tex = sdl2.SDL_CreateTextureFromSurface(self.r, surf)
        w, h = surf.contents.w, surf.contents.h
        sdl2.SDL_FreeSurface(surf)
        val = (tex, w, h)
        self.text_cache.put(key, val)
        return val

    def _render_runs(self, runs, size, c):
        """One surface for the whole string; pieces from different fonts sit on a shared baseline."""
        if not runs:
            return None
        if len(runs) == 1:
            return ttf.TTF_RenderUTF8_Blended(self.font(size, runs[0][1]), runs[0][0].encode("utf-8"), c)
        parts = []
        for part, k in runs:
            f = self.font(size, k)
            sf = ttf.TTF_RenderUTF8_Blended(f, part.encode("utf-8"), c)
            if sf:
                parts.append((sf, ttf.TTF_FontAscent(f)))
        if not parts:
            return None
        asc = max(a for _sf, a in parts)
        w = sum(sf.contents.w for sf, _a in parts)
        h = max(asc - a + sf.contents.h for sf, a in parts)
        out = sdl2.SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, sdl2.SDL_PIXELFORMAT_ARGB8888)
        x = 0
        for sf, a in parts:
            sdl2.SDL_SetSurfaceBlendMode(sf, sdl2.SDL_BLENDMODE_NONE)  # pieces don't overlap: copy as-is
            sdl2.SDL_BlitSurface(sf, None, out, sdl2.SDL_Rect(x, asc - a, sf.contents.w, sf.contents.h))
            x += sf.contents.w
            sdl2.SDL_FreeSurface(sf)
        return out

    def text(self, s, x, y, size=24, color=(255, 255, 255), weight="regular", align="left",
             max_w=None, valign="top"):
        """Draw text; returns its width."""
        if not s:
            return 0
        s = self.fit(str(s), size, weight, max_w)
        tex, w, h = self._text_tex(s, size, weight, color)
        if not tex:
            return 0
        if align == "center":
            x -= w // 2
        elif align == "right":
            x -= w
        if valign == "middle":
            y -= h // 2
        a = color[3] if len(color) > 3 else 255
        sdl2.SDL_SetTextureAlphaMod(tex, int(a * self.alpha))
        sdl2.SDL_RenderCopy(self.r, tex, None, sdl2.SDL_Rect(int(x), int(y), w, h))
        return w

    def text_lines(self, lines, x, y, size, color, weight="regular", line_h=None, align="left"):
        line_h = line_h or int(size * 1.35)
        for i, line in enumerate(lines):
            self.text(line, x, y + i * line_h, size, color, weight, align)
        return len(lines) * line_h

    # ---------- shapes ----------
    def rect(self, x, y, w, h, color):
        if w <= 0 or h <= 0:
            return
        self._set_color(color)
        sdl2.SDL_RenderFillRect(self.r, sdl2.SDL_Rect(int(x), int(y), int(w), int(h)))

    def _pil_texture(self, im):
        im = im.convert("RGBA")
        w, h = im.size
        data = im.tobytes()
        buf = ctypes.create_string_buffer(data, len(data))
        surf = sdl2.SDL_CreateRGBSurfaceWithFormatFrom(buf, w, h, 32, w * 4, sdl2.SDL_PIXELFORMAT_RGBA32)
        tex = sdl2.SDL_CreateTextureFromSurface(self.r, surf)
        sdl2.SDL_FreeSurface(surf)
        sdl2.SDL_SetTextureBlendMode(tex, sdl2.SDL_BLENDMODE_BLEND)
        return tex

    def _circle_tex(self, r, ring=0):
        key = ("circle", r, ring)
        tex = self.shape_cache.get(key)
        if tex is None:
            ss = 4
            size = 2 * r * ss
            im = Image.new("L", (size, size), 0)
            d = ImageDraw.Draw(im)
            d.ellipse((0, 0, size - 1, size - 1), fill=255)
            if ring:
                t = ring * ss
                d.ellipse((t, t, size - 1 - t, size - 1 - t), fill=0)
            im = im.resize((2 * r, 2 * r), Image.LANCZOS)
            white = Image.new("RGBA", im.size, (255, 255, 255, 0))
            white.putalpha(im)
            tex = self._pil_texture(white)
            self.shape_cache[key] = tex
        return tex

    def _corners(self, tex, x, y, w, h, r, color):
        a = color[3] if len(color) > 3 else 255
        sdl2.SDL_SetTextureColorMod(tex, color[0], color[1], color[2])
        sdl2.SDL_SetTextureAlphaMod(tex, int(a * self.alpha))
        x, y, w, h = int(x), int(y), int(w), int(h)
        for sx, sy, dx, dy in ((0, 0, x, y), (r, 0, x + w - r, y), (0, r, x, y + h - r), (r, r, x + w - r, y + h - r)):
            sdl2.SDL_RenderCopy(self.r, tex, sdl2.SDL_Rect(sx, sy, r, r), sdl2.SDL_Rect(dx, dy, r, r))

    def rrect(self, x, y, w, h, r, color):
        x, y, w, h = int(x), int(y), int(w), int(h)
        r = int(max(0, min(r, w // 2, h // 2)))
        if w <= 0 or h <= 0:
            return
        if r == 0:
            return self.rect(x, y, w, h, color)
        self._corners(self._circle_tex(r), x, y, w, h, r, color)
        self.rect(x + r, y, w - 2 * r, h, color)
        self.rect(x, y + r, r, h - 2 * r, color)
        self.rect(x + w - r, y + r, r, h - 2 * r, color)

    def ring(self, x, y, w, h, r, t, color):
        """Rounded outline of thickness t."""
        x, y, w, h = int(x), int(y), int(w), int(h)
        r = int(max(t, min(r, w // 2, h // 2)))
        self._corners(self._circle_tex(r, ring=t), x, y, w, h, r, color)
        self.rect(x + r, y, w - 2 * r, t, color)
        self.rect(x + r, y + h - t, w - 2 * r, t, color)
        self.rect(x, y + r, t, h - 2 * r, color)
        self.rect(x + w - t, y + r, t, h - 2 * r, color)

    def circle(self, cx, cy, r, color):
        self.rrect(cx - r, cy - r, 2 * r, 2 * r, r, color)

    def vgradient(self, x, y, w, h, top, bottom):
        key = ("grad", tuple(top), tuple(bottom))
        tex = self.shape_cache.get(key)
        if tex is None:
            im = Image.new("RGBA", (1, 256))
            for i in range(256):
                t = i / 255
                im.putpixel((0, i), tuple(int(top[k] + (bottom[k] - top[k]) * t) for k in range(4)))
            tex = self._pil_texture(im)
            self.shape_cache[key] = tex
        sdl2.SDL_SetTextureAlphaMod(tex, int(255 * self.alpha))
        sdl2.SDL_RenderCopy(self.r, tex, None, sdl2.SDL_Rect(int(x), int(y), int(w), int(h)))

    def progress(self, x, y, w, h, frac, bg, fg, fg2=None):
        self.rrect(x, y, w, h, h // 2, bg)
        frac = max(0.0, min(1.0, frac or 0))
        if frac > 0:
            fw = max(h, int(w * frac))
            self.rrect(x, y, fw, h, h // 2, fg)

    # ---------- clipping ----------
    def push_clip(self, x, y, w, h):
        self.clip_stack.append((int(x), int(y), int(w), int(h)))
        sdl2.SDL_RenderSetClipRect(self.r, sdl2.SDL_Rect(int(x), int(y), int(w), int(h)))

    def pop_clip(self):
        self.clip_stack.pop()
        if self.clip_stack:
            sdl2.SDL_RenderSetClipRect(self.r, sdl2.SDL_Rect(*self.clip_stack[-1]))
        else:
            sdl2.SDL_RenderSetClipRect(self.r, None)

    def pil_texture(self, im):
        """Make a texture from a Pillow image (caller keeps it and frees it with free())."""
        return self._pil_texture(im)

    def blit(self, tex, x, y, w, h, angle=0.0):
        sdl2.SDL_SetTextureAlphaMod(tex, int(255 * self.alpha))
        dst = sdl2.SDL_Rect(int(x), int(y), int(w), int(h))
        if angle:
            sdl2.SDL_RenderCopyEx(self.r, tex, None, dst, angle, None, sdl2.SDL_FLIP_NONE)
        else:
            sdl2.SDL_RenderCopy(self.r, tex, None, dst)

    @staticmethod
    def free(tex):
        if tex:
            sdl2.SDL_DestroyTexture(tex)

    # ---------- images ----------
    def image(self, path, x, y, w, h, mode="", placeholder=None, radius=0):
        """Draw a remote RA media image (e.g. /Images/123.png), loading it in the background.
        Returns True when the image was drawn."""
        tex = self.images.get(path, int(w), int(h), mode, radius) if path else None
        if tex:
            sdl2.SDL_SetTextureAlphaMod(tex, int(255 * self.alpha))
            sdl2.SDL_RenderCopy(self.r, tex, None, sdl2.SDL_Rect(int(x), int(y), int(w), int(h)))
            return True
        if placeholder:
            if "circle" in mode:
                self.circle(x + w / 2, y + h / 2, min(w, h) // 2, placeholder)
            else:
                self.rrect(x, y, w, h, radius or 8, placeholder)
        return False


class ImageCache:
    """Downloads RA media to disk and turns it into textures, without blocking drawing."""

    def __init__(self, gfx, client, cache_dir):
        self.gfx = gfx
        self.client = client
        self.dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.tex = LRU(260)
        self.pending = set()
        self.failed = set()
        self.ready = queue.Queue()
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.lock = threading.Lock()

    def local_path(self, path):
        return os.path.join(self.dir, path.strip("/").replace("/", "_"))

    def get(self, path, w, h, mode, radius=0):
        key = (path, w, h, mode, radius)
        hit = self.tex.get(key)
        if hit:
            return hit[0]
        if key not in self.pending and key not in self.failed:
            self.pending.add(key)
            self.pool.submit(self._load, key)
        return None

    def _load(self, key):
        path, w, h, mode, radius = key
        try:
            local = self.local_path(path)
            if not os.path.exists(local):
                data = self.client.media(path)
                tmp = local + ".part"
                with open(tmp, "wb") as f:
                    f.write(data)
                os.replace(tmp, local)
            im = Image.open(local).convert("RGBA")
            if "cover" in mode:
                im = ImageOps.fit(im, (w, h), Image.LANCZOS)
            elif "contain" in mode:
                im.thumbnail((w, h), Image.LANCZOS)
                canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                canvas.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
                im = canvas
            else:
                im = im.resize((w, h), Image.LANCZOS)
            if "gray" in mode:
                a = im.getchannel("A")
                im = ImageOps.grayscale(im).convert("RGBA")
                im = Image.blend(im, Image.new("RGBA", im.size, (40, 40, 48, 255)), 0.35)
                im.putalpha(a)
            if "blur" in mode:
                im = im.filter(ImageFilter.GaussianBlur(radius=max(6, w // 40)))
            if "circle" in mode or radius:
                ss = 3
                mask = Image.new("L", (w * ss, h * ss), 0)
                d = ImageDraw.Draw(mask)
                if "circle" in mode:
                    d.ellipse((0, 0, w * ss - 1, h * ss - 1), fill=255)
                else:
                    d.rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), radius * ss, fill=255)
                mask = mask.resize((w, h), Image.LANCZOS)
                alpha = Image.composite(im.getchannel("A"), Image.new("L", (w, h), 0), mask)
                im.putalpha(alpha)
            self.ready.put((key, im))
        except Exception as e:  # network or decode problem: remember and move on
            print("image failed", path, e, flush=True)
            self.ready.put((key, None))

    def pump(self, budget=6):
        """Upload finished images as textures (call from the drawing thread)."""
        n = 0
        while n < budget:
            try:
                key, im = self.ready.get_nowait()
            except queue.Empty:
                break
            self.pending.discard(key)
            if im is None:
                self.failed.add(key)
            else:
                self.tex.put(key, (self.gfx._pil_texture(im),))
            n += 1
        return n

    def busy(self):
        return bool(self.pending)
