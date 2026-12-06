"""Settings: account, look, achievements, friends and general options, in one scrolling list."""
import os
import shutil

from ..theme import ACCENTS, CHOICES, LAYOUT_INFO, LAYOUTS, THEMES
from ..ui import PAD, Screen, Scroller, panel

from .. import __version__ as VERSION

# (key, label, description, kind) ; kind: "choice", "toggle" or "action". A bare string is a section header.
ITEMS = [
    "Account",
    ("account", "Account", "Sign in, or switch to another RetroAchievements account", "action"),
    ("signout", "Sign out", "Forget your account on this handheld", "action"),
    "Look",
    ("layout", "Layout", "Press A to preview the layouts", "choice"),
    ("home", "Home screen", "Choose which widgets are on Home, and their order", "action"),
    ("theme", "Color theme", "The app's colors", "choice"),
    ("accent", "Accent color", "Highlight color on top of the theme (Theme = the theme's own)", "choice"),
    ("art_backgrounds", "Game art backgrounds", "Blurred game screenshots behind the now-playing card", "toggle"),
    ("animations", "Animations", "Smooth scrolling, transitions and the pulsing focus ring", "toggle"),
    ("clock", "Clock", "Time in the top-right corner", "choice"),
    ("battery", "Battery level", "Battery icon in the top-right corner", "toggle"),
    "Sound",
    ("sfx_volume", "Sound effects", "Clicks when you move and select, a chime for good news", "choice"),
    ("music", "Music", "Background music while the app is open: pick a track, or Off", "choice"),
    ("music_volume", "Music volume", "How loud the music plays", "choice"),
    "Achievements",
    ("hardcore_only", "Hardcore only", "Count only hardcore unlocks, points and awards, everywhere in the app", "toggle"),
    ("show_softcore", "Show softcore points", "Show softcore points next to hardcore (off in hardcore-only)", "toggle"),
    ("game_sort", "Sort games by", "Order of the Games grid (Y changes it there too)", "choice"),
    ("hide_empty_games", "Hide games with no unlocks", "Leave out games you've started but haven't unlocked anything in", "toggle"),
    ("ach_order", "Achievement order", "How a game's achievement list is sorted", "choice"),
    ("ach_filter", "Show achievements", "Which achievements a game opens with (X changes it there)", "choice"),
    "Friends",
    ("show_offline_friends", "Show offline friends", "Off: only friends who are playing right now", "toggle"),
    ("friend_sort", "Sort friends by", "Order of your friends list", "choice"),
    ("leaderboard_mode", "Leaderboard ranking", "What the leaderboard ranks by: hardcore, softcore or both", "choice"),
    "General",
    ("start_tab", "Start on", "Which tab opens first (Hybrid and Console layouts)", "choice"),
    ("auto_refresh", "Auto refresh", "Reload your data in the background while the app is open", "choice"),
    ("refresh", "Refresh now", "Reload everything from RetroAchievements (also: Start)", "action"),
    ("clear", "Clear image cache", "Delete downloaded badges and box art; they load again when needed", "action"),
]

ROW_H, ROW_GAP, HEAD_H = 74, 12, 52


class SettingsScreen(Screen):
    title = "Settings"

    def __init__(self, app, as_tab=False):
        super().__init__(app)
        self.as_tab = as_tab  # shown as a tab (Hybrid/Console) instead of a pushed screen
        self.rows = [it for it in ITEMS if not isinstance(it, str)]
        self.sel = 0
        self.note = ""
        self.confirm_signout = False
        self.scroll = Scroller()

    def options(self, key):
        if key == "ach_filter" and self.app.settings["hardcore_only"]:
            return ["All", "Unlocked", "Locked", "Missable"]
        if key == "leaderboard_mode":
            from .leaderboard import modes
            return modes()
        return list(THEMES) if key == "theme" else CHOICES.get(key)

    def value(self, key, kind):
        s = self.app.settings
        if key == "account":
            return s["username"] or "Not signed in"
        if key == "clear":
            return self.cache_size()
        if key == "home":
            from .widgets import hidden_keys, home_keys
            return "%d on Home · %d on page 2" % (len(home_keys(self.app)), len(hidden_keys(self.app)))
        if key == "signout":
            return "Press A again to confirm" if self.confirm_signout else ""
        if kind == "toggle":
            return "On" if s[key] else "Off"
        if key == "leaderboard_mode":
            from .leaderboard import current_mode
            return current_mode(self.app)
        if kind == "choice":
            opts = self.options(key)
            if s[key] not in opts:  # e.g. "Softcore" while hardcore-only is on
                return "Unlocked" if s[key] == "Hardcore" else opts[0]
            return s[key]
        return ""

    def cache_size(self):
        total = 0
        d = self.app.images.dir
        try:
            for name in os.listdir(d):
                total += os.path.getsize(os.path.join(d, name))
        except OSError:
            pass
        return "%.1f MB" % (total / 1e6)

    def hints(self):
        key, kind = self.rows[self.sel][0], self.rows[self.sel][3]
        h = [("A", "Select" if kind == "action" else ("Preview" if key == "layout" else "Change"))]
        if kind != "action":
            h.append(("D-PAD", "Change"))
        return h + [("B", "Home" if self.as_tab else "Back")]

    def cycle(self, key, kind, step):
        s = self.app.settings
        if kind == "toggle":
            s[key] = not s[key]
        else:
            opts = self.options(key)
            cur = s[key] if s[key] in opts else self.value(key, kind)
            s[key] = opts[(opts.index(cur) + step) % len(opts)]
        if key == "layout":
            self.app.rebuild(keep_settings_open=True)
        self.app.apply_settings()

    def activate(self, key):
        from .login import LoginScreen
        if key == "account":
            self.app.push(LoginScreen(self.app))
        elif key == "home":
            from .widgets import HomeEditor
            self.app.push(HomeEditor(self.app))
        elif key == "signout":
            if not self.confirm_signout:
                self.confirm_signout = True
                return
            self.app.sign_out()
        elif key == "refresh":
            self.app.store.refresh()
            self.note = "Refreshing…"
        elif key == "clear":
            d = self.app.images.dir
            shutil.rmtree(d, ignore_errors=True)
            os.makedirs(d, exist_ok=True)
            self.app.images.tex.clear_all()
            self.app.images.failed.clear()
            self.note = "Image cache cleared"

    def handle(self, btn):
        key, _label, _desc, kind = self.rows[self.sel]
        if btn != "a":
            self.confirm_signout = False
        if btn == "down":
            self.sel = min(len(self.rows) - 1, self.sel + 1)
        elif btn == "up":
            self.sel = max(0, self.sel - 1)
        elif btn == "r1":
            self.sel = min(len(self.rows) - 1, self.sel + 5)
        elif btn == "l1":
            self.sel = max(0, self.sel - 5)
        elif btn in ("left", "right"):
            if kind != "action":
                self.cycle(key, kind, -1 if btn == "left" else 1)
        elif btn == "a":
            if kind == "action":
                self.activate(key)
            elif key == "layout":
                self.app.overlay = LayoutPreview(self.app)
            else:
                self.cycle(key, kind, 1)
        elif btn == "b":
            if self.as_tab:
                return False  # the tab bar takes it back to Home
            self.app.pop()
        elif btn == "select":
            return True
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def layout(self):
        """Y offset of every item (headers and rows) in the scrolling list."""
        out, yy = [], 0
        for it in ITEMS:
            if isinstance(it, str):
                yy += 10 if out else 0
                out.append((it, yy))
                yy += HEAD_H - 10
            else:
                out.append((it, yy))
                yy += ROW_H + ROW_GAP
        return out, yy

    def draw(self, g, x, y, w, h):
        c = self.c
        rx, rw = x + 150, w - 300
        items, total = self.layout()
        view_h = h - 50
        sel_item = self.rows[self.sel]
        sel_y = next(yy for it, yy in items if it is sel_item)
        # keep the section header visible when moving onto a section's first row
        prev = items[items.index((sel_item, sel_y)) - 1]
        top_y = prev[1] if isinstance(prev[0], str) else sel_y
        self.scroll.follow(top_y, sel_y + ROW_H - top_y, view_h, total, margin=12)
        g.push_clip(x, y, w, view_h + 8)
        base = y + 14 - int(self.scroll.offset)
        for it, yy in items:
            ry = base + yy
            if ry > y + view_h + 10 or ry + ROW_H < y:
                continue
            if isinstance(it, str):
                g.text(it.upper(), rx + 6, ry + 14, 17, c["accent"], "bold")
                continue
            key, label, desc, kind = it
            focused = it is sel_item
            panel(g, c, rx, ry, rw, ROW_H, focused, r=14)
            g.text(label, rx + 24, ry + 12, 22, c["text"], "bold")
            value = self.value(key, kind)
            if key == "layout":
                desc = LAYOUT_INFO.get(value, desc) + "  ·  A to preview"
            vw = g.text_size(value, 20, "bold")[0] + 70 if value else 0
            g.text(desc, rx + 24, ry + 44, 15, c["dim"], "regular", max_w=rw - 48 - max(vw, 140))
            if not value:
                continue
            if kind in ("choice", "toggle"):
                vx = rx + rw - 24
                on = kind == "toggle" and self.app.settings[key]
                hi = c["accent"] if focused else (c["good"] if on else c["text"])
                g.text("›", vx, ry + 20, 28, c["accent"] if focused else c["faint"], "bold", "right")
                tw = g.text(value, vx - 26, ry + 24, 20, hi, "bold", "right")
                lx = vx - 26 - tw - 14
                lw = g.text("‹", lx, ry + 20, 28, c["accent"] if focused else c["faint"], "bold", "right")
                swatch_x = lx - lw - 14
                if key == "theme":  # three dots of the theme's own colors
                    tc = self.app.settings.colors(value, "Theme")
                    for k, col in enumerate((tc["accent"], tc["accent2"], tc["bg_top"])):
                        g.circle(swatch_x - 8 - k * 22, ry + 37, 8, col)
                        g.ring(swatch_x - 16 - k * 22, ry + 29, 16, 16, 8, 1, c["faint"])
                elif key == "accent":
                    col = ACCENTS.get(value) or self.app.settings.colors(None, "Theme")["accent"]
                    g.circle(swatch_x - 10, ry + 37, 10, col)
            else:
                color = (240, 110, 100) if key == "signout" else c["dim"]
                g.text(value, rx + rw - 24, ry + 24, 20, color, "medium", "right")
        g.pop_clip()
        foot = self.note or "RA Hub %s · made by weggos2000 · data from retroachievements.org" % VERSION
        g.text(foot, x + w // 2, y + h - 34, 16, c["faint"], "medium", "center")


class LayoutPreview(Screen):
    """Live, scaled-down preview of each layout with your real data. Left/right browse, A applies, B cancels."""

    def __init__(self, app):
        super().__init__(app)
        self.i = LAYOUTS.index(app.settings["layout"]) if app.settings["layout"] in LAYOUTS else 0
        self.roots = {}

    def hints(self):
        return [("A", "Use this layout"), ("D-PAD", "Browse"), ("R-STICK", "Scroll"), ("B", "Cancel")]

    def root(self, name):
        if name not in self.roots:
            r = self.app.make_root(name)
            if hasattr(r, "select"):
                r.select("Home")
            self.roots[name] = r
        return self.roots[name]

    def close(self):
        self.app.overlay = None

    def handle(self, btn):
        if btn in ("left", "l1"):
            self.i = (self.i - 1) % len(LAYOUTS)
        elif btn in ("right", "r1"):
            self.i = (self.i + 1) % len(LAYOUTS)
        elif btn == "a":
            name = LAYOUTS[self.i]
            self.close()
            if name != self.app.settings["layout"]:
                self.app.settings["layout"] = name
                self.app.rebuild(keep_settings_open=True)
        elif btn == "b":
            self.close()
        elif btn in ("rs_up", "rs_down"):  # right stick moves around inside the previewed home
            self.root(LAYOUTS[self.i]).handle(btn[3:])
        return True

    def draw(self, g, x, y, w, h):
        c = self.c
        name = LAYOUTS[self.i]
        g.rect(0, 0, g.w, g.h, (0, 0, 0, 225))
        g.text("Layout preview", g.w // 2, 22, 26, (255, 255, 255), "bold", "center")
        pw, ph = 832, 468
        px, py = (g.w - pw) // 2, 70
        g.rrect(px - 8, py - 8, pw + 16, ph + 16, 16, c["accent"] if name == self.app.settings["layout"] else c["panel_hi"])
        self.app.render_scene(self.root(name), px, py, pw, ph)
        # name, arrows, description, dots
        ny = py + ph + 26
        g.text("‹", px - 60, py + ph // 2, 64, c["accent"], "bold", "center", valign="middle")
        g.text("›", px + pw + 60, py + ph // 2, 64, c["accent"], "bold", "center", valign="middle")
        label = name + ("  (current)" if name == self.app.settings["layout"] else "")
        g.text(label, g.w // 2, ny, 26, (255, 255, 255), "bold", "center")
        g.text(LAYOUT_INFO.get(name, ""), g.w // 2, ny + 38, 17, (200, 204, 214), "medium", "center")
        dx = g.w // 2 - (len(LAYOUTS) - 1) * 11
        for k in range(len(LAYOUTS)):
            g.circle(dx + k * 22, ny + 74, 5 if k == self.i else 4, c["accent"] if k == self.i else (110, 114, 126))
