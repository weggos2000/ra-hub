"""Extra layouts: Spotlight (art-filled home), Sidebar (left rail navigation) and Minimal (text-first home)."""
import time

from ..data import ago, progress_numbers
from ..ui import FOOTER_H, H, PAD, Screen, Scroller, approach, avatar, draw_status, empty_note, focus_ring, pct
from .games import GameScreen
from .home import TabRoot, now_playing


def open_now_playing(app):
    game, _ = now_playing(app.store)
    if game:
        app.push(GameScreen(app, game.get("GameID") or game.get("ID"), game.get("Title")))


# ---------------------------------------------------------------- Spotlight

class SpotlightHome(Screen):
    """The last game's art fills the screen; your other widgets sit in a strip of cards below."""
    title = "Home"
    STRIP_H = 236
    CARD_W = 372

    def __init__(self, app):
        super().__init__(app)
        self.zone = "hero"  # hero or strip
        self.idx = 0
        self.hscroll = Scroller()

    def strip(self):
        from .widgets import home_keys
        return [k for k in home_keys(self.app) if k != "now"]

    def hints(self):
        return [("A", "Open")]

    def handle(self, btn):
        keys = self.strip()
        if btn == "down" and self.zone == "hero" and keys:
            self.zone = "strip"
        elif btn == "up" and self.zone == "strip":
            self.zone = "hero"
        elif btn in ("left", "right") and self.zone == "strip" and keys:
            self.idx = max(0, min(len(keys) - 1, self.idx + (1 if btn == "right" else -1)))
        elif btn == "a":
            if self.zone == "hero":
                open_now_playing(self.app)
            elif keys:
                from .widgets import WIDGETS
                WIDGETS[keys[min(self.idx, len(keys) - 1)]].open(self.app)
        elif btn in ("down", "left", "right"):
            return True
        else:
            return False
        return True

    def update(self, dt):
        self.hscroll.update(dt)

    def draw(self, g, x, y, w, h):
        from .widgets import WIDGETS
        c = self.c
        st = self.store
        game, award = now_playing(st)
        if game and self.app.settings["art_backgrounds"]:
            art = game.get("ImageIngame") or game.get("ImageTitle")
            if art:
                g.image(art, x, y, w, h, "cover blur", None)
                g.vgradient(x, y, w, h, c["bg_top"][:3] + (150,), c["bg_bottom"][:3] + (250,))
        keys = self.strip()
        strip_h = self.STRIP_H if keys else 0
        if not keys and self.zone == "strip":
            self.zone = "hero"
        if not game:
            empty_note(g, c, "Loading…" if st.busy() else "Play a game with achievements to see it here",
                       x, y, w, h - strip_h)
        else:
            hero_focus = self.zone == "hero"
            isz = 170 if keys else 220
            ix, iy = x + PAD + 8, y + 24
            g.image(game.get("ImageIcon"), ix, iy, isz, isz, "", c["panel_lo"], radius=22)
            if hero_focus:
                focus_ring(g, c, ix, iy, isz, isz, 22)
            tx = ix + isz + 36
            tw = x + w - PAD - tx
            online = (st.summary or {}).get("Status") == "Online"
            g.text(("NOW PLAYING" if online else "LAST PLAYED") + " · " + ago(game.get("LastPlayed")), tx, iy + 2,
                   16, c["accent"], "bold")
            lines = g.wrap(game.get("Title") or "", 40, "bold", tw, 2)
            yy = iy + 28 + g.text_lines(lines, tx, iy + 28, 40, c["text"], "bold", 48)
            g.text(game.get("ConsoleName") or "", tx, yy + 2, 20, c["dim"], "medium")
            rp = (st.summary or {}).get("RichPresenceMsg")
            if rp:
                g.text(rp, tx, yy + 34, 18, c["text"], "regular", max_w=tw)
            got, total = progress_numbers(award)
            total = total or int(game.get("AchievementsTotal") or 0)
            if total:
                py = iy + isz + 20
                pw = g.text("%d%%" % round(100 * pct(got, total)), ix, py, 40, c["accent"], "bold")
                g.text("%d of %d achievements" % (got, total), ix + pw + 18, py + 16, 20, c["text"], "medium")
                g.progress(ix, py + 56, x + w - PAD - 8 - ix, 12, pct(got, total), c["track"], c["accent"])
        if not keys:
            return
        # strip of widget cards
        sy = y + h - strip_h - 12
        gap = 18
        self.idx = min(self.idx, len(keys) - 1)
        cw = self.CARD_W
        widths = [cw * (2 if WIDGETS[k].span(3)[0] > 1 else 1) + (gap if WIDGETS[k].span(3)[0] > 1 else 0)
                  for k in keys]
        lefts, acc = [], 0
        for wd in widths:
            lefts.append(acc)
            acc += wd + gap
        self.hscroll.follow(lefts[self.idx], widths[self.idx], w - 2 * PAD, acc - gap, margin=12)
        g.push_clip(x, sy - 8, w, strip_h + 16)
        for i, k in enumerate(keys):
            cx = x + PAD + lefts[i] - int(self.hscroll.offset)
            if cx > x + w or cx + widths[i] < x:
                continue
            WIDGETS[k].draw(g, self.app, cx, sy, widths[i], strip_h, self.zone == "strip" and i == self.idx)
        g.pop_clip()


# ---------------------------------------------------------------- Minimal

class MinimalHome(Screen):
    """A greeting, your numbers, and your widgets as quiet one-line rows."""
    title = "Home"
    RH = 88

    def __init__(self, app):
        super().__init__(app)
        self.sel = 0
        self.scroll = Scroller()

    def rows(self):
        from .widgets import WIDGETS, home_keys
        out = []
        for k in home_keys(self.app):
            ln = WIDGETS[k].line(self.app)
            if ln:
                out.append((k,) + tuple(ln))
        return out

    def hints(self):
        return [("A", "Open")]

    def handle(self, btn):
        rows = self.rows()
        if btn == "down" and rows:
            self.sel = min(len(rows) - 1, self.sel + 1)
        elif btn == "up":
            if self.sel == 0:
                return False
            self.sel -= 1
        elif btn == "a" and rows:
            from .widgets import WIDGETS
            WIDGETS[rows[min(self.sel, len(rows) - 1)][0]].open(self.app)
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        st = self.store
        s = st.summary or {}
        lx = x + PAD + 40
        rows = self.rows()
        self.sel = min(self.sel, max(0, len(rows) - 1))
        # the greeting scrolls away with the rows
        head = 160
        self.scroll.follow(head + self.sel * self.RH, self.RH, h - 20, head + len(rows) * self.RH + 20, margin=20)
        off = int(self.scroll.offset)
        g.push_clip(x, y, w, h)
        hour = time.localtime().tm_hour
        greet = "Good morning" if 5 <= hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
        if hour < 5:
            greet = "Up late"
        g.text("%s, %s" % (greet, st.user), lx, y + 34 - off, 40, c["text"], "bold")
        bits = ["{:,} points".format(int(s.get("TotalPoints") or 0))]
        cnt = st.counts()
        bits.append("%d games" % cnt["games"])
        if cnt["beaten"] or cnt["mastered"]:
            bits.append("%d beaten" % cnt["beaten"])
        g.text("   ·   ".join(bits), lx, y + 92 - off, 21, c["dim"], "medium")
        if not rows:
            g.pop_clip()
            return empty_note(g, c, "Loading…" if st.busy() else "Nothing to show: add widgets in Settings > Home screen",
                              x, y + 140, w, h - 140)
        ry = y + head - off
        rw = w - 2 * (PAD + 40)
        for i, (key, label, text, right) in enumerate(rows):
            focused = i == self.sel
            g.rect(lx, ry, rw, 1, c["panel_hi"])
            if focused:
                g.rrect(lx - 22, ry + 16, 5, self.RH - 30, 2, c["accent"])
            g.text(label, lx, ry + 16, 14, c["accent"] if focused else c["faint"], "bold")
            rwid = g.text(right, lx + rw, ry + 42, 20, c["accent"] if focused else c["dim"], "medium", "right")
            g.text(text, lx, ry + 38, 26, c["text"] if focused else c["dim"], "medium" if focused else "regular",
                   max_w=rw - rwid - 30)
            ry += self.RH
        g.rect(lx, ry, rw, 1, c["panel_hi"])
        g.pop_clip()


# ---------------------------------------------------------------- Sidebar

class SidebarRoot(TabRoot):
    """Same sections as the tab layouts, listed down a rail on the left."""
    RAIL = 220

    def hints(self):
        extra = [("L1 R1", "Sections")]
        if self.title != "Settings":
            extra.append(("SELECT", "Settings"))
        return self.screen().hints() + extra

    def draw_header(self, g):
        c = self.c
        g.text("RA Hub", PAD, 20, 28, c["accent"], "bold")
        g.text(self.title, self.RAIL + PAD, 20, 28, c["text"], "bold")
        draw_status(g, c, self.app)

    def draw(self, g, x, y, w, h):
        c = self.c
        rail_h = H - FOOTER_H - y - 12
        g.rrect(x + 16, y + 4, self.RAIL - 28, rail_h, 18, c["panel_lo"])
        item_h, top = 56, y + 20
        dt = getattr(self, "_dt", 0.016)
        target = top + self.cur * item_h
        self.pill_x = target if self.pill_x is None else approach(self.pill_x, target, dt, 18)
        g.rrect(x + 28, int(self.pill_x), self.RAIL - 52, item_h - 8, 14, c["accent"])
        for i, (label, _s) in enumerate(self.tabs):
            iy = top + i * item_h
            on = i == self.cur and abs(self.pill_x - iy) < 8
            g.circle(x + 50, iy + (item_h - 8) // 2, 5, c["accent_text"] if on else (c["text"] if i == self.cur else c["faint"]))
            g.text(label, x + 68, iy + (item_h - 8) // 2, 21, c["accent_text"] if on else (
                c["text"] if i == self.cur else c["dim"]), "bold", valign="middle")
        # you, at the bottom of the rail
        st = self.store
        s = st.summary or {}
        by = y + 4 + rail_h - 86
        avatar(g, c, st.user, x + 32, by + 14, 56, s.get("Status") == "Online")
        g.text(st.user, x + 100, by + 18, 16, c["text"], "bold", max_w=self.RAIL - 124)
        g.text("{:,} pts".format(int(s.get("TotalPoints") or 0)), x + 100, by + 42, 15, c["accent"], "bold")
        self.screen().draw(g, x + self.RAIL - 8, y, w - self.RAIL + 8, h)
