"""Home screen widgets, shared by every layout, and the editor that picks and orders them.

Each widget can draw itself as a card at any size, say what A does, and give a one-line summary
(for the Minimal layout). Layouts read settings["home_widgets"] for which ones to show, in order."""
import time
from datetime import datetime, timedelta, timezone

from ..data import ach_unlocked, ago, parse_time, progress_numbers
from ..theme import DEFAULTS
from ..ui import (PAD, Screen, Scroller, achievement_badge, avatar, draw_status, empty_note, focus_ring, panel,
                  section_title)
from .extras import (HeadToHeadScreen, PickFriend, StatsScreen, TrophyCaseScreen, WantToPlayScreen, bar_chart,
                     buckets, friend_names, range_phrase, series, streaks)
from .games import GameScreen, GamesScreen
from .home import (draw_friends_panel, draw_now_playing, draw_profile_strip, draw_recent_panel, gear_texture,
                   now_playing)
from .leaderboard import LeaderboardScreen, current_mode, draw_widget, my_standing, standing_message
from .people import FriendsScreen, ProfileScreen, RecentScreen, presence, sorted_friends
from .settings import SettingsScreen


# Each layout starts out the way it always looked; the newer widgets begin hidden (page 2, R2).
LAYOUT_WIDGETS = {
    "Hybrid": ["profile", "now", "leaderboard", "recent", "aotw"],
    "Sidebar": ["profile", "now", "leaderboard", "recent", "aotw"],
    "Dashboard": ["now", "profile", "leaderboard", "recent", "aotw", "games"],
    "Console": ["now", "games", "recent", "aotw", "leaderboard", "friends"],
    "Spotlight": ["recent", "leaderboard", "aotw"],
    "Minimal": ["now", "recent", "aotw", "leaderboard", "friends"],
}


def home_keys(app, layout=None):
    """The widgets shown on Home for a layout (default: the current one), in order."""
    layout = layout or app.settings["layout"]
    saved = app.settings["home_widgets"]
    keys = saved.get(layout) if isinstance(saved, dict) else None
    if not isinstance(keys, list):
        keys = LAYOUT_WIDGETS.get(layout, LAYOUT_WIDGETS["Hybrid"])
    return [k for k in keys if k in WIDGETS]


# with no tab bar, the Dashboard always keeps these reachable
DASHBOARD_FIXED = ("profile", "games", "friends")


def hidden_keys(app, layout=None):
    """The widgets switched off for a layout: they live on Home's second page (R2)."""
    layout = layout or app.settings["layout"]
    shown = set(home_keys(app, layout))
    if layout == "Dashboard":
        shown.update(DASHBOARD_FIXED)
    return [k for k in EDITABLE if k not in shown]


def open_hidden(app):
    """R2 on Home: the page with your hidden widgets. Does nothing when none are hidden."""
    if hidden_keys(app):
        app.push(HiddenPage(app))
        return True
    return False


def hidden_hint(app):
    n = len(hidden_keys(app))
    return ("R2", "More widgets") if n else None


def set_home_keys(app, layout, keys):
    saved = app.settings["home_widgets"]
    saved = dict(saved) if isinstance(saved, dict) else {}
    if keys is None:
        saved.pop(layout, None)
    else:
        saved[layout] = list(keys)
    app.settings["home_widgets"] = saved


# ---------------------------------------------------------------- the widgets

class Widget:
    key = label = desc = ""

    def span(self, cols):
        """(columns, half-rows) in a grid of cols columns; two half-rows fill a screen half."""
        return 1, 2

    def draw(self, g, app, x, y, w, h, focused):
        raise NotImplementedError

    def open(self, app):
        pass

    def line(self, app):
        """(label, text, right) for list-style homes, or None to skip."""
        return None


class NowPlaying(Widget):
    key, label, desc = "now", "Now playing", "Your last game, with progress"

    def span(self, cols):
        return (2, 3) if cols == 3 else (min(2, cols), 2)

    def draw(self, g, app, x, y, w, h, focused):
        draw_now_playing(g, app, x, y, w, h, focused, big=h > 400 and w > 500)

    def open(self, app):
        game, _ = now_playing(app.store)
        if game:
            app.push(GameScreen(app, game.get("GameID") or game.get("ID"), game.get("Title")))

    def line(self, app):
        game, award = now_playing(app.store)
        if not game:
            return None
        got, total = progress_numbers(award)
        total = total or int(game.get("AchievementsTotal") or 0)
        return "CONTINUE", game.get("Title") or "", ("%d / %d" % (got, total)) if total else ""


class Profile(Widget):
    key, label, desc = "profile", "Profile", "Your points, rank and games"

    def span(self, cols):
        return (2, 1) if cols == 3 else (1, 2)  # a strip on the 3-column home, a tile elsewhere

    def draw(self, g, app, x, y, w, h, focused):
        if w > 2.4 * h:
            return draw_profile_strip(g, app, x, y, w, h, focused)
        c, st = app.colors, app.store
        s = st.summary or {}
        panel(g, c, x, y, w, h, focused, r=18)
        section_title(g, c, "Profile", x + 22, y + 18)
        av = 84
        avatar(g, c, st.user, x + 22, y + 52, av, s.get("Status") == "Online")
        g.text(st.user, x + 22 + av + 16, y + 66, 19, c["text"], "bold", max_w=w - av - 60)
        g.text("Rank #{:,}".format(int(s["Rank"])) if s.get("Rank") else "Unranked", x + 22 + av + 16, y + 96, 15,
               c["dim"], "medium")
        g.text("{:,}".format(int(s.get("TotalPoints") or 0)), x + 22, y + h - 86, 34, c["accent"], "bold")
        cnt = st.counts()
        g.text("points · %d games · %d beaten" % (cnt["games"], cnt["beaten"]), x + 22, y + h - 40, 15, c["dim"],
               "medium", max_w=w - 44)

    def open(self, app):
        app.open_section("Profile", ProfileScreen)

    def line(self, app):
        s = app.store.summary or {}
        rank = "Rank #{:,}".format(int(s["Rank"])) if s.get("Rank") else "Unranked"
        return "PROFILE", "{:,} points · {}".format(int(s.get("TotalPoints") or 0), rank), \
            "%d games" % app.store.counts()["games"]


class Leaderboard(Widget):
    key, label, desc = "leaderboard", "Leaderboard", "You against your friends"

    def draw(self, g, app, x, y, w, h, focused):
        draw_widget(g, app, x, y, w, h, focused, rows=max(1, min(5, (h - 76) // 62)))

    def open(self, app):
        app.push(LeaderboardScreen(app))

    def line(self, app):
        mode = current_mode(app)
        mine = my_standing(app.store, mode)
        if not mine:
            return "LEADERBOARD", "Add friends to compete", ""
        return "LEADERBOARD · " + mode.upper(), standing_message(app.store, mode) or "", \
            "#%d of %d" % (mine[0], mine[1])


class Recent(Widget):
    key, label, desc = "recent", "Recent unlocks", "Your latest achievements"

    def span(self, cols):
        return (2, 2) if cols == 4 else (1, 2)

    def draw(self, g, app, x, y, w, h, focused):
        draw_recent_panel(g, app, x, y, w, h, focused)

    def open(self, app):
        app.push(RecentScreen(app))

    def line(self, app):
        u = app.store.recent_unlocks()
        if not u:
            return None
        a = u[0]
        return "LATEST UNLOCK", "%s · %s" % (a.get("Title") or "", a.get("GameTitle") or ""), ago(a.get("DateAwarded"))


class Friends(Widget):
    key, label, desc = "friends", "Friends", "Who's online and what they play"

    def draw(self, g, app, x, y, w, h, focused):
        draw_friends_panel(g, app, x, y, w, h, focused, rows=max(1, min(4, (h - 62) // 66)))

    def open(self, app):
        app.open_section("Friends", FriendsScreen)

    def line(self, app):
        st = app.store
        if not st.friends:
            return "FRIENDS", "Add friends in the Friends tab", ""
        on = [f for f in sorted_friends(app, include_offline=True) if st.friend_online(f["User"])]
        text = ("%s · %s" % (on[0]["User"], presence(st, on[0]["User"])[1])) if on else "Nobody's playing right now"
        return "FRIENDS", text, "%d online" % len(on)


class Games(Widget):
    key, label, desc = "games", "Recently played", "Icons of your latest games"

    def draw(self, g, app, x, y, w, h, focused):
        c, st = app.colors, app.store
        panel(g, c, x, y, w, h, focused, r=18)
        games = st.recent_games()
        cnt = st.counts()
        section_title(g, c, "Games", x + 22, y + 18, "%d played" % cnt["games"])
        if not games:
            return empty_note(g, c, "Loading…" if st.busy() else "No games yet", x, y + 30, w, h - 30)
        size, gap = 76, 12
        per_row = max(1, (w - 44 + gap) // (size + gap))
        rows = max(1, (h - 70) // (size + gap))
        for i, gm in enumerate(games[:per_row * rows]):
            gx = x + 22 + (i % per_row) * (size + gap)
            gy = y + 54 + (i // per_row) * (size + gap)
            g.image(gm.get("ImageIcon"), gx, gy, size, size, "", c["panel_lo"], radius=12)

    def open(self, app):
        app.open_section("Games", GamesScreen)

    def line(self, app):
        cnt = app.store.counts()
        return "GAMES", "%d games with progress · %d beaten" % (cnt["games"], cnt["beaten"]), ""


class Aotw(Widget):
    key, label, desc = "aotw", "Achievement of the Week", "RetroAchievements' weekly challenge"

    def span(self, cols):
        return min(2, cols), 2

    @staticmethod
    def data(app):
        a = app.store.aotw()
        a = a if isinstance(a, dict) else None
        gid = ((a or {}).get("Game") or {}).get("ID")
        if gid:
            app.store.load_game(gid)
        info = app.store.game(gid) if gid else None
        return a, gid, info

    def status(self, app, a, info):
        ach = (a or {}).get("Achievement") or {}
        mine = ((info or {}).get("Achievements") or {}).get(str(ach.get("ID")))
        if info is None:
            return "Checking…", app.colors["dim"]
        if mine and ach_unlocked(mine):
            return "You have it!", app.colors["good"]
        return "Not unlocked yet", app.colors["dim"]

    def draw(self, g, app, x, y, w, h, focused):
        c = app.colors
        a, gid, info = self.data(app)
        panel(g, c, x, y, w, h, focused, r=20)
        art = (info or {}).get("ImageIngame") or (info or {}).get("ImageTitle")
        if art and app.settings["art_backgrounds"]:
            g.image(art, x, y, w, h, "cover blur", None, radius=20)
            g.vgradient(x, y, w, h, c["panel"][:3] + (170,), c["panel"][:3] + (240,))
            if focused:
                focus_ring(g, c, x, y, w, h, 20)
        if not a:
            msg = "Loading…" if app.store.fetching("aotw") or app.store.busy() else "Couldn't load this week's challenge"
            return empty_note(g, c, msg, x, y, w, h)
        ach, game, console = a.get("Achievement") or {}, a.get("Game") or {}, a.get("Console") or {}
        status, scol = self.status(app, a, info)
        wide = w >= 760
        size = min(150 if wide else 96, h - 60)
        bx, by = x + 26, (y + (h - size) // 2 if wide else y + 46)
        achievement_badge(g, c, ach, bx, by, size, True)
        tx = bx + size + 26
        tw = x + w - 26 - tx - (220 if wide else 0)
        g.text("ACHIEVEMENT OF THE WEEK", (tx if wide else x + 26), y + (30 if wide else 18), 15 if wide else 13,
               c["accent"], "bold", max_w=w - 52)
        ty = y + (54 if wide else 46)
        g.text(ach.get("Title") or "", tx, ty, 30 if wide else 21, c["text"], "bold", max_w=tw)
        lines = g.wrap(ach.get("Description") or "", 18 if wide else 15, "regular", tw, 2 if wide else 3)
        g.text_lines(lines, tx, ty + (46 if wide else 34), 18 if wide else 15, c["text"], "regular", 25 if wide else 20)
        g.text("%s · %s" % (game.get("Title") or "", console.get("Title") or ""),
               tx if wide else x + 26, y + (160 if wide else h - 62), 17 if wide else 14, c["dim"], "medium",
               max_w=tw if wide else w - 52)
        left_txt = ""
        start = parse_time(a.get("StartAt"))
        if start:
            left = (start + timedelta(days=7) - datetime.now(timezone.utc)).total_seconds()
            if left > 0:
                days = int(left // 86400)
                left_txt = ("%d days left" % days) if days >= 1 else "Last day!"
        if not wide:
            g.text("%s pts · %s" % (ach.get("Points", 0), status), x + 26, y + h - 36, 15, scol, "bold",
                   max_w=w - 52 - 110)
            g.text(left_txt, x + w - 26, y + h - 36, 14, c["faint"], "bold", "right")
            return
        if left_txt:
            g.text(left_txt, tx, y + 190, 16, c["faint"], "bold")
        rx = x + w - 30
        g.rrect(rx - 110, y + 30, 110, 34, 17, c["accent"])
        g.text("%s pts" % ach.get("Points", 0), rx - 55, y + 47, 18, c["accent_text"], "bold", "center",
               valign="middle")
        g.text(status, rx, y + 84, 20, scol, "bold", "right")
        total, got = int(a.get("TotalPlayers") or 0), int(a.get("UnlocksCount") or 0)
        if total:
            g.text("%s of %s players" % ("{:,}".format(got) + ("+" if got >= 500 else ""), "{:,}".format(total)),
                   rx, y + 116, 15, c["dim"], "medium", "right")
        names = {u.get("User", "").lower() for u in a.get("Unlocks") or []}
        friends = [n for n in friend_names(app.store) if n.lower() in names]
        if friends:
            g.text("Friends: " + ", ".join(friends[:3]), rx, y + 142, 15, c["accent2"], "bold", "right", max_w=220)

    def open(self, app):
        a, gid, _ = self.data(app)
        if gid:
            app.push(GameScreen(app, gid, a["Game"].get("Title")))

    def line(self, app):
        a, gid, info = self.data(app)
        if not a:
            return None
        ach = a.get("Achievement") or {}
        return "ACHIEVEMENT OF THE WEEK", "%s · %s" % (ach.get("Title") or "", (a.get("Game") or {}).get("Title") or ""), \
            self.status(app, a, info)[0]


class Stats(Widget):
    key, label, desc = "stats", "Stats", "Points over time and streaks"

    def draw(self, g, app, x, y, w, h, focused):
        c = app.colors
        panel(g, c, x, y, w, h, focused, r=18)
        section_title(g, c, "Stats", x + 22, y + 18)
        earned = app.store.earned()
        if earned is None:
            return empty_note(g, c, "Loading…", x, y + 40, w, h - 40)
        rng = app.settings["stats_range"]
        bks = buckets(rng, earned)
        vals = series(earned, bks)
        g.text("{:,}".format(sum(vals)), x + 22, y + 52, 40, c["accent"], "bold")
        g.text("points, " + range_phrase(rng), x + 22, y + 102, 15, c["dim"], "medium", max_w=w - 44)
        cur, _ = streaks(earned)
        if cur:
            g.text("%d-day streak" % cur, x + w - 22, y + 18, 15, c["good"], "bold", "right")
        ch = h - 160
        if ch > 30:
            bar_chart(g, c, vals, x + 22, y + h - ch - 24, w - 44, ch)

    def open(self, app):
        app.push(StatsScreen(app))

    def line(self, app):
        earned = app.store.earned()
        if earned is None:
            return None
        rng = app.settings["stats_range"]
        pts = sum(series(earned, buckets(rng, earned)))
        cur, _ = streaks(earned)
        return "STATS", "{:,} points, {}".format(pts, range_phrase(rng)), ("%d-day streak" % cur) if cur else ""


class Trophies(Widget):
    key, label, desc = "trophies", "Trophy case", "Every badge you've earned"

    def draw(self, g, app, x, y, w, h, focused):
        c = app.colors
        panel(g, c, x, y, w, h, focused, r=18)
        section_title(g, c, "Trophy case", x + 22, y + 18)
        earned = app.store.earned()
        if earned is None:
            return empty_note(g, c, "Loading…", x, y + 40, w, h - 40)
        g.text(str(len(earned)), x + 22, y + 52, 40, c["text"], "bold")
        g.text("badges earned", x + 22, y + 102, 15, c["dim"], "medium")
        size, gap = 58, 10
        n = max(1, (w - 44 + gap) // (size + gap))
        rows = max(0, min(2, (h - 150) // (size + gap)))
        for i, a in enumerate(earned[:n * rows]):
            bx = x + 22 + (i % n) * (size + gap)
            by = y + h - rows * (size + gap) - 12 + (i // n) * (size + gap)
            achievement_badge(g, c, a, bx, by, size, True)

    def open(self, app):
        app.push(TrophyCaseScreen(app))

    def line(self, app):
        e = app.store.earned()
        return None if e is None else ("TROPHY CASE", "%d badges earned" % len(e), "")


class WantToPlay(Widget):
    key, label, desc = "wtp", "Want to Play", "Your backlog"

    def draw(self, g, app, x, y, w, h, focused):
        c = app.colors
        panel(g, c, x, y, w, h, focused, r=18)
        section_title(g, c, "Want to Play", x + 22, y + 18)
        wtp = app.store.want_to_play()
        if wtp is None:
            return empty_note(g, c, "Loading…", x, y + 40, w, h - 40)
        g.text(str(len(wtp)), x + 22, y + 52, 40, c["text"], "bold")
        g.text("games on your list", x + 22, y + 102, 15, c["dim"], "medium")
        if not wtp:
            return g.text("Press A to find games", x + 22, y + h - 40, 15, c["faint"], "medium", max_w=w - 44)
        size, gap = 66, 10
        if h - 150 < size:
            return
        for i, gm in enumerate(wtp[:max(1, (w - 44 + gap) // (size + gap))]):
            g.image(gm.get("ImageIcon"), x + 22 + i * (size + gap), y + h - size - 22, size, size, "", c["panel_lo"],
                    radius=10)

    def open(self, app):
        app.push(WantToPlayScreen(app))

    def line(self, app):
        wtp = app.store.want_to_play()
        if wtp is None:
            return None
        return "WANT TO PLAY", (wtp[0].get("Title") if wtp else "Nothing on your list yet"), "%d games" % len(wtp)


class HeadToHead(Widget):
    key, label, desc = "h2h", "Head-to-head", "Take on a friend, game by game"

    def draw(self, g, app, x, y, w, h, focused):
        c, st = app.colors, app.store
        panel(g, c, x, y, w, h, focused, r=18)
        section_title(g, c, "Head-to-head", x + 22, y + 18)
        names = friend_names(st)
        g.text(str(len(names)), x + 22, y + 52, 40, c["text"], "bold")
        g.text("friends to take on", x + 22, y + 102, 15, c["dim"], "medium")
        av = 58
        if h - 150 < av:
            return
        ay = y + h - av - 22
        avatar(g, c, st.user, x + 22, ay, av)
        g.text("VS", x + 22 + av + 18, ay + av // 2, 20, c["accent"], "bold", valign="middle")
        for i, n in enumerate(names[:max(1, (w - 160) // (av - 14))][:4]):
            avatar(g, c, n, x + 22 + av + 60 + i * (av - 14), ay, av)

    def open(self, app):
        app.overlay = PickFriend(app, "Head-to-head with…", lambda n: app.push(HeadToHeadScreen(app, n)))

    def line(self, app):
        n = len(app.store.friends)
        return "HEAD-TO-HEAD", "Take on a friend, game by game" if n else "Add friends to take them on", \
            "%d friends" % n


class SettingsTile(Widget):
    """Only on the Dashboard layout (it has no tab bar)."""
    key, label = "settings", "Settings"

    def draw(self, g, app, x, y, w, h, focused):
        c = app.colors
        st = app.settings
        panel(g, c, x, y, w, h, focused, r=18)
        size = min(104, h - 130)
        if focused and st["animations"]:
            self.angle = (getattr(self, "angle", 0.0) + 0.6) % 360
        tex = gear_texture(g, size, c["accent"] if focused else c["dim"])
        gx, gy = x + (w - size) // 2, y + (h - size) // 2 - 30
        g.circle(gx + size / 2, gy + size / 2, size // 2 + 16, c["panel_lo"])
        g.blit(tex, gx, gy, size, size, getattr(self, "angle", 0.0))
        g.text("Settings", x + w // 2, gy + size + 26, 24, c["text"], "bold", "center")
        g.text("Look, home screen, account", x + w // 2, gy + size + 60, 14, c["dim"], "medium", "center",
               max_w=w - 30)

    def open(self, app):
        app.push(SettingsScreen(app))


WIDGETS = {w.key: w for w in (NowPlaying(), Profile(), Leaderboard(), Recent(), Aotw(), Stats(), Trophies(),
                              Friends(), Games(), WantToPlay(), HeadToHead(), SettingsTile())}
EDITABLE = [k for k in WIDGETS if k != "settings"]


# ---------------------------------------------------------------- grid home (Hybrid, Sidebar, Dashboard)

class WidgetGrid(Screen):
    """Widgets packed into a grid of cols columns; scrolls when they don't fit."""
    title = "Home"
    GAP = 18

    def __init__(self, app, cols=3):
        super().__init__(app)
        self.cols = cols
        self.sel_key = None
        self.scroll = Scroller()
        self.row_h = 272

    def keys(self):
        return home_keys(self.app)

    def hints(self):
        return [("A", "Open"), hidden_hint(self.app)]

    def placed(self):
        """[(key, col, row, colspan, rowspan)] packed densely, in order."""
        occ, out = set(), []
        for k in self.keys():
            cs, rs = WIDGETS[k].span(self.cols)
            r = 0
            while True:
                spot = None
                for col in range(0, self.cols - cs + 1):
                    if all((col + i, r + j) not in occ for i in range(cs) for j in range(rs)):
                        spot = col
                        break
                if spot is not None:
                    for i in range(cs):
                        for j in range(rs):
                            occ.add((spot + i, r + j))
                    out.append((k, spot, r, cs, rs))
                    break
                r += 1
        return out

    def current(self, cells):
        for i, cell in enumerate(cells):
            if cell[0] == self.sel_key:
                return i
        if cells:
            self.sel_key = cells[0][0]
        return 0

    def handle(self, btn):
        cells = self.placed()
        if not cells:
            return False
        i = self.current(cells)
        k, col, row, cs, rs = cells[i]
        if btn == "a":
            WIDGETS[k].open(self.app)
            return True
        if btn == "r2":
            return open_hidden(self.app)
        if btn not in ("up", "down", "left", "right"):
            return False
        best, best_score = None, None
        for j, (k2, c2, r2, cs2, rs2) in enumerate(cells):
            if j == i:
                continue
            col_overlap = c2 < col + cs and col < c2 + cs2
            row_overlap = r2 < row + rs and row < r2 + rs2
            if btn == "down" and r2 >= row + rs:
                score = (r2 - row, 0 if col_overlap else abs(c2 - col))
            elif btn == "up" and r2 + rs2 <= row:
                score = (row - (r2 + rs2), 0 if col_overlap else abs(c2 - col))
            elif btn == "right" and c2 >= col + cs and row_overlap:
                score = (c2 - col, abs(r2 - row))
            elif btn == "left" and c2 + cs2 <= col and row_overlap:
                score = (col - c2, abs(r2 - row))
            else:
                continue
            if best_score is None or score < best_score:
                best, best_score = j, score
        if best is None:
            return btn != "up"  # up from the top row: nothing to do
        self.sel_key = cells[best][0]
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        cells = self.placed()
        if not cells:
            return empty_note(g, c, "Your home screen is empty. Add widgets in Settings > Home screen.", x, y, w, h)
        i = self.current(cells)
        gap = self.GAP
        self.row_h = rh = (h - 28 - 3 * gap) // 4  # one half-row: four of them fill the screen
        cw = (w - 2 * PAD - gap * (self.cols - 1)) / self.cols
        rows = max(r + rs for _k, _c, r, _cs, rs in cells)
        _k, _c, r0, _cs, rs0 = cells[i]
        self.scroll.follow(r0 * (rh + gap), rs0 * rh + (rs0 - 1) * gap, h - 28, rows * (rh + gap) - gap)
        g.push_clip(x, y, w, h)
        top = y + 14 - int(self.scroll.offset)
        for j, (k, col, row, cs, rs) in enumerate(cells):
            px = int(x + PAD + col * (cw + gap))
            py = top + row * (rh + gap)
            pw = int(cs * cw + (cs - 1) * gap)
            ph = rs * rh + (rs - 1) * gap
            if py > y + h or py + ph < y:
                continue
            WIDGETS[k].draw(g, self.app, px, py, pw, ph, j == i)
        g.pop_clip()


class DashboardGrid(WidgetGrid):
    """Dashboard layout: the whole app is one screen of tiles (no tab bar)."""
    title = "RA Hub"

    def __init__(self, app):
        super().__init__(app, cols=4)

    def keys(self):
        keys = home_keys(self.app)
        # with no tab bar, make sure the main sections stay reachable
        for k in DASHBOARD_FIXED:
            if k not in keys:
                keys.append(k)
        return keys + ["settings"]

    def hints(self):
        return [("A", "Open"), hidden_hint(self.app), ("START", "Refresh"), ("B", "Quit")]

    def draw_header(self, g):
        c = self.c
        g.text("RA Hub", PAD, 18, 30, c["text"], "bold")
        tw = g.text_size("RA Hub", 30, "bold")[0]
        g.text(self.store.user, PAD + tw + 16, 28, 20, c["dim"], "medium")
        draw_status(g, c, self.app)


# ---------------------------------------------------------------- editor

class HomeEditor(Screen):
    """Settings > Home screen: turn widgets on/off and order them, with a live preview."""
    title = "Home screen"
    ROW_H = 66

    @property
    def subtitle(self):
        return "Widgets for the %s layout · hidden ones are on page 2 (R2)" % self.layout

    def __init__(self, app):
        super().__init__(app)
        self.layout = app.settings["layout"]
        on = home_keys(app)
        self.order = on + [k for k in EDITABLE if k not in on]
        self.sel = 0
        self.scroll = Scroller()
        self.preview = None

    def enabled(self):
        return set(home_keys(self.app))

    def save(self, enabled):
        set_home_keys(self.app, self.layout, [k for k in self.order if k in enabled])

    def hints(self):
        return [("A", "On / off"), ("L1 R1", "Move"), ("R-STICK", "Scroll preview"), ("X", "Reset"), ("B", "Done")]

    def handle(self, btn):
        n = len(self.order)
        on = self.enabled()
        k = self.order[self.sel]
        if btn == "b":
            self.app.pop()
        elif btn == "down":
            self.sel = min(n - 1, self.sel + 1)
        elif btn == "up":
            self.sel = max(0, self.sel - 1)
        elif btn == "a":
            on.symmetric_difference_update({k})
            self.save(on)
        elif btn in ("l1", "r1"):
            j = self.sel + (-1 if btn == "l1" else 1)
            if 0 <= j < n:
                self.order[self.sel], self.order[j] = self.order[j], self.order[self.sel]
                self.sel = j
                self.save(on)
        elif btn in ("rs_up", "rs_down"):  # right stick moves around inside the preview
            if self.preview is not None:
                self.preview.handle(btn[3:])
        elif btn == "x":
            set_home_keys(self.app, self.layout, None)
            on = home_keys(self.app)
            self.order = on + [k for k in EDITABLE if k not in on]
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        on = self.enabled()
        lw = 500
        lx, ly, lh = x + PAD, y + 16, h - 32
        self.scroll.follow(self.sel * (self.ROW_H + 8), self.ROW_H, lh, len(self.order) * (self.ROW_H + 8))
        g.push_clip(lx - 6, ly - 6, lw + 12, lh + 12)
        top = ly - int(self.scroll.offset)
        pos = 0
        for i, k in enumerate(self.order):
            ry = top + i * (self.ROW_H + 8)
            wd = WIDGETS[k]
            focused = i == self.sel
            panel(g, c, lx, ry, lw, self.ROW_H, focused, r=14)
            # switch
            sx, sy = lx + lw - 74, ry + (self.ROW_H - 30) // 2
            g.rrect(sx, sy, 54, 30, 15, c["accent"] if k in on else c["panel_lo"])
            g.circle(sx + (39 if k in on else 15), sy + 15, 11, c["accent_text"] if k in on else c["faint"])
            if k in on:
                pos += 1
                g.text(str(pos), lx + 30, ry + self.ROW_H // 2, 18, c["accent"], "bold", "center", valign="middle")
            g.text(wd.label, lx + 56, ry + 12, 19, c["text"] if k in on else c["dim"], "bold", max_w=lw - 150)
            g.text(wd.desc, lx + 56, ry + 38, 14, c["dim"], "medium", max_w=lw - 150)
        g.pop_clip()
        # live preview of the home screen in the current layout
        px = lx + lw + 28
        pw = x + w - PAD - px
        ph = int(pw * 9 / 16)
        py = ly + (lh - ph) // 2 - 10
        g.rrect(px - 6, py - 6, pw + 12, ph + 12, 14, c["panel_hi"])
        if self.preview is None:
            self.preview = self.app.make_root()
            if hasattr(self.preview, "select"):
                self.preview.select("Home")
        self.app.render_scene(self.preview, px, py, pw, ph)
        g.text("Preview · " + self.app.settings["layout"] + " layout", px + pw // 2, py + ph + 22, 15, c["dim"],
               "medium", "center")


# ---------------------------------------------------------------- Home, page 2

class HiddenPage(WidgetGrid):
    """Home's second page: the widgets you switched off, still one press of R2 away."""
    title = "More widgets"
    subtitle = "Hidden from Home"

    def __init__(self, app):
        super().__init__(app, cols=3)

    def keys(self):
        return hidden_keys(self.app)

    def placed(self):
        # here every widget is a plain card, so the page reads as a tidy grid
        out = []
        for i, k in enumerate(self.keys()):
            wide = WIDGETS[k].span(3)[0] > 1
            out.append((k, wide))
        cells, occ = [], set()
        for k, wide in out:
            cs = 2 if wide else 1
            r = 0
            while True:
                col = next((c0 for c0 in range(0, 4 - cs)
                            if all((c0 + i, r + j) not in occ for i in range(cs) for j in range(2))), None)
                if col is not None:
                    for i in range(cs):
                        for j in range(2):
                            occ.add((col + i, r + j))
                    cells.append((k, col, r, cs, 2))
                    break
                r += 2
        return cells

    def hints(self):
        return [("A", "Open"), ("Y", "Show on Home"), ("R2", "Back"), ("B", "Back")]

    def handle(self, btn):
        if btn in ("b", "r2", "l2"):
            self.app.pop()
            return True
        if btn == "y":
            cells = self.placed()
            if cells:
                k = cells[self.current(cells)][0]
                layout = self.app.settings["layout"]
                set_home_keys(self.app, layout, home_keys(self.app, layout) + [k])
                self.app.sound.play("chime")
                self.sel_key = None
                if not self.keys():
                    self.app.pop()
            return True
        return super().handle(btn)
