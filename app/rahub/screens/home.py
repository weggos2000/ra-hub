"""Home building blocks: panels shared by the layouts, the Console home and the tab bar."""
import math
import time

from ..data import PREFS, ago, nice_date, progress_numbers
from ..ui import (CONTENT_H, PAD, W, Screen, Scroller, approach, avatar, achievement_badge, draw_status,
                  empty_note, focus_ring, game_progress_numbers, panel, pct, section_title)
from .games import AchievementPopup, GameScreen, GamesScreen
from .people import (FriendScreen, FriendsScreen, ProfileScreen, RecentScreen, friend_row, presence,
                     sorted_friends)
from .settings import SettingsScreen
from .leaderboard import LeaderboardScreen, current_mode, draw_widget, medal_color, my_standing, ranked


def now_playing(store):
    """The game you played last, with whatever we know about your progress on it."""
    s = store.summary or {}
    games = store.recent_games()
    g = games[0] if games else (s.get("LastGame") or None)
    if not g:
        return None, None
    gid = g.get("GameID") or g.get("ID")
    award = (s.get("Awarded") or {}).get(str(gid)) or {}
    return g, award


def draw_now_playing(g, app, x, y, w, h, focused, big=True):
    c = app.colors
    st = app.store
    game, award = now_playing(st)
    panel(g, c, x, y, w, h, focused, r=20)
    if not game:
        return empty_note(g, c, "Loading…" if st.busy() else "Play a game with achievements to see it here", x, y, w, h)
    bg = (game.get("ImageIngame") or game.get("ImageTitle")) if app.settings["art_backgrounds"] else None
    if bg:
        g.image(bg, x, y, w, h, "cover blur", None, radius=20)
        g.vgradient(x, y, w, h, c["panel"][:3] + (120,), c["panel"][:3] + (245,))
        if focused:
            focus_ring(g, c, x, y, w, h, 20)
    icon = 150 if big else 110
    g.text("NOW PLAYING" if (st.summary or {}).get("Status") == "Online" else "LAST PLAYED",
           x + 28, y + 24, 15, c["accent"], "bold")
    g.image(game.get("ImageIcon"), x + 28, y + 56, icon, icon, "", c["panel_lo"], radius=16)
    tx = x + 28 + icon + 26
    tw = w - (tx - x) - 28
    lines = g.wrap(game.get("Title") or "", 30 if big else 24, "bold", tw, 2)
    yy = y + 56 + g.text_lines(lines, tx, y + 56, 30 if big else 24, c["text"], "bold", 38 if big else 31)
    g.text("%s · %s" % (game.get("ConsoleName") or "", ago(game.get("LastPlayed"))), tx, yy + 4, 18, c["dim"], "medium",
           max_w=tw)
    rp = (st.summary or {}).get("RichPresenceMsg")
    if rp and big:
        rl = g.wrap(rp, 18, "regular", w - 56, 2)
        g.text_lines(rl, x + 28, y + 56 + icon + 24, 18, c["text"], "regular", 25)
    elif rp:
        g.text(rp, tx, yy + 36, 18, c["text"], "regular", max_w=tw)
    got, total = progress_numbers(award)
    total = total or int(game.get("AchievementsTotal") or 0)
    if total:
        by = y + h - 58
        g.text("%d of %d achievements" % (got, total), x + 28, by - 4, 18, c["text"], "medium")
        g.text("%d%%" % round(100 * pct(got, total)), x + w - 28, by - 4, 18, c["accent"], "bold", "right")
        g.progress(x + 28, by + 26, w - 56, 12, pct(got, total), c["track"], c["accent"])


def draw_profile_strip(g, app, x, y, w, h, focused):
    c = app.colors
    st = app.store
    s = st.summary or {}
    panel(g, c, x, y, w, h, focused, r=18)
    size = h - 32
    avatar(g, c, st.user, x + 16, y + 16, size, s.get("Status") == "Online")
    tx = x + 16 + size + 20
    g.text(st.user, tx, y + 18, 26, c["text"], "bold")
    rank = ("Rank #{:,}".format(int(s["Rank"])) if s.get("Rank") else "Unranked")
    cnt = st.counts()
    g.text("%s · %d games · %d beaten" % (rank, cnt["games"], cnt["beaten"]), tx, y + 56, 17, c["dim"], "medium",
           max_w=w - (tx - x) - 190)
    g.text("{:,}".format(int(s.get("TotalPoints") or 0)), x + w - 24, y + 16, 34, c["accent"], "bold", "right")
    sub = "points"
    if app.settings["show_softcore"] and not PREFS["hardcore_only"] and s.get("TotalSoftcorePoints"):
        sub = "pts · {:,} softcore".format(int(s["TotalSoftcorePoints"]))
    g.text(sub, x + w - 24, y + 62, 15, c["dim"], "medium", "right")


def draw_friends_panel(g, app, x, y, w, h, focused, rows=3):
    c = app.colors
    st = app.store
    panel(g, c, x, y, w, h, focused, r=18)
    online = sum(1 for f in st.friends if st.friend_online(f["User"]))
    extra = None
    if st.friends:
        extra = "%d online" % online
        mine = my_standing(st, current_mode(app))
        if mine:
            extra += " · you're #%d of %d" % (mine[0], mine[1])
    section_title(g, c, "Friends", x + 22, y + 18, extra)
    fr = sorted_friends(app)
    if not fr:
        msg = "Loading…" if st.busy() else ("Nobody online" if st.friends else "No friends yet")
        return empty_note(g, c, msg, x, y + 30, w, h - 30)
    rh = (h - 62) // rows - 8
    for i, f in enumerate(fr[:rows]):
        name = f["User"]
        on, status = presence(st, name)
        ry = y + 54 + i * (rh + 8)
        size = min(rh - 8, 56)
        avatar(g, c, name, x + 20, ry + (rh - size) // 2, size, on)
        tx = x + 20 + size + 16
        g.text(name, tx, ry + rh // 2 - 26, 19, c["text"], "bold", max_w=w - (tx - x) - 20)
        g.text(status, tx, ry + rh // 2 + 2, 15, c["good"] if on else c["dim"], "medium", max_w=w - (tx - x) - 20)


def draw_recent_panel(g, app, x, y, w, h, focused):
    c = app.colors
    st = app.store
    panel(g, c, x, y, w, h, focused, r=18)
    items = st.recent_unlocks()
    section_title(g, c, "Recent unlocks", x + 22, y + 18)
    if not items:
        return empty_note(g, c, "Loading…" if st.busy() else "No recent unlocks", x, y + 30, w, h - 30)
    size = 72
    n = max(1, (w - 44 + 12) // (size + 12))
    for i, a in enumerate(items[:n]):
        achievement_badge(g, c, a, x + 22 + i * (size + 12), y + 54, size, True)
    latest = items[0]
    ly = y + 54 + size + 18
    if ly + 60 < y + h:
        g.text(latest.get("Title") or "", x + 22, ly, 20, c["text"], "bold", max_w=w - 44)
        g.text("%s · %s pts · %s" % (latest.get("GameTitle") or "", latest.get("Points", 0), ago(latest.get("DateAwarded"))),
               x + 22, ly + 30, 15, c["dim"], "medium", max_w=w - 44)


class ConsoleHome(Screen):
    """Console layout's Home: a big 'continue' hero, then rows you scroll through.
    Rows follow the home widget list; list-like widgets become scrolling rows of cards."""
    title = "Home"
    LIST_ROWS = {"now": "hero", "games": "games", "recent": "unlocks", "leaderboard": "leaderboard",
                 "friends": "friends"}
    HEIGHTS = {"hero": 250, "games": 236, "unlocks": 240, "leaderboard": 216, "friends": 176, "profile": 120,
               "aotw": 250}

    def __init__(self, app):
        super().__init__(app)
        self.row = 0
        self.idx = {"games": 0, "unlocks": 0, "leaderboard": 0, "friends": 0}
        self.hscroll = {k: Scroller() for k in self.idx}
        self.vscroll = Scroller()

    @property
    def ROWS(self):
        from .widgets import home_keys
        return [self.LIST_ROWS.get(k, k) for k in home_keys(self.app)]

    def row_items(self, name):
        st = self.store
        if name == "games":
            return st.recent_games()
        if name == "unlocks":
            return st.recent_unlocks()
        if name == "leaderboard":
            es = ranked(st, current_mode(self.app))
            return es if len(es) > 1 else []
        if name == "friends":
            return sorted_friends(self.app)
        return []

    def hints(self):
        return [("A", "Open")]

    def handle(self, btn):
        rows = self.ROWS
        if not rows:
            return False
        self.row = min(self.row, len(rows) - 1)
        name = rows[self.row]
        if btn == "down":
            if self.row < len(rows) - 1:
                self.row += 1
                return True
            return False
        if btn == "up":
            if self.row > 0:
                self.row -= 1
                return True
            return False
        if btn in ("left", "right") and name in self.idx:
            n = len(self.row_items(name))
            if n:
                d = 1 if btn == "right" else -1
                self.idx[name] = max(0, min(n - 1, self.idx[name] + d))
            return True
        if btn == "a":
            if name not in self.idx:  # hero and card rows
                from .widgets import WIDGETS
                key = "now" if name == "hero" else name
                WIDGETS[key].open(self.app)
                return True
            items = self.row_items(name)
            if not items:
                return True
            item = items[min(self.idx[name], len(items) - 1)]
            if name == "games":
                self.app.push(GameScreen(self.app, item["GameID"], item.get("Title")))
            elif name == "unlocks":
                self.app.overlay = AchievementPopup(self.app, item)
            elif name == "leaderboard":
                self.app.push(LeaderboardScreen(self.app, select=item["name"]))
            elif name == "friends":
                self.app.push(FriendScreen(self.app, item["User"]))
            return True
        return False

    def update(self, dt):
        self.vscroll.update(dt)
        for s in self.hscroll.values():
            s.update(dt)

    def draw(self, g, x, y, w, h):
        from .widgets import WIDGETS
        c = self.c
        rows = self.ROWS
        if not rows:
            return empty_note(g, c, "Your home screen is empty. Add widgets in Settings > Home screen.", x, y, w, h)
        self.row = min(self.row, len(rows) - 1)
        gap = 18
        tops, acc = [], 0
        for name in rows:
            tops.append(acc)
            acc += self.HEIGHTS.get(name, 230) + gap
        cur = rows[self.row]
        self.vscroll.follow(tops[self.row], self.HEIGHTS.get(cur, 230), h - 16, acc, margin=10)
        g.push_clip(x, y, w, h)
        base = y + 12 - int(self.vscroll.offset)
        specs = {
            "games": ("Recently played", 172, 170, self.draw_game_card),
            "unlocks": ("Latest unlocks", 172, 196, self.draw_badge_card),
            "leaderboard": ("Leaderboard · " + current_mode(self.app), 172, 172, self.draw_rank_card),
            "friends": ("Friends", 128, 128, self.draw_friend_card),
        }
        for i, name in enumerate(rows):
            ry = base + tops[i]
            rh = self.HEIGHTS.get(name, 230)
            if ry > y + h or ry + rh < y:
                continue
            focused = i == self.row
            if name == "hero":
                draw_now_playing(g, self.app, x + PAD, ry, w - 2 * PAD, rh, focused, big=False)
            elif name in specs:
                label, cw, ch, fn = specs[name]
                self.draw_row(g, name, label, x, ry, w, rh, cw, ch, fn, focused)
            else:
                WIDGETS[name].draw(g, self.app, x + PAD, ry, w - 2 * PAD, rh, focused)
        g.pop_clip()

    def draw_row(self, g, name, label, x, y, w, h, cw, ch, draw_item, focused_row):
        c = self.c
        items = self.row_items(name)
        count = len(items)
        section_title(g, c, label, x + PAD + 4, y, str(count) if count and name != "leaderboard" else None)
        if not items:
            empty_note(g, c, "Loading…" if self.store.busy() else "Nothing here yet", x, y + 30, w, h - 30)
            return
        gap = 18
        sel = min(self.idx[name], len(items) - 1)
        sc = self.hscroll[name]
        sc.follow(sel * (cw + gap), cw, w - 2 * PAD, len(items) * (cw + gap), margin=12)
        top = y + 36
        for i, item in enumerate(items):
            ix = x + PAD - int(sc.offset) + i * (cw + gap)
            if ix > x + w or ix + cw < x:
                continue
            draw_item(g, item, ix, top, cw, ch, focused_row and i == sel)
        if focused_row:
            item = items[sel]
            cap = self.caption(name, item)
            if cap:
                g.text(cap, x + w - PAD, y, 17, c["text"], "medium", "right", max_w=w // 2)

    def caption(self, name, item):
        if name == "games":
            return "%s · %s" % (item.get("Title") or "", item.get("ConsoleName") or "")
        if name == "unlocks":
            return "%s · %s · %s pts" % (item.get("Title") or "", item.get("GameTitle") or "", item.get("Points", 0))
        if name == "leaderboard":
            mine = my_standing(self.store, current_mode(self.app))
            who = "You" if item["me"] else item["name"]
            return "%s · %s pts%s" % (who, "{:,}".format(item["score"]),
                                     (" · you're #%d of %d" % (mine[0], mine[1])) if mine else "")
        if name == "friends":
            return presence(self.store, item["User"])[1]
        return ""

    def draw_game_card(self, g, item, x, y, w, h, focused):
        c = self.c
        panel(g, c, x, y, w, h, focused, r=16)
        s = 112
        g.image(item.get("ImageIcon"), x + (w - s) // 2, y + 14, s, s, "", c["panel_lo"], radius=12)
        g.text(item.get("Title") or "", x + w // 2, y + 134, 15, c["text"], "bold", "center", max_w=w - 20)

    def draw_badge_card(self, g, item, x, y, w, h, focused):
        """Achievement badge, its name, and the game it belongs to (icon + title)."""
        c = self.c
        panel(g, c, x, y, w, h, focused, r=16)
        s = 96
        achievement_badge(g, c, item, x + (w - s) // 2, y + 14, s, True)
        g.text(item.get("Title") or "", x + w // 2, y + 120, 15, c["text"], "bold", "center", max_w=w - 20)
        icon = self.store.game_icon(item.get("GameID"))
        gy = y + 150
        if icon:
            g.image(icon, x + 12, gy, 30, 30, "", c["panel_lo"], radius=6)
            g.text(item.get("GameTitle") or "", x + 50, gy + 5, 14, c["dim"], "medium", max_w=w - 62)
        else:
            g.text(item.get("GameTitle") or "", x + w // 2, gy + 5, 14, c["dim"], "medium", "center", max_w=w - 20)

    def draw_rank_card(self, g, e, x, y, w, h, focused):
        """One place in the leaderboard row: medal number, avatar, name, points."""
        c = self.c
        medal = medal_color(c, e["rank"])
        panel(g, c, x, y, w, h, focused, r=16, color=None if focused or not e["me"] else c["panel_hi"])
        if medal:
            g.rrect(x + 14, y, w - 28, 5, 2, medal)
        g.text("#%d" % e["rank"], x + 16, y + 14, 20, medal or c["dim"], "bold")
        s = 76
        ax = x + (w - s) // 2
        avatar(g, c, e["name"], ax, y + 22, s, e["online"])
        if medal:
            g.ring(ax - 3, y + 19, s + 6, s + 6, (s + 6) // 2, 3, medal)
        g.text("You" if e["me"] else e["name"], x + w // 2, y + 110, 17, c["accent"] if e["me"] else c["text"], "bold",
               "center", max_w=w - 20)
        g.text("{:,}".format(e["score"]), x + w // 2, y + 136, 16, c["dim"], "medium", "center")

    def draw_friend_card(self, g, item, x, y, w, h, focused):
        c = self.c
        name = item["User"]
        on = self.store.friend_online(name)
        s = 96
        avatar(g, c, name, x + (w - s) // 2, y, s, on)
        if focused:
            focus_ring(g, c, x + (w - s) // 2, y, s, s, s // 2)
        g.text(name, x + w // 2, y + s + 8, 16, c["text"] if focused else c["dim"], "bold", "center", max_w=w)


class TabRoot(Screen):
    """Console-style tabs along the top (L1/R1), each tab a full screen."""

    def __init__(self, app, tabs, style="pill"):
        super().__init__(app)
        self.tabs = tabs  # list of (label, screen)
        self.style = style  # "pill" (moving highlight) or "underline" (Minimal layout)
        self.cur = 0
        self.pill_x = None
        self.pill_w = None

    @property
    def title(self):
        return self.tabs[self.cur][0]

    def screen(self):
        return self.tabs[self.cur][1]

    def select(self, label):
        for i, (l, _s) in enumerate(self.tabs):
            if l == label:
                self.cur = i
                return True
        return False

    def hints(self):
        extra = [("L1 R1", "Tabs")]
        if self.title == "Home" and not isinstance(self.screen(), WidgetGridType()):
            from .widgets import hidden_hint
            extra.insert(0, hidden_hint(self.app))
        if self.title != "Settings":
            extra.append(("SELECT", "Settings"))
        return self.screen().hints() + extra

    def handle(self, btn):
        if btn == "r1":
            self.cur = (self.cur + 1) % len(self.tabs)
            return True
        if btn == "l1":
            self.cur = (self.cur - 1) % len(self.tabs)
            return True
        if self.screen().handle(btn):
            return True
        if btn == "r2" and self.title == "Home":  # page 2: the hidden widgets
            from .widgets import open_hidden
            return open_hidden(self.app)
        if btn == "b" and self.cur != 0:  # B on any other tab goes back to Home first
            self.cur = 0
            return True
        return False

    def update(self, dt):
        self.screen().update(dt)
        self._dt = dt

    def draw_header(self, g):
        c = self.c
        under = self.style == "underline"
        size, weight, spacing = (22, "medium", 36) if under else (24, "bold", 40)
        x = PAD
        pos = []
        for label, _s in self.tabs:
            tw = g.text_size(label, size, weight)[0]
            pos.append((x, tw))
            x += tw + spacing
        tx, tw = pos[self.cur]
        dt = getattr(self, "_dt", 0.016)
        self.pill_x = tx if self.pill_x is None else approach(self.pill_x, tx, dt, 18)
        self.pill_w = tw if self.pill_w is None else approach(self.pill_w, tw, dt, 18)
        if under:
            g.rrect(self.pill_x, 56, self.pill_w, 3, 1, c["accent"])
            for i, (label, _s) in enumerate(self.tabs):
                g.text(label, pos[i][0], 22, size, c["text"] if i == self.cur else c["faint"], weight)
            draw_status(g, c, self.app)
            return
        g.rrect(self.pill_x - 16, 16, self.pill_w + 32, 44, 22, c["accent"])
        for i, (label, _s) in enumerate(self.tabs):
            px, _ = pos[i]
            color = c["accent_text"] if i == self.cur and abs(self.pill_x - px) < 8 else (
                c["text"] if i == self.cur else c["dim"])
            g.text(label, px, 22, 24, color, "bold")
        draw_status(g, c, self.app)

    def draw(self, g, x, y, w, h):
        self.screen().draw(g, x, y, w, h)


_gear_cache = {}


def gear_texture(g, size, color):
    """A cog icon drawn with Pillow (4x supersampled), cached per size and color."""
    key = (size, tuple(color[:3]))
    if key not in _gear_cache:
        from PIL import Image, ImageDraw
        S = size * 4
        im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        cx = cy = S / 2
        r_out, r_body, r_hole = S * 0.48, S * 0.36, S * 0.15
        teeth = 8
        for i in range(teeth):
            a = 2 * math.pi * i / teeth
            hw = 0.17  # tooth half-width, in radians at the body edge
            pts = []
            for ang, rad in ((a - hw, r_body * 0.95), (a - hw * 0.7, r_out), (a + hw * 0.7, r_out), (a + hw, r_body * 0.95)):
                pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
            d.polygon(pts, fill=tuple(color[:3]) + (255,))
        d.ellipse((cx - r_body, cy - r_body, cx + r_body, cy + r_body), fill=tuple(color[:3]) + (255,))
        d.ellipse((cx - r_hole, cy - r_hole, cx + r_hole, cy + r_hole), fill=(0, 0, 0, 0))
        im = im.resize((size, size), Image.LANCZOS)
        _gear_cache[key] = g.pil_texture(im)
    return _gear_cache[key]


def WidgetGridType():
    from .widgets import WidgetGrid
    return WidgetGrid
