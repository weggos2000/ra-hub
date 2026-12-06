"""Draws app/icon.png: pixel-art icon on a gradient tile.

    python3 scripts/make-icon.py            # current icon (C)
    python3 scripts/make-icon.py A          # another variant
    python3 scripts/make-icon.py --sheet    # all variants side by side, in dist/icon-ideas.png

Variants: A trophy (night), B trophy (sunset), C medal, D handheld, E coin.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

TROPHY = [
    "................",
    "..OOOOOOOOOOOO..",
    "OOOLLWYYYYYYDOOO",
    "OYOLWYYYYYYYDOYO",
    "OYOLYYYYYYYYDOYO",
    "OYOLYYYYYYYYDOYO",
    ".OOLYYYYYYYYDOO.",
    "...OLYYYYYYDO...",
    "....OYYYYYDO....",
    ".....OOYYOO.....",
    "......ODDO......",
    "......OYDO......",
    "....OOOOOOOO....",
    "....OLYYYYDO....",
    "....OOOOOOOO....",
    "................",
]
MEDAL = [
    "...OOOO..OOOO...",
    "...ORRO..OBBO...",
    "...ORRO..OBBO...",
    "....ORROOBBO....",
    ".....ORRBBO.....",
    "......OOOO......",
    "....OOYYYYOO....",
    "...OYLYYYYYDO...",
    "..OYLYYWYYYYDO..",
    "..OYYYWWWYYYDO..",
    "..OYYWWWWWYYDO..",
    "..OYYYWWWYYYDO..",
    "..OYYWYYYWYYDO..",
    "...OYYYYYYYDO...",
    "....OODDDDOO....",
    "......OOOO......",
]
HANDHELD = [
    "................",
    "................",
    "................",
    "..OOOOOOOOOOOO..",
    ".OGGGGGGGGGGGGO.",
    "OGGGKKKKKKKKGGGO",
    "OGKGKSSSYSSKGRGO",
    "OKKKKSSYYYSKGGGO",
    "OGKGKSSSYSSKBGGO",
    "OGGGKKKKKKKKGGGO",
    ".OGGGGGGGGGGGGO.",
    "..OOOOOOOOOOOO..",
    "................",
    "................",
    "................",
    "................",
]
COIN = [
    "................",
    ".....OOOOOO.....",
    "...OOYYYYYYOO...",
    "..OYLYYYYYYYDO..",
    "..OLYYYWYYYYDO..",
    ".OYLYYWWWYYYYDO.",
    ".OLYWWWWWWWYYDO.",
    ".OLYYWWWWWYYYDO.",
    ".OLYYYWWWYYYYDO.",
    ".OLYYWWYWWYYYDO.",
    ".OYLYWYYYWYYYDO.",
    "..OLYYYYYYYYDO..",
    "..OYLYYYYYYDDO..",
    "...OODYYYYDOO...",
    ".....OOOOOO.....",
    "................",
]
GOLD = {"O": (40, 22, 30), "Y": (255, 196, 40), "L": (255, 230, 120), "W": (255, 255, 230), "D": (210, 120, 20),
        "R": (232, 60, 70), "B": (60, 120, 240), "G": (226, 226, 236), "K": (60, 62, 80), "S": (70, 180, 255)}


def sprite(rows, scale, pal=GOLD):
    h, w = len(rows), len(rows[0])
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                im.putpixel((x, y), pal[ch] + (255,))
    return im.resize((w * scale, h * scale), Image.NEAREST)


def tile(top, bottom, size=168, radius=40, glow=None, stars=()):
    S = 4
    T = size * S
    grad = Image.new("RGBA", (1, T))
    for y in range(T):
        t = y / (T - 1)
        grad.putpixel((0, y), tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,))
    grad = grad.resize((T, T))
    if glow:
        g = Image.new("RGBA", (T, T), (0, 0, 0, 0))
        ImageDraw.Draw(g).ellipse((T * 0.18, T * 0.12, T * 0.82, T * 0.76), fill=glow)
        grad.alpha_composite(g.filter(ImageFilter.GaussianBlur(T * 0.09)))
    mask = Image.new("L", (T, T), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, T - 1, T - 1), radius=radius * S, fill=255)
    out = Image.new("RGBA", (T, T), (0, 0, 0, 0))
    out.paste(grad, (0, 0), mask)
    out = out.resize((size, size), Image.LANCZOS)
    d = ImageDraw.Draw(out)
    for (x, y, s, col) in stars:  # pixel plus-sparkles
        d.rectangle((x - s // 2, y - s * 3 // 2, x + s // 2 - 1, y + s * 3 // 2 - 1), fill=col)
        d.rectangle((x - s * 3 // 2, y - s // 2, x + s * 3 // 2 - 1, y + s // 2 - 1), fill=col)
    return out


def place(t, spr, dy=0):
    t = t.copy()
    sh = Image.new("RGBA", spr.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, 90), (0, 0), spr.split()[3])
    x, y = (t.width - spr.width) // 2, (t.height - spr.height) // 2 + dy
    t.alpha_composite(sh, (x + 6, y + 6))
    t.alpha_composite(spr, (x, y))
    return t


W = (255, 255, 255)
CURRENT = "C"
VARIANTS = {
    "A": ("Trophy (night)", lambda: place(tile((34, 40, 88), (14, 16, 38), glow=(90, 110, 255, 120),
                                               stars=[(30, 34, 6, W), (140, 40, 4, (255, 220, 120)), (138, 130, 6, W)]),
                                          sprite(TROPHY, 8))),
    "B": ("Trophy (sunset)", lambda: place(tile((255, 120, 80), (150, 40, 140), glow=(255, 220, 120, 110),
                                                stars=[(30, 34, 6, W), (140, 36, 4, W), (138, 132, 6, (255, 240, 180))]),
                                           sprite(TROPHY, 8))),
    "C": ("Medal", lambda: place(tile((120, 70, 230), (40, 20, 90), glow=(255, 200, 80, 90),
                                      stars=[(28, 120, 6, W), (142, 50, 6, (255, 220, 120))]),
                                 sprite(MEDAL, 8))),
    "D": ("Handheld", lambda: place(tile((30, 190, 170), (10, 80, 110), glow=(255, 255, 255, 60),
                                         stars=[(30, 34, 6, W), (140, 136, 6, (255, 230, 120))]),
                                    sprite(HANDHELD, 9), dy=8)),
    "E": ("Coin", lambda: place(tile((60, 160, 255), (30, 50, 160), glow=(255, 255, 255, 70),
                                     stars=[(30, 36, 6, W), (140, 132, 6, W), (142, 36, 4, (255, 230, 120))]),
                                sprite(COIN, 8))),
}
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else CURRENT
    if arg == "--sheet":
        sheet = Image.new("RGBA", (len(VARIANTS) * 220 + 20, 240), (24, 26, 34, 255))
        for i, (k, (_name, make)) in enumerate(VARIANTS.items()):
            sheet.alpha_composite(make().resize((200, 200), Image.LANCZOS), (20 + i * 220, 20))
        os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
        out = os.path.join(ROOT, "dist", "icon-ideas.png")
        sheet.save(out)
    else:
        # CrossMix app icons: a 168px tile at (66, 26) on a 300x300 transparent canvas
        canvas = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
        canvas.alpha_composite(VARIANTS[arg.upper()][1](), (66, 26))
        out = os.path.join(ROOT, "app", "icon.png")
        canvas.save(out)
    print("wrote", os.path.normpath(out))


if __name__ == "__main__":
    main()
