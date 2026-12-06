"""Main loop: SDL setup, input, the screen stack and drawing."""
import argparse
import ctypes
import os
import sys
import time

import sdl2
import sdl2.sdlttf as ttf

from . import data as datamod
from . import ui as uimod
from .data import Client, Store
from .gfx import Gfx, ImageCache
from .screens.games import GamesScreen
from .screens.home import ConsoleHome, TabRoot
from .screens.login import LoginScreen
from .screens.layouts import MinimalHome, SidebarRoot, SpotlightHome
from .screens.widgets import DashboardGrid, WidgetGrid
from .sound import Sound, sound_for
from .screens.people import FriendsScreen, ProfileScreen
from .screens.settings import SettingsScreen
from .theme import Settings
from .ui import (CONTENT_H, CONTENT_Y, FOOTER_H, HEADER_H, H, PAD, W, draw_footer, draw_header_title)

# TrimUI raw joystick buttons (from the Apostrophe toolkit's TrimUI mapping)
JOY_BUTTONS = {1: "a", 0: "b", 3: "x", 2: "y", 4: "l1", 5: "r1", 6: "select", 7: "start", 8: "menu",
               10: "l2", 11: "r2"}
KEYS = {
    sdl2.SDLK_UP: "up", sdl2.SDLK_DOWN: "down", sdl2.SDLK_LEFT: "left", sdl2.SDLK_RIGHT: "right",
    sdl2.SDLK_RETURN: "a", sdl2.SDLK_a: "a", sdl2.SDLK_BACKSPACE: "b", sdl2.SDLK_b: "b", sdl2.SDLK_x: "x",
    sdl2.SDLK_y: "y", sdl2.SDLK_q: "l1", sdl2.SDLK_e: "r1", sdl2.SDLK_s: "start", sdl2.SDLK_TAB: "select",
    sdl2.SDLK_ESCAPE: "menu", sdl2.SDLK_z: "l2", sdl2.SDLK_c: "r2",
    sdl2.SDLK_i: "rs_up", sdl2.SDLK_k: "rs_down", sdl2.SDLK_j: "rs_left", sdl2.SDLK_l: "rs_right",
}
REPEATABLE = {"up", "down", "left", "right", "l1", "r1", "rs_up", "rs_down", "rs_left", "rs_right"}


class App:
    def __init__(self, base_dir, data_dir, args):
        self.base = base_dir
        self.data_dir = data_dir
        self.args = args
        self.settings = Settings(os.path.join(data_dir, "settings.json"))
        self.sound = Sound(self.settings)
        if args.layout:
            self.settings.data["layout"] = args.layout
        if args.theme:
            self.settings.data["theme"] = args.theme
        self.cafile = os.path.join(base_dir, "cacert.pem")
        self.last_refresh = time.time()
        self.running = True
        self.stack = []
        self.overlay = None
        self.trans = 1.0
        self.held = {}
        self.triggers = set()

    @property
    def colors(self):
        return self.settings.colors()

    # ----- setup -----
    def init_sdl(self):
        sdl2.SDL_SetHint(sdl2.SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, b"1")
        if sdl2.SDL_Init(sdl2.SDL_INIT_VIDEO | sdl2.SDL_INIT_JOYSTICK | sdl2.SDL_INIT_EVENTS) != 0:
            raise RuntimeError(sdl2.SDL_GetError())
        ttf.TTF_Init()
        flags = sdl2.SDL_WINDOW_SHOWN
        if not self.args.windowed and not self.args.shot:
            flags |= sdl2.SDL_WINDOW_FULLSCREEN
        self.window = sdl2.SDL_CreateWindow(b"RA Hub", sdl2.SDL_WINDOWPOS_CENTERED, sdl2.SDL_WINDOWPOS_CENTERED, W, H, flags)
        rflags = sdl2.SDL_RENDERER_ACCELERATED | sdl2.SDL_RENDERER_PRESENTVSYNC
        if self.args.shot:
            rflags = sdl2.SDL_RENDERER_SOFTWARE
        self.renderer = sdl2.SDL_CreateRenderer(self.window, -1, rflags)
        if not self.renderer:
            self.renderer = sdl2.SDL_CreateRenderer(self.window, -1, sdl2.SDL_RENDERER_SOFTWARE)
        sdl2.SDL_RenderSetLogicalSize(self.renderer, W, H)
        sdl2.SDL_SetRenderDrawBlendMode(self.renderer, sdl2.SDL_BLENDMODE_BLEND)
        self.joys = []
        for i in range(sdl2.SDL_NumJoysticks()):
            j = sdl2.SDL_JoystickOpen(i)
            if j:
                self.joys.append(j)
                print("joystick", i, sdl2.SDL_JoystickName(j), flush=True)
        self.g = Gfx(self.renderer, os.path.join(self.base, "fonts"), W, H)

    def signed_in(self):
        return bool(self.settings["username"] and self.settings["api_key"])

    def init_data(self):
        user, key = self.settings["username"], self.settings["api_key"]
        # each account gets its own API cache, so switching accounts never mixes data
        self.client = Client(user, key, os.path.join(self.data_dir, "api", user or "_none"), self.cafile)
        self.store = Store(self.client, self.settings["local_friends"] or [], self.settings["local_wtp"] or [])
        self.store.offline = bool(self.args.offline)
        if getattr(self.args, "hide_friends", False):  # for screenshots: keep other people out of them
            self.store.friends, self.store.friend_summaries, self.store.followers = [], {}, []
            self.store.local_friends = []
        if getattr(self, "images", None) is None:
            self.images = ImageCache(self.g, self.client, os.path.join(self.data_dir, "images"))
            self.g.images = self.images
        else:
            self.images.client = self.client
        self.apply_settings()
        self.last_refresh = time.time()
        if user and key and not self.args.offline:
            self.store.refresh()

    def apply_settings(self):
        datamod.PREFS["hardcore_only"] = bool(self.settings["hardcore_only"])
        uimod.ANIM["on"] = bool(self.settings["animations"])
        self.sound.apply()

    def sign_in(self, user, key):
        self.settings.data["username"] = user
        self.settings["api_key"] = key
        self.init_data()
        self.overlay = None
        self.rebuild()
        self.trans = 0.0

    def sign_out(self):
        self.settings.data["username"] = ""
        self.settings["api_key"] = ""
        self.init_data()
        self.overlay = None
        self.rebuild()

    # ----- navigation -----
    def make_root(self, layout=None):
        if not self.signed_in():
            return LoginScreen(self, first_run=True)
        layout = layout or self.settings["layout"]
        if layout == "Dashboard":
            return DashboardGrid(self)
        homes = {"Console": ConsoleHome, "Spotlight": SpotlightHome, "Minimal": MinimalHome}
        home = homes[layout](self) if layout in homes else WidgetGrid(self, cols=3)
        tabs = [("Home", home), ("Games", GamesScreen(self)), ("Friends", FriendsScreen(self)),
                ("Profile", ProfileScreen(self)), ("Settings", SettingsScreen(self, as_tab=True))]
        if layout == "Sidebar":
            root = SidebarRoot(self, tabs)
        else:
            root = TabRoot(self, tabs, style="underline" if layout == "Minimal" else "pill")
        root.select(self.settings["start_tab"])
        return root

    def render_scene(self, scr, x, y, w, h, dt=0.016):
        """Draw a full screen (background, header, content, footer) shrunk into the box x, y, w, h.
        Uses viewport + scale, so it also works on GPUs without render-to-texture support."""
        g, c, r = self.g, self.colors, self.renderer
        sx, sy = w / W, h / H
        sdl2.SDL_RenderSetScale(r, sx, sy)
        # the viewport is given in scaled units, so divide by the scale
        sdl2.SDL_RenderSetViewport(r, sdl2.SDL_Rect(int(round(x / sx)), int(round(y / sy)), W, H))
        saved_clip, g.clip_stack = g.clip_stack, []
        try:
            g.vgradient(0, 0, W, H, c["bg_top"], c["bg_bottom"])
            scr.update(dt)
            if hasattr(scr, "draw_header"):
                scr.draw_header(g)
            else:
                draw_header_title(g, c, self, scr.title, getattr(scr, "subtitle", None))
            scr.draw(g, 0, CONTENT_Y, W, CONTENT_H)
            draw_footer(g, c, scr.hints())
        finally:
            g.clip_stack = saved_clip
            sdl2.SDL_RenderSetClipRect(r, None)
            sdl2.SDL_RenderSetViewport(r, None)
            sdl2.SDL_RenderSetScale(r, 1.0, 1.0)
            if saved_clip:  # the caller was drawing inside a clip: put it back
                sdl2.SDL_RenderSetClipRect(r, sdl2.SDL_Rect(*saved_clip[-1]))

    def rebuild(self, keep_settings_open=False):
        for scr in self.stack:
            if isinstance(scr, LoginScreen):
                scr.leave()
        root = self.make_root()
        self.stack = [root]
        if keep_settings_open:  # e.g. after switching layout from the settings
            if isinstance(root, TabRoot):
                root.select("Settings")
                root.screen().sel = next(i for i, r in enumerate(root.screen().rows) if r[0] == "layout")
            else:
                scr = SettingsScreen(self)
                scr.sel = next(i for i, r in enumerate(scr.rows) if r[0] == "layout")
                self.stack.append(scr)

    def push(self, screen):
        self.stack.append(screen)
        self.trans = 0.0

    def pop(self):
        if len(self.stack) > 1:
            self.stack.pop()
            self.trans = 0.0

    def open_section(self, label, cls):
        root = self.stack[0]
        if isinstance(root, TabRoot) and len(self.stack) == 1 and root.select(label):
            self.trans = 0.0
            return
        self.push(cls(self))

    def current_screen(self):
        top = self.stack[-1]
        return top.screen() if isinstance(top, TabRoot) else top

    # ----- input -----
    def press(self, btn):
        if btn == "menu":
            self.running = False
            return
        if self.overlay is not None:
            self.sound.play(sound_for(btn, self.overlay.handle(btn) is not False))
            return
        top = self.stack[-1]
        handled = top.handle(btn)
        effect = sound_for(btn, handled)
        if btn == "select" and not handled:
            effect = "select"
        self.sound.play(effect)
        if handled:
            return
        if btn == "b":
            if len(self.stack) > 1:
                self.pop()
            else:
                self.running = False
        elif btn == "start":
            if self.signed_in():
                self.store.refresh()
                self.last_refresh = time.time()
        elif btn == "select" and isinstance(top, TabRoot):
            top.select("Settings")
            self.trans = 0.0
        elif btn == "select" and not isinstance(top, (SettingsScreen, LoginScreen)):
            self.push(SettingsScreen(self))

    def _down(self, btn):
        if btn in REPEATABLE:
            self.held[btn] = time.time() + 0.32
        self.press(btn)

    def _up(self, btn):
        self.held.pop(btn, None)

    def poll(self):
        ev = sdl2.SDL_Event()
        while sdl2.SDL_PollEvent(ctypes.byref(ev)):
            t = ev.type
            if t == sdl2.SDL_QUIT:
                self.running = False
            elif t == sdl2.SDL_JOYBUTTONDOWN:
                b = JOY_BUTTONS.get(ev.jbutton.button)
                if b:
                    self._down(b)
            elif t == sdl2.SDL_JOYBUTTONUP:
                b = JOY_BUTTONS.get(ev.jbutton.button)
                if b:
                    self._up(b)
            elif t == sdl2.SDL_JOYHATMOTION:
                v = ev.jhat.value
                state = {"up": bool(v & sdl2.SDL_HAT_UP), "down": bool(v & sdl2.SDL_HAT_DOWN),
                         "left": bool(v & sdl2.SDL_HAT_LEFT), "right": bool(v & sdl2.SDL_HAT_RIGHT)}
                for d, on in state.items():
                    if on and d not in self.held:
                        self._down(d)
                    elif not on and d in self.held:
                        self._up(d)
            elif t == sdl2.SDL_JOYAXISMOTION:
                # left stick acts like the d-pad
                axis, val = ev.jaxis.axis, ev.jaxis.value
                if axis in (2, 5):  # L2 / R2 are analog triggers on the TrimUI
                    d = "l2" if axis == 2 else "r2"
                    if val > 16000 and d not in self.triggers:
                        self.triggers.add(d)  # one press per squeeze, however many axis events follow
                        self.press(d)
                    elif val < 8000:
                        self.triggers.discard(d)
                elif axis in (0, 1, 3, 4):
                    # left stick = d-pad; right stick (3/4 on the TrimUI's Xbox-style pad) = separate rs_* input
                    neg, pos = {0: ("left", "right"), 1: ("up", "down"),
                                3: ("rs_left", "rs_right"), 4: ("rs_up", "rs_down")}[axis]
                    for d, on in ((neg, val < -20000), (pos, val > 20000)):
                        if on and d not in self.held:
                            self._down(d)
                        elif not on and d in self.held and abs(val) < 12000:
                            self._up(d)
            elif t == sdl2.SDL_KEYDOWN and not ev.key.repeat:
                b = KEYS.get(ev.key.keysym.sym)
                if b:
                    self._down(b)
            elif t == sdl2.SDL_KEYUP:
                b = KEYS.get(ev.key.keysym.sym)
                if b:
                    self._up(b)
        now = time.time()
        for btn, when in list(self.held.items()):
            if now >= when:
                self.held[btn] = now + 0.085
                self.press(btn)

    # ----- drawing -----
    def draw(self, dt):
        g, c = self.g, self.colors
        self.images.pump()
        g.alpha = 1.0
        g.vgradient(0, 0, W, H, c["bg_top"], c["bg_bottom"])
        top = self.stack[-1]
        top.update(dt)
        if hasattr(top, "draw_header"):
            top.draw_header(g)
        else:
            draw_header_title(g, c, self, top.title, getattr(top, "subtitle", None))
        self.trans = min(1.0, self.trans + dt / 0.18) if self.settings["animations"] else 1.0
        ease = 1 - (1 - self.trans) ** 3
        g.alpha = 0.35 + 0.65 * ease
        offset = int((1 - ease) * 40)
        top.draw(g, offset, CONTENT_Y, W, CONTENT_H)
        g.alpha = 1.0
        if self.overlay is not None:
            self.overlay.update(dt)
            self.overlay.draw(g, 0, 0, W, H)
            hints = self.overlay.hints()
        else:
            hints = top.hints()
        if self.store.error and not self.store.busy() and self.signed_in():
            g.text("Offline: showing saved data", PAD, H - FOOTER_H + 14, 17, c["dim"], "medium")
        draw_footer(g, c, hints)

    def auto_refresh(self, now):
        every = {"5 min": 300, "15 min": 900, "30 min": 1800}.get(self.settings["auto_refresh"])
        if every and self.signed_in() and not self.store.offline and now - self.last_refresh > every:
            self.last_refresh = now
            self.store.refresh()

    def save_png(self, path):
        from PIL import Image
        buf = ctypes.create_string_buffer(W * H * 4)
        sdl2.SDL_RenderReadPixels(self.renderer, None, sdl2.SDL_PIXELFORMAT_RGBA32, buf, W * 4)
        Image.frombuffer("RGBA", (W, H), buf.raw, "raw", "RGBA", 0, 1).save(path)

    def run(self):
        self.init_sdl()
        if not self.args.shot:  # screenshots stay silent
            self.sound.start()
        self.init_data()
        self.rebuild()
        last = time.time()
        script = (self.args.keys or "").split()
        shot_deadline = time.time() + self.args.wait
        while self.running:
            now = time.time()
            dt = min(0.05, now - last)
            last = now
            self.poll()
            self.auto_refresh(now)
            if self.args.shot:
                if script:
                    self.press(script.pop(0))
                    self.trans = 1.0
                elif now > shot_deadline or (not self.store.busy() and not self.images.busy() and now > shot_deadline - self.args.wait + 1.5):
                    for _ in range(20):  # let scrolling settle
                        self.draw(0.05)
                    self.trans = 1.0
                    self.draw(0.05)
                    self.save_png(self.args.shot)
                    print("saved", self.args.shot, flush=True)
                    break
            self.draw(dt)
            sdl2.SDL_RenderPresent(self.renderer)
            if self.args.shot:
                time.sleep(0.01)
        self.images.pool.shutdown(wait=False, cancel_futures=True)
        self.sound.quit()
        sdl2.SDL_Quit()


def main(base_dir):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(base_dir, "data"))
    ap.add_argument("--windowed", action="store_true")
    ap.add_argument("--shot", help="render to this PNG and exit")
    ap.add_argument("--keys", help="space-separated buttons to press first (shot mode)")
    ap.add_argument("--wait", type=float, default=12.0)
    ap.add_argument("--layout")
    ap.add_argument("--theme")
    ap.add_argument("--offline", action="store_true", help="use saved data only, no API calls")
    ap.add_argument("--hide-friends", action="store_true", help="leave friends out (for screenshots)")
    args = ap.parse_args()
    App(base_dir, args.data, args).run()
