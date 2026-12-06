"""Extra layouts: Spotlight (art-filled home), Sidebar (left rail navigation) and Minimal (text-first home)."""
import time

from ..data import ago, progress_numbers
from ..ui import (FOOTER_H, H, PAD, Screen, achievement_badge, approach, avatar, draw_status, empty_note, focus_ring,
                  panel, pct, section_title)
from .games import AchievementPopup, GameScreen
from .home import TabRoot, now_playing
from .leaderboard import LeaderboardScreen, current_mode, draw_widget, my_standing, standing_message
from .people import FriendsScreen, presence, sorted_friends


def open_now_playing(app):
    game, _ = now_playing(app.store)
    if game:
        app.push(GameScreen(app, game.get("GameID") or game.get("ID"), game.get("Title")))


# ---------------------------------------------------------------- Spotlight

class SpotlightHome(Screen):
    """The last game's art fills the screen; a strip of unlocks and the leaderboard widget sit below."""
    title = "Home"
    BADGE = 84

    def __init__(self, app):
        super().__init__(app)
        self.zone = "hero"  # hero, unlocks, board
        self.idx = 0

    def hints(self):
        return [("A", "Open")]

    def visible_unlocks(self, strip_w):
        n = max(1, (strip_w - 44 + 14) // (self.BADGE + 14))
        return self.store.recent_unlocks()[:n]

    def handle(self, btn):
        unlocks = self.visible_unlocks(getattr(self, "_strip_w", 700))
        if btn == "down" and self.zone == "hero":
            self.zone = "unlocks" if unlocks else "board"
        elif btn == "up" and self.zone != "hero":
            self.zone = "hero"
        elif btn == "right" and self.zone == "unlocks":
            if self.idx < len(unlocks) - 1:
                self.idx += 1
            else:
                self.zone = "board"
        elif btn == "left" and self.zone == "board" and unlocks:
            self.zone, self.idx = "unlocks", len(unlocks) - 1
        elif btn == "left" and self.zone == "unlocks":
            self.idx = max(0, self.idx - 1)
        elif btn == "a":
            if self.zone == "hero":
                open_now_playing(self.app)
            elif self.zone == "unlocks" and unlocks:
                self.app.overlay = AchievementPopup(self.app, unlocks[min(self.idx, len(unlocks) - 1)])
            elif self.zone == "board":
                self.app.push(LeaderboardScreen(self.app))
        elif btn in ("up", "down", "left", "right"):
            return btn != "up"  # up from the hero goes to the tabs (nothing there)
        else:
            return False
        return True

    def draw(self, g, x, y, w, h):
        c = self.c
        st = self.store
        game, award = now_playing(st)
        # full-area art background
        if game and self.app.settings["art_backgrounds"]:
            art = game.get("ImageIngame") or game.get("ImageTitle")
            if art:
                g.image(art, x, y, w, h, "cover blur", None)
                g.vgradient(x, y, w, h, c["bg_top"][:3] + (150,), c["bg_bottom"][:3] + (250,))
        if not game:
            return empty_note(g, c, "Loading…" if st.busy() else "Play a game with achievements to see it here",
                              x, y, w, h)
        hero_focus = self.zone == "hero"
        ix, iy, isz = x + PAD + 8, y + 26, 190
        g.image(game.get("ImageIcon"), ix, iy, isz, isz, "", c["panel_lo"], radius=22)
        if hero_focus:
            focus_ring(g, c, ix, iy, isz, isz, 22)
        tx = ix + isz + 36
        tw = x + w - PAD - tx
        online = (st.summary or {}).get("Status") == "Online"
        g.text(("NOW PLAYING" if online else "LAST PLAYED") + " · " + ago(game.get("LastPlayed")), tx, iy + 2, 16,
               c["accent"], "bold")
        lines = g.wrap(game.get("Title") or "", 40, "bold", tw, 2)
        yy = iy + 28 + g.text_lines(lines, tx, iy + 28, 40, c["text"], "bold", 48)
        g.text(game.get("ConsoleName") or "", tx, yy + 2, 20, c["dim"], "medium")
        rp = (st.summary or {}).get("RichPresenceMsg")
        if rp:
            g.text(rp, tx, yy + 34, 18, c["text"], "regular", max_w=tw)
        got, total = progress_numbers(award)
        total = total or int(game.get("AchievementsTotal") or 0)
        if total:
            py = iy + isz + 26
            pw = g.text("%d%%" % round(100 * pct(got, total)), ix, py, 44, c["accent"], "bold")
            g.text("%d of %d achievements" % (got, total), ix + pw + 18, py + 18, 20, c["text"], "medium")
            g.progress(ix, py + 62, x + w - PAD - 8 - ix, 12, pct(got, total), c["track"], c["accent"])
        # bottom strip: unlocks + leaderboard
        sh = 178
        sy = y + h - sh - 14
        bw = 360
        sx, sw = x + PAD, w - 2 * PAD - bw - 20
        self._strip_w = sw
        panel(g, c, sx, sy, sw, sh, False, r=18)
        section_title(g, c, "Recent unlocks", sx + 22, sy + 16)
        unlocks = self.visible_unlocks(sw)
        if not unlocks:
            empty_note(g, c, "No recent unlocks", sx, sy + 30, sw, sh - 30)
        for i, a in enumerate(unlocks):
            bx = sx + 22 + i * (self.BADGE + 14)
            achievement_badge(g, c, a, bx, sy + 50, self.BADGE, True)
            if self.zone == "unlocks" and i == self.idx:
                focus_ring(g, c, bx, sy + 50, self.BADGE, self.BADGE, 12)
        if self.zone == "unlocks" and unlocks:
            a = unlocks[min(self.idx, len(unlocks) - 1)]
            g.text("%s · %s" % (a.get("Title") or "", a.get("GameTitle") or ""), sx + 22, sy + sh - 34, 15, c["text"],
                   "medium", max_w=sw - 44)
        draw_widget(g, self.app, sx + sw + 20, sy, bw, sh, self.zone == "board", rows=2)


# ---------------------------------------------------------------- Minimal

class MinimalHome(Screen):
    """A greeting, your numbers, and four quiet shortcuts."""
    title = "Home"

    def __init__(self, app):
        super().__init__(app)
        self.sel = 0

    def rows(self):
        st = self.store
        out = []
        game, award = now_playing(st)
        if game:
            got, total = progress_numbers(award)
            total = total or int(game.get("AchievementsTotal") or 0)
            right = ("%d / %d" % (got, total)) if total else ""
            out.append(("continue", "CONTINUE", game.get("Title") or "", right))
        unlocks = st.recent_unlocks()
        if unlocks:
            a = unlocks[0]
            out.append(("unlock", "LATEST UNLOCK", "%s · %s" % (a.get("Title") or "", a.get("GameTitle") or ""),
                        ago(a.get("DateAwarded"))))
        mode = current_mode(self.app)
        mine = my_standing(st, mode)
        if mine:
            out.append(("board", "LEADERBOARD · " + mode.upper(), standing_message(st, mode) or "",
                        "#%d of %d" % (mine[0], mine[1])))
        if st.friends:
            on = [f for f in sorted_friends(self.app, include_offline=True) if st.friend_online(f["User"])]
            if on:
                text = "%s · %s" % (on[0]["User"], presence(st, on[0]["User"])[1])
            else:
                text = "Nobody's playing right now"
            out.append(("friends", "FRIENDS", text, "%d online" % len(on)))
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
            key = rows[min(self.sel, len(rows) - 1)][0]
            if key == "continue":
                open_now_playing(self.app)
            elif key == "unlock":
                self.app.overlay = AchievementPopup(self.app, self.store.recent_unlocks()[0])
            elif key == "board":
                self.app.push(LeaderboardScreen(self.app))
            elif key == "friends":
                self.app.open_section("Friends", FriendsScreen)
        else:
            return False
        return True

    def draw(self, g, x, y, w, h):
        c = self.c
        st = self.store
        s = st.summary or {}
        lx = x + PAD + 40
        hour = time.localtime().tm_hour
        greet = "Good morning" if 5 <= hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
        if hour < 5:
            greet = "Up late"
        g.text("%s, %s" % (greet, st.user), lx, y + 34, 40, c["text"], "bold")
        bits = ["{:,} points".format(int(s.get("TotalPoints") or 0))]
        cnt = st.counts()
        bits.append("%d games" % cnt["games"])
        if cnt["beaten"] or cnt["mastered"]:
            bits.append("%d beaten" % cnt["beaten"])
        g.text("   ·   ".join(bits), lx, y + 92, 21, c["dim"], "medium")
        rows = self.rows()
        if not rows:
            return empty_note(g, c, "Loading…" if st.busy() else "Nothing to show yet", x, y + 140, w, h - 140)
        self.sel = min(self.sel, len(rows) - 1)
        ry = y + 160
        rw = w - 2 * (PAD + 40)
        rh = 88
        for i, (key, label, text, right) in enumerate(rows):
            focused = i == self.sel
            g.rect(lx, ry, rw, 1, c["panel_hi"])
            if focused:
                g.rrect(lx - 22, ry + 16, 5, rh - 30, 2, c["accent"])
            g.text(label, lx, ry + 16, 14, c["accent"] if focused else c["faint"], "bold")
            rwid = g.text(right, lx + rw, ry + 42, 20, c["accent"] if focused else c["dim"], "medium", "right")
            g.text(text, lx, ry + 38, 26, c["text"] if focused else c["dim"], "medium" if focused else "regular",
                   max_w=rw - rwid - 30)
            ry += rh
        g.rect(lx, ry, rw, 1, c["panel_hi"])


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
