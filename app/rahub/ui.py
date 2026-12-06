"""Screen base classes, shared widgets and the header/footer chrome."""
import glob
import math
import os
import re
import subprocess
import threading
import time

from .data import ago, award_visible, badge, progress_numbers, userpic

W, H = 1280, 720
HEADER_H = 76
FOOTER_H = 52
CONTENT_Y = HEADER_H
CONTENT_H = H - HEADER_H - FOOTER_H
PAD = 32


def approach(cur, target, dt, speed=14.0):
    if abs(target - cur) < 0.5:
        return target
    return cur + (target - cur) * min(1.0, dt * speed)


def pct(num, total):
    return (num / total) if total else 0.0


class Screen:
    title = ""

    def __init__(self, app):
        self.app = app

    @property
    def c(self):
        return self.app.colors

    @property
    def store(self):
        return self.app.store

    def hints(self):
        return [("B", "Back")]

    def handle(self, btn):
        return False

    def update(self, dt):
        pass

    def draw(self, g, x, y, w, h):
        pass


class Scroller:
    """Keeps a focused row/item visible, with smooth scrolling."""

    def __init__(self):
        self.offset = 0.0
        self.target = 0.0

    def follow(self, item_top, item_h, view_h, content_h, margin=24):
        if item_top - margin < self.target:
            self.target = item_top - margin
        elif item_top + item_h + margin > self.target + view_h:
            self.target = item_top + item_h + margin - view_h
        self.target = max(0, min(self.target, max(0, content_h - view_h)))

    def update(self, dt):
        self.offset = approach(self.offset, self.target, dt, 16) if ANIM["on"] else self.target


# ---------------- shared widgets ----------------

ANIM = {"on": True}


def focus_ring(g, c, x, y, w, h, r=16, t=3, pulse=True):
    a = 255
    if pulse and ANIM["on"]:
        a = int(190 + 65 * (0.5 + 0.5 * math.sin(time.time() * 4)))
    g.ring(x - 5, y - 5, w + 10, h + 10, r + 5, t, c["accent"] + (a,))


def panel(g, c, x, y, w, h, focused=False, r=18, color=None):
    g.rrect(x, y, w, h, r, color or (c["panel_hi"] if focused else c["panel"]))
    if focused:
        focus_ring(g, c, x, y, w, h, r)


def section_title(g, c, s, x, y, extra=None):
    g.text(s.upper(), x, y, 17, c["dim"], "bold")
    if extra:
        tw = g.text_size(s.upper(), 17, "bold")[0]
        g.text(extra, x + tw + 12, y, 17, c["faint"], "medium")


def award_label(kind):
    return {
        "mastered": "Mastered",
        "completed": "Completed",
        "beaten-hardcore": "Beaten",
        "beaten-softcore": "Beaten (softcore)",
    }.get(kind or "", "")


def award_chip(g, c, kind, x, y, right=False):
    """Small 'Mastered' / 'Beaten' pill. With right=True, x is the right edge."""
    kind = award_visible(kind)
    label = {"mastered": "Mastered", "completed": "Completed", "beaten-hardcore": "Beaten",
             "beaten-softcore": "Beaten"}.get(kind or "")
    if not label:
        return 0
    color = c["mastered"] if kind in ("mastered", "completed") else c["beaten"]
    tw = g.text_size(label, 15, "bold")[0] + 20
    if right:
        x -= tw
    if kind in ("completed", "beaten-softcore"):  # softcore awards: outlined pill
        g.ring(x, y, tw, 26, 13, 2, color)
        g.text(label, x + 10, y + 3, 15, color, "bold")
    else:
        g.rrect(x, y, tw, 26, 13, color)
        g.text(label, x + 10, y + 3, 15, (20, 20, 24), "bold")
    return tw


def mode_pill(g, c, kind, x, y, right=False):
    """Little 'HC' / 'SC' / 'MIX' tag. With right=True, x is the right edge. Returns the width."""
    if not kind:
        return 0
    tw = g.text_size(kind, 12, "bold")[0] + 14
    if right:
        x -= tw
    if kind == "HC":
        g.rrect(x, y, tw, 20, 10, c["good"])
        g.text(kind, x + 7, y + 2, 12, (14, 30, 18), "bold")
    elif kind == "MIX":
        g.rrect(x, y, tw, 20, 10, c["accent2"])
        g.text(kind, x + 7, y + 2, 12, (10, 16, 32), "bold")
    else:
        g.ring(x, y, tw, 20, 10, 2, c["dim"])
        g.text(kind, x + 7, y + 2, 12, c["dim"], "bold")
    return tw


def play_mode(hc_count, all_count):
    """How a set of unlocks was earned: 'HC', 'SC', 'MIX' or None if nothing unlocked."""
    hc_count, all_count = int(hc_count or 0), int(all_count or 0)
    if not all_count and not hc_count:
        return None
    if hc_count >= all_count:
        return "HC"
    return "SC" if not hc_count else "MIX"


def game_progress_numbers(p):
    return progress_numbers(p)


def avatar(g, c, name, x, y, size, online=None):
    g.image(userpic(name), x, y, size, size, "circle", c["panel_lo"])
    if online is not None:
        r = max(6, size // 9)
        cx, cy = x + size - r, y + size - r
        g.circle(cx, cy, r + 3, c["panel"])
        g.circle(cx, cy, r, c["online"] if online else c["faint"])


def achievement_badge(g, c, ach, x, y, size, unlocked=True):
    name = ach.get("BadgeName")
    path = badge(name, locked=not unlocked) if name else None
    g.image(path, x, y, size, size, "" if unlocked else "gray", c["panel_lo"], radius=max(6, size // 8))


def btn_glyph(g, c, label, x, y):
    """Draw a controller button hint like (A); returns width used."""
    # Xbox-style face button colors
    colors = {"A": (84, 176, 56), "B": (222, 58, 52), "X": (36, 120, 228), "Y": (246, 190, 28)}
    if label in colors:
        g.circle(x + 15, y + 15, 15, colors[label])
        ink = (40, 30, 0) if label == "Y" else (255, 255, 255)
        g.text(label, x + 15, y + 15, 17, ink, "bold", "center", valign="middle")
        return 30
    tw = g.text_size(label, 14, "bold")[0]
    g.rrect(x, y + 2, tw + 16, 26, 8, c["panel_hi"])
    g.text(label, x + 8, y + 5, 14, c["text"], "bold")
    return tw + 16


def draw_footer(g, c, hints):
    y = H - FOOTER_H
    g.rect(0, y, W, 1, c["panel"])
    x = W - PAD
    for label, text in reversed([h for h in hints if h]):
        tw = g.text_size(text, 18, "medium")[0]
        x -= tw
        g.text(text, x, y + 14, 18, c["dim"], "medium")
        x -= 8
        glyph_w = 30 if label in ("A", "B", "X", "Y") else g.text_size(label, 14, "bold")[0] + 16
        x -= glyph_w
        btn_glyph(g, c, label, x, y + 11)
        x -= 26


_battery_path = None


def battery_level():
    global _battery_path
    if _battery_path is None:
        cands = [p for p in glob.glob("/sys/class/power_supply/*/capacity") if "bat" in p.lower()]
        _battery_path = cands[0] if cands else ""
    if not _battery_path:
        return None
    try:
        with open(_battery_path) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


class WifiMonitor:
    """Polls the Wi-Fi link in a background thread: state is None (no Wi-Fi hardware),
    or (connected, signal dBm or None)."""

    def __init__(self, every=3.0):
        self.every = every
        self.state = None
        self.iface = None
        for path in glob.glob("/sys/class/net/*/wireless"):
            self.iface = path.split("/")[-2]
            break
        if self.iface:
            self.state = (False, None)
            threading.Thread(target=self._loop, daemon=True).start()

    def _read(self):
        try:
            with open("/sys/class/net/%s/operstate" % self.iface) as f:
                up = f.read().strip() == "up"
        except OSError:
            up = False
        if not up:
            return False, None
        try:  # desktop Linux
            with open("/proc/net/wireless") as f:
                for line in f:
                    if line.strip().startswith(self.iface + ":"):
                        return True, float(line.split()[3].rstrip("."))
        except (OSError, ValueError, IndexError):
            pass
        for iw in ("iw", "/usr/sbin/iw", "/sbin/iw"):  # the handheld
            try:
                out = subprocess.run([iw, "dev", self.iface, "link"], capture_output=True, text=True, timeout=3).stdout
            except (OSError, subprocess.SubprocessError):
                continue
            if "Not connected" in out:
                return False, None
            m = re.search(r"signal:\s*(-?\d+)", out)
            return True, (float(m.group(1)) if m else None)
        return True, None

    def _loop(self):
        while True:
            self.state = self._read()
            time.sleep(self.every)

    def bars(self):
        if not self.state or not self.state[0]:
            return 0
        dbm = self.state[1]
        if dbm is None:
            return 4
        return 4 if dbm >= -60 else 3 if dbm >= -67 else 2 if dbm >= -75 else 1


_wifi = None


def wifi():
    global _wifi
    if _wifi is None:
        _wifi = WifiMonitor()
    return _wifi


def draw_wifi(g, c, right_x):
    """Four signal bars, right-aligned at right_x. Returns the left edge used."""
    w = wifi()
    if w.state is None:
        return right_x
    bars = w.bars()
    bw, gap, base = 5, 3, 46
    left = right_x - (4 * bw + 3 * gap)
    for i in range(4):
        bh = 6 + i * 4
        color = c["text"] if i < bars else c["faint"]
        g.rrect(left + i * (bw + gap), base - bh, bw, bh, 2, color if i < bars else color[:3] + (110,))
    if not w.state[0]:  # disconnected: red cross over the bars
        g.text("×", left - 4, 36, 22, (240, 96, 88), "bold", "right", valign="middle")
        left -= 20
    return left


def draw_status(g, c, app):
    x = W - PAD
    st = app.settings
    if st["clock"] != "Off":
        now = time.strftime("%H:%M") if st["clock"] == "24-hour" else time.strftime("%I:%M %p").lstrip("0")
        x -= g.text(now, x, 24, 22, c["text"], "medium", "right")
    else:
        x += 20
    lvl = battery_level() if st["battery"] else None
    if lvl is not None:
        x -= 20
        bw, bh = 34, 18
        bx, by = x - bw, 29
        g.ring(bx, by, bw, bh, 5, 2, c["dim"])
        g.rect(bx + bw, by + 5, 3, 8, c["dim"])
        fill = c["good"] if lvl > 20 else (232, 80, 72)
        g.rrect(bx + 4, by + 4, max(2, int((bw - 8) * lvl / 100)), bh - 8, 2, fill)
        x = bx
    x = draw_wifi(g, c, x - 18)
    if app.store.busy() or app.images.busy():
        x -= 30
        t = time.time() * 6
        for i in range(3):
            a = int(110 + 145 * (0.5 + 0.5 * math.sin(t - i * 0.9)))
            g.circle(x + i * 10, 38, 4, c["accent"] + (a,))
        x -= 6
    return x


def draw_header_title(g, c, app, title, sub=None):
    g.text(title, PAD, 18, 30, c["text"], "bold")
    if sub:
        tw = g.text_size(title, 30, "bold")[0]
        g.text(sub, PAD + tw + 16, 28, 20, c["dim"], "medium")
    draw_status(g, c, app)


def empty_note(g, c, s, x, y, w, h):
    g.text(s, x + w // 2, y + h // 2, 22, c["faint"], "medium", "center", valign="middle")
