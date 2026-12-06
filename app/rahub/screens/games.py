"""Game library grid, a game's achievement list, and the achievement detail popup."""
from ..data import PREFS, ach_unlocked, ago, badge, nice_date, progress_numbers, unlock_info
from ..theme import CHOICES
from ..ui import (PAD, Screen, Scroller, achievement_badge, avatar, award_chip, empty_note, focus_ring,
                  game_progress_numbers, mode_pill, panel, pct, section_title)

SORTS = CHOICES["game_sort"]


class GamesScreen(Screen):
    title = "Games"
    COLS = 4

    def __init__(self, app):
        super().__init__(app)
        self.sel = 0
        self.console = "All consoles"
        self.scroll = Scroller()

    def consoles(self):
        names = sorted({p.get("ConsoleName") or "?" for p in self.store.progress})
        return ["All consoles"] + names

    @property
    def subtitle(self):
        return None if self.console == "All consoles" else self.console

    @property
    def sort(self):
        return self.app.settings["game_sort"]

    def items(self):
        games = list(self.store.progress)
        if self.console != "All consoles":
            games = [p for p in games if (p.get("ConsoleName") or "?") == self.console]
        if self.app.settings["hide_empty_games"]:
            games = [p for p in games if game_progress_numbers(p)[0] > 0]
        recent = lambda p: p.get("MostRecentAwardedDate") or ""
        if self.sort == "Progress":
            games.sort(key=lambda p: -pct(*game_progress_numbers(p)))
        elif self.sort == "Name":
            games.sort(key=lambda p: (p.get("Title") or "").lower())
        elif self.sort == "Console":
            games.sort(key=recent, reverse=True)
            games.sort(key=lambda p: (p.get("ConsoleName") or "").lower())
        else:
            games.sort(key=recent, reverse=True)
        return games

    def hints(self):
        short = self.console if self.console == "All consoles" else self.console.split("/")[0]
        short = short if len(short) < 20 else short[:18] + "…"
        return [("A", "Open"), ("X", short if self.console == "All consoles" else "Console: " + short),
                ("Y", "Sort: " + self.sort)]

    def handle(self, btn):
        n = len(self.items()) + 1  # + the "Find games" tile
        if btn == "y":
            self.app.settings["game_sort"] = SORTS[(SORTS.index(self.sort) + 1) % len(SORTS)]
            self.sel = 0
            return True
        if btn == "x":
            cs = self.consoles()
            self.console = cs[(cs.index(self.console) + 1) % len(cs)] if self.console in cs else cs[0]
            self.sel = 0
            return True
        if not n:
            return False
        if btn == "right":
            self.sel = min(n - 1, self.sel + 1)
        elif btn == "left":
            self.sel = max(0, self.sel - 1)
        elif btn == "down":
            self.sel = min(n - 1, self.sel + self.COLS)
        elif btn == "up":
            if self.sel < self.COLS:
                return False
            self.sel -= self.COLS
        elif btn == "a":
            items = self.items()
            if self.sel >= len(items):
                from .extras import FindGamesScreen
                self.app.push(FindGamesScreen(self.app))
                return True
            g = items[self.sel]
            self.app.push(GameScreen(self.app, g["GameID"], g.get("Title")))
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        items = self.items()
        if not items:
            return empty_note(g, c, "Loading your games…" if self.store.busy() else "No games with achievements yet",
                              x, y, w, h)
        gap = 22
        tw = (w - 2 * PAD - gap * (self.COLS - 1)) // self.COLS
        th = 286
        self.sel = min(self.sel, len(items))
        row = self.sel // self.COLS
        rows = (len(items) + 1 + self.COLS - 1) // self.COLS
        self.scroll.follow(row * (th + gap), th, h - 24, rows * (th + gap))
        g.push_clip(x, y, w, h)
        top = y + 16 - int(self.scroll.offset)
        for i, p in enumerate(items):
            r, col = divmod(i, self.COLS)
            tx = x + PAD + col * (tw + gap)
            ty = top + r * (th + gap)
            if ty > y + h or ty + th < y:
                continue
            self.draw_tile(g, p, tx, ty, tw, th, i == self.sel)
        r, col = divmod(len(items), self.COLS)
        tx, ty = x + PAD + col * (tw + gap), top + r * (th + gap)
        focused = self.sel == len(items)
        panel(g, c, tx, ty, tw, th, focused, color=None if focused else c["panel_lo"])
        g.circle(tx + tw // 2, ty + 100, 44, c["accent"] if focused else c["panel_hi"])
        g.text("+", tx + tw // 2, ty + 98, 56, c["accent_text"] if focused else c["dim"], "bold", "center",
               valign="middle")
        g.text("Find games", tx + tw // 2, ty + 176, 21, c["text"], "bold", "center")
        g.text("Browse any console", tx + tw // 2, ty + 210, 15, c["dim"], "medium", "center")
        g.pop_clip()

    def draw_tile(self, g, p, x, y, w, h, focused):
        c = self.c
        panel(g, c, x, y, w, h, focused)
        icon = 116
        g.image(p.get("ImageIcon"), x + (w - icon) // 2, y + 20, icon, icon, "", c["panel_lo"], radius=14)
        title_lines = g.wrap(p.get("Title") or "", 19, "bold", w - 32, 2)
        g.text_lines(title_lines, x + 16, y + 148, 19, c["text"], "bold", 25)
        g.text(p.get("ConsoleName") or "", x + 16, y + 204, 16, c["dim"], "medium", max_w=w - 32)
        got, total = game_progress_numbers(p)
        g.progress(x + 16, y + 238, w - 32, 10, pct(got, total), c["track"],
                   c["mastered"] if got and got == total else c["accent2"])
        g.text("%d / %d" % (got, total), x + 16, y + 254, 16, c["dim"], "medium")
        award_chip(g, c, p.get("HighestAwardKind"), x + w - 16, y + 252, right=True)


FILTERS = CHOICES["ach_filter"]


def own_filters():
    """Hardcore/Softcore filters only make sense when softcore unlocks count."""
    return ["All", "Unlocked", "Locked", "Missable"] if PREFS["hardcore_only"] else FILTERS


# RetroAchievements' achievement types; untyped ones get no tag
MISSABLE_RED = (232, 88, 72)
TYPE_TAGS = {"missable": "MISSABLE", "progression": "PROGRESSION", "win_condition": "WIN CONDITION"}


def is_missable(a):
    return (a.get("Type") or "") == "missable"


def type_tag(g, c, a, x, y, right=False):
    """Draws the achievement's type as a small tag; returns its width (0 if it has no type)."""
    t = a.get("Type") or ""
    label = TYPE_TAGS.get(t)
    if not label:
        return 0
    col = {"missable": MISSABLE_RED, "progression": c["accent2"], "win_condition": c["mastered"]}[t]
    tw = g.text_size(label, 13, "bold")[0] + 18
    if right:
        x -= tw
    if t == "missable":  # the one that matters: filled, so it stands out
        g.rrect(x, y, tw, 24, 12, col)
        g.text(label, x + tw // 2, y + 12, 13, (255, 255, 255), "bold", "center", valign="middle")
    else:
        g.ring(x, y, tw, 24, 12, 2, col)
        g.text(label, x + tw // 2, y + 12, 13, col, "bold", "center", valign="middle")
    return tw


def filter_achievements(achs, f):
    if f == "Missable":
        return [a for a in achs if is_missable(a)]
    if f == "Unlocked":
        return [a for a in achs if ach_unlocked(a)]
    if f == "Locked":
        return [a for a in achs if not ach_unlocked(a)]
    if f == "Hardcore":
        return [a for a in achs if a.get("DateEarnedHardcore")]
    if f == "Softcore":  # unlocked in softcore only, not (yet) in hardcore
        return [a for a in achs if a.get("DateEarned") and not a.get("DateEarnedHardcore")]
    return achs
COMPARE_FILTERS = ["All", "They have, you don't", "You have, they don't", "Both have", "Neither has"]


def rarity(a, game):
    players = int((game or {}).get("NumDistinctPlayers") or 0)
    n = a.get("NumAwardedHardcore") if PREFS["hardcore_only"] else a.get("NumAwarded")
    if not players or n is None:
        return None
    return int(n) / players


def order_achievements(achs, how, game=None):
    disp = lambda a: (int(a.get("DisplayOrder") or 0), int(a.get("ID") or 0))
    if how == "Game order":
        achs.sort(key=disp)
    elif how == "Points":
        achs.sort(key=lambda a: (-int(a.get("Points") or 0),) + disp(a))
    elif how == "Rarest first":
        achs.sort(key=lambda a: (rarity(a, game) if rarity(a, game) is not None else 2.0,) + disp(a))
    elif how == "Locked first":
        achs.sort(key=lambda a: (ach_unlocked(a),) + disp(a))
    else:
        achs.sort(key=lambda a: (not ach_unlocked(a),) + disp(a))
    return achs


class counting:
    """Temporarily count unlocks as hardcore-only (or not), for one comparison screen."""

    def __init__(self, hardcore):
        self.hardcore = hardcore

    def __enter__(self):
        self.saved = PREFS["hardcore_only"]
        if self.hardcore is not None:
            PREFS["hardcore_only"] = self.hardcore

    def __exit__(self, *exc):
        PREFS["hardcore_only"] = self.saved


class GameScreen(Screen):
    """A game's achievements. With friend= set, it compares your unlocks with theirs,
    counting either hardcore unlocks or all unlocks (L2/R2 switches, just for this screen)."""

    def __init__(self, app, game_id, title=None, friend=None):
        super().__init__(app)
        self.card_focus = False
        self.card_btn = 0
        self.card_note = None
        self.gid = int(game_id)
        self.title_hint = title
        self.friend = friend if friend and friend != self.store.user else None
        self.sel = 0
        self._filter = "All" if self.friend else app.settings["ach_filter"]
        self.scroll = Scroller()
        self.count_hardcore = PREFS["hardcore_only"] if self.friend else None
        self.store.load_game(self.gid)
        if self.friend:
            self.store.load_game(self.gid, self.friend)

    def counting(self):
        return counting(self.count_hardcore)

    @property
    def ROW_H(self):
        return 104 if self.friend else 96

    @property
    def title(self):
        return (self.info() or self.their_info() or {}).get("Title") or self.title_hint or "Game"

    @property
    def subtitle(self):
        return ("vs " + self.friend) if self.friend else None

    def info(self):
        return self.store.game(self.gid)

    def their_info(self):
        return self.store.game(self.gid, self.friend) if self.friend else None

    def theirs_by_id(self):
        t = self.their_info() or {}
        return {str(k): v for k, v in (t.get("Achievements") or {}).items()}

    def filters(self):
        return COMPARE_FILTERS if self.friend else own_filters()

    @property
    def filter_name(self):
        fs = self.filters()
        if self._filter in fs:
            return self._filter
        return "Unlocked" if self._filter == "Hardcore" else "All"  # option hidden by hardcore-only

    def achievements(self):
        info = self.info() or self.their_info() or {}
        achs = list((info.get("Achievements") or {}).values())
        order_achievements(achs, self.app.settings["ach_order"], info)
        f = self.filter_name
        if not self.friend:
            return filter_achievements(achs, f)
        theirs = self.theirs_by_id()
        mine_ok = lambda a: self.info() is not None and ach_unlocked(a)
        their_ok = lambda a: str(a.get("ID")) in theirs and ach_unlocked(theirs[str(a.get("ID"))])
        keep = {
            "They have, you don't": lambda a: their_ok(a) and not mine_ok(a),
            "You have, they don't": lambda a: mine_ok(a) and not their_ok(a),
            "Both have": lambda a: mine_ok(a) and their_ok(a),
            "Neither has": lambda a: not mine_ok(a) and not their_ok(a),
        }.get(f)
        return [a for a in achs if keep(a)] if keep else achs

    def hints(self):
        if self.card_focus and not self.friend:
            if self.card_btn == 1:
                state = self.store.wtp_state(self.gid)
                a = None if state == "ra" else ("A", "Remove" if state == "local" else "Add to Want to Play")
                return [a, ("X", "Add on RA (phone)"), ("RIGHT", "Achievements"), ("B", "Back")]
            return [("A", "Leaderboards"), ("RIGHT", "Achievements"), ("B", "Back")]
        with self.counting():
            h = [("A", "Details"), ("X", "Show: " + self.filter_name)]
        if not self.friend:
            h.append(("LEFT", "Leaderboards"))
        if self.friend:
            h.append(("L2", "Count: " + ("Hardcore" if self.count_hardcore else "All")))
        return h + [("Y", "Other friend" if self.friend else "Compare"), ("B", "Back")]

    def handle(self, btn):
        with self.counting():
            return self._handle(btn)

    def _handle(self, btn):
        achs = self.achievements()
        if not self.friend:
            if btn == "left":
                self.card_focus = True
                return True
            if btn == "right":
                self.card_focus = False
                return True
            if self.card_focus and btn in ("up", "down"):
                self.card_btn = 0 if btn == "up" else 1
                return True
            if self.card_focus and btn == "a" and self.card_btn == 0:
                from .extras import GameLeaderboardsScreen
                info = self.info() or {}
                self.app.push(GameLeaderboardsScreen(self.app, self.gid, info.get("Title") or self.title))
                return True
            if self.card_focus and btn == "a" and self.card_btn == 1:
                from .extras import toggle_wtp
                info = self.info()
                if info:
                    self.card_note = toggle_wtp(self.app, info, self.gid)
                return True
            if self.card_focus and btn == "x" and self.card_btn == 1:
                from .extras import GAME_URL, LinkQR
                self.app.overlay = LinkQR(self.app, GAME_URL % self.gid, "Want to Play on RetroAchievements",
                                          "Scan to open this game on your phone, sign in, and use the Want to Play "
                                          "button there. That puts it on your RA list everywhere.")
                return True
        if btn in ("l2", "r2") and self.friend:
            self.count_hardcore = not self.count_hardcore
            PREFS["hardcore_only"] = self.count_hardcore  # for the rest of this call
            self.sel = 0
        elif btn == "x":
            fs = self.filters()
            self._filter = fs[(fs.index(self.filter_name) + 1) % len(fs)]
            self.sel = 0
        elif btn == "y":
            self.app.overlay = FriendPicker(self.app, self.gid, self.title, replace=bool(self.friend))
        elif btn == "down" and achs:
            self.sel = min(len(achs) - 1, self.sel + 1)
        elif btn == "up":
            self.sel = max(0, self.sel - 1)
        elif btn == "r1" and achs:
            self.sel = min(len(achs) - 1, self.sel + 5)
        elif btn == "l1":
            self.sel = max(0, self.sel - 5)
        elif btn == "a" and achs:
            a = achs[self.sel]
            other = None
            if self.friend:
                other = (self.friend, self.theirs_by_id().get(str(a.get("ID"))))
            self.app.overlay = AchievementPopup(self.app, a, self.info() or self.their_info(), other=other,
                                                mine_known=self.info() is not None, hardcore=self.count_hardcore)
        elif btn == "b":
            self.app.pop()
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw_card(self, g, lx, ly, lw, lh):
        c = self.c
        info = self.info() or self.their_info()
        panel(g, c, lx, ly, lw, lh)
        if info is None:
            return empty_note(g, c, "Loading…", lx, ly, lw, lh)
        art_h = 130 if self.friend else 150
        g.image(info.get("ImageBoxArt") or info.get("ImageIcon"), lx + 30, ly + 24, lw - 60, art_h, "contain")
        ty = ly + 24 + art_h + 16
        tl = g.wrap(info.get("Title") or "", 24, "bold", lw - 48, 2)
        g.text_lines(tl, lx + 24, ty, 24, c["text"], "bold", 31)
        g.text(info.get("ConsoleName") or "", lx + 24, ty + 31 * len(tl) + 4, 18, c["dim"], "medium")
        achs = (info.get("Achievements") or {}).values()
        miss = [a for a in achs if is_missable(a)]
        if miss and not self.friend:
            left = sum(1 for a in miss if not ach_unlocked(a))
            got_m = len(miss) - left
            txt = ("Missables: %d of %d unlocked" % (got_m, len(miss))) if left else \
                ("Missables: all %d unlocked" % len(miss))
            g.circle(lx + 30, ty + 31 * len(tl) + 45, 6, MISSABLE_RED if left else c["good"])
            g.text(txt, lx + 44, ty + 31 * len(tl) + 34, 16, MISSABLE_RED if left else c["good"], "bold",
                   max_w=lw - 68)
        possible = sum(int(a.get("Points") or 0) for a in achs)
        if not self.friend:
            got, total = progress_numbers(info)
            earned = sum(int(a.get("Points") or 0) for a in achs if ach_unlocked(a))
            py = ly + lh - 120
            g.text("%d of %d unlocked" % (got, total), lx + 24, py, 19, c["text"], "medium")
            g.progress(lx + 24, py + 34, lw - 48, 14, pct(got, total), c["track"],
                       c["mastered"] if total and got == total else c["accent2"])
            g.text("%d / %d points" % (earned, possible), lx + 24, py + 60, 17, c["dim"], "medium")
            award_chip(g, c, info.get("HighestAwardKind"), lx + lw - 24, py + 58, right=True)
            state = self.store.wtp_state(self.gid)
            wtp_label = {"ra": "On your Want to Play", "local": "On Want to Play (RA Hub)"}.get(state, "+ Want to Play")
            for k, label in enumerate(("Leaderboards", wtp_label)):
                bx, by, bw, bh = lx + 24, py - 122 + k * 56, lw - 48, 46
                on = self.card_focus and self.card_btn == k
                g.rrect(bx, by, bw, bh, 12, c["panel_hi"] if on else c["panel_lo"])
                if on:
                    focus_ring(g, c, bx, by, bw, bh, 12)
                col = c["accent"] if k == 1 and state else (c["text"] if on else c["dim"])
                g.text(label, bx + bw // 2, by + bh // 2, 18, col, "bold", "center", valign="middle")
            if self.card_note:
                g.text(self.card_note, lx + lw // 2, py - 146, 14, c["good"], "bold", "center", max_w=lw - 40)
            return
        # comparison: one block per player
        people = [(self.store.user, "You", self.info()), (self.friend, self.friend, self.their_info())]
        scores = []
        py = ly + lh - 236
        label = "COUNTING HARDCORE" if self.count_hardcore else "COUNTING ALL UNLOCKS"
        g.text(label, lx + 24, py - 40, 14, c["good"] if self.count_hardcore else c["accent2"], "bold")
        g.text("L2 to switch", lx + lw - 24, py - 40, 14, c["faint"], "medium", "right")
        for i, (name, label, gi) in enumerate(people):
            by = py + i * 84
            avatar(g, c, name, lx + 24, by, 44)
            tx = lx + 24 + 44 + 14
            g.text(label, tx, by - 2, 19, c["text"], "bold", max_w=lw - 200)
            if gi is None:
                g.text("Loading…", tx, by + 26, 16, c["dim"], "medium")
                scores.append(None)
                continue
            got, total = progress_numbers(gi)
            pts = sum(int(a.get("Points") or 0) for a in (gi.get("Achievements") or {}).values() if ach_unlocked(a))
            scores.append(got)
            g.text("%d/%d · %d pts" % (got, total, pts), lx + lw - 24, by - 1, 16, c["dim"], "medium", "right")
            g.progress(tx, by + 30, lw - 24 - (tx - lx), 10, pct(got, total), c["track"],
                       c["accent"] if i == 0 else c["accent2"])
        if None not in scores:
            mine, theirs = scores
            if mine == theirs:
                verdict = "Neck and neck"
            elif mine > theirs:
                verdict = "You're ahead by %d" % (mine - theirs)
            else:
                verdict = "%s is ahead by %d" % (self.friend, theirs - mine)
            g.text(verdict, lx + lw // 2, ly + lh - 52, 18, c["accent"], "bold", "center", max_w=lw - 40)

    def draw(self, g, x, y, w, h):
        with self.counting():
            self._draw(g, x, y, w, h)

    def _draw(self, g, x, y, w, h):
        c = self.c
        lw = 380
        lx, ly = x + PAD, y + 16
        self.draw_card(g, lx, ly, lw, h - 32)
        rx = lx + lw + 28
        rw = x + w - PAD - rx
        achs = self.achievements()
        if (self.info() or self.their_info()) is not None and not achs:
            empty_note(g, c, "Nothing to show here", rx, y, rw, h)
            return
        rh = self.ROW_H
        self.sel = min(self.sel, max(0, len(achs) - 1))
        self.scroll.follow(self.sel * (rh + 12), rh, h - 32, len(achs) * (rh + 12))
        theirs = self.theirs_by_id() if self.friend else None
        g.push_clip(rx - 8, y, rw + 16, h)
        top = y + 16 - int(self.scroll.offset)
        for i, a in enumerate(achs):
            ry = top + i * (rh + 12)
            if ry > y + h or ry + rh < y:
                continue
            if self.friend:
                draw_compare_row(g, self.app, a, theirs.get(str(a.get("ID"))), self.friend, rx, ry, rw, rh,
                                 i == self.sel, self.info() is not None, self.their_info() is not None)
            else:
                draw_achievement_row(g, c, a, rx, ry, rw, rh, i == self.sel)
        g.pop_clip()


def draw_achievement_row(g, c, a, x, y, w, h, focused, show_game=False):
    unlocked = ach_unlocked(a)
    panel(g, c, x, y, w, h, focused, r=14)
    size = h - 24
    achievement_badge(g, c, a, x + 12, y + 12, size, unlocked)
    tx = x + 12 + size + 18
    pts = "%s pts" % a.get("Points", 0)
    pw = g.text_size(pts, 16, "bold")[0] + 20
    g.text(a.get("Title") or "", tx, y + 12, 20, c["text"] if unlocked else c["dim"], "bold", max_w=w - (tx - x) - pw - 30)
    sub = a.get("GameTitle") if show_game else a.get("Description")
    g.text(sub or "", tx, y + 40, 16, c["dim"] if unlocked else c["faint"], "regular", max_w=w - (tx - x) - 24)
    when, hard = unlock_info(a)
    if unlocked and when:
        pw2 = mode_pill(g, c, "HC" if hard else "SC", tx, y + 63)
        g.text(ago(when), tx + pw2 + 8, y + 64, 14, c["good"] if hard else c["dim"], "medium")
    elif not unlocked:
        g.text("Locked", tx, y + 64, 14, c["faint"], "medium")
    type_tag(g, c, a, x + w - 14, y + h - 38, right=True)
    g.rrect(x + w - pw - 14, y + 14, pw, 26, 13, c["accent"] if unlocked else c["panel_lo"])
    g.text(pts, x + w - pw - 4, y + 17, 16, c["accent_text"] if unlocked else c["faint"], "bold")


def status_pill(g, c, name, label, a, x, y, w, known=True):
    """Small 'avatar + unlocked date / locked' marker used in comparison rows."""
    ok = known and a is not None and ach_unlocked(a)
    size = 24
    avatar(g, c, name, x, y, size)
    if ok:
        g.ring(x - 2, y - 2, size + 4, size + 4, (size + 4) // 2, 2, c["good"])
        when, hard = unlock_info(a)
        pw = mode_pill(g, c, "HC" if hard else "SC", x + size + 10, y + 2)
        txt = "%s · %s" % (label, nice_date(when))
        g.text(txt, x + size + 18 + pw, y + 2, 15, c["good"] if hard else c["dim"], "medium", max_w=w - size - 22 - pw)
    else:
        txt = "%s · %s" % (label, "locked" if known else "…")
        g.text(txt, x + size + 10, y + 2, 15, c["faint"], "medium", max_w=w - size - 14)
    return ok


def draw_compare_row(g, app, a, theirs, friend, x, y, w, h, focused, mine_known=True, their_known=True):
    c = app.colors
    mine_ok = mine_known and ach_unlocked(a)
    their_ok = theirs is not None and ach_unlocked(theirs)
    panel(g, c, x, y, w, h, focused, r=14)
    if their_ok and not mine_ok:  # something you could chase: mark it
        g.rrect(x + 3, y + 14, 4, h - 28, 2, c["accent2"])
    size = h - 28
    achievement_badge(g, c, a, x + 14, y + 14, size, mine_ok or their_ok)
    tx = x + 14 + size + 18
    pts = "%s pts" % a.get("Points", 0)
    pw = g.text_size(pts, 16, "bold")[0] + 20
    g.text(a.get("Title") or "", tx, y + 10, 20, c["text"] if (mine_ok or their_ok) else c["dim"], "bold",
           max_w=w - (tx - x) - pw - 30)
    tag_w = type_tag(g, c, a, x + w - 14, y + 40, right=True)
    g.text(a.get("Description") or "", tx, y + 37, 16, c["dim"], "regular", max_w=w - (tx - x) - 34 - tag_w)
    half = (w - (tx - x) - 20) // 2
    status_pill(g, c, app.store.user, "You", a, tx, y + 68, half - 10, mine_known)
    status_pill(g, c, friend, friend, theirs, tx + half, y + 68, half, their_known)
    g.rrect(x + w - pw - 14, y + 12, pw, 26, 13, c["accent"] if mine_ok else c["panel_lo"])
    g.text(pts, x + w - pw - 4, y + 15, 16, c["accent_text"] if mine_ok else c["faint"], "bold")


class FriendPicker(Screen):
    """Pick a friend to compare a game with."""

    def __init__(self, app, gid, title, replace=False):
        super().__init__(app)
        self.gid, self.game_title, self.replace = gid, title, replace
        self.sel = 0

    def items(self):
        st = self.store
        return sorted(st.friends, key=lambda f: (not st.friend_online(f["User"]), (f["User"] or "").lower()))

    def hints(self):
        return [("A", "Compare"), ("B", "Cancel")]

    def handle(self, btn):
        items = self.items()
        if btn == "b":
            self.app.overlay = None
        elif btn == "down" and items:
            self.sel = min(len(items) - 1, self.sel + 1)
        elif btn == "up":
            self.sel = max(0, self.sel - 1)
        elif btn == "a" and items:
            self.app.overlay = None
            if self.replace:
                self.app.stack.pop()
            self.app.push(GameScreen(self.app, self.gid, self.game_title, friend=items[self.sel]["User"]))
        return True

    def draw(self, g, x, y, w, h):
        c = self.c
        g.rect(0, 0, g.w, g.h, (0, 0, 0, 170))
        items = self.items()
        pw = 560
        rows = min(6, max(1, len(items)))
        ph = 110 + rows * 72
        px, py = (g.w - pw) // 2, (g.h - ph) // 2
        g.rrect(px, py, pw, ph, 22, c["panel"])
        g.text("Compare with…", px + 32, py + 28, 26, c["text"], "bold")
        if not items:
            return empty_note(g, c, "You don't follow anyone yet", px, py + 60, pw, ph - 60)
        first = max(0, min(self.sel - rows + 1, len(items) - rows))
        for i, f in enumerate(items[first:first + rows]):
            idx = first + i
            ry = py + 84 + i * 72
            focused = idx == self.sel
            if focused:
                g.rrect(px + 16, ry, pw - 32, 64, 14, c["panel_hi"])
            on = self.store.friend_online(f["User"])
            avatar(g, c, f["User"], px + 28, ry + 8, 48, on)
            g.text(f["User"], px + 92, ry + 18, 21, c["text"] if focused else c["dim"], "bold")


class AchievementPopup(Screen):
    def __init__(self, app, ach, game=None, other=None, mine_known=True, hardcore=None):
        super().__init__(app)
        self.hardcore = hardcore  # comparison screens can count hardcore-only on their own
        self.a = ach
        self.game = game or {}
        self.other = other  # (friend name, their copy of this achievement or None)
        self.mine_known = mine_known

    def hints(self):
        return [("B", "Close")]

    def handle(self, btn):
        if btn in ("b", "a"):
            self.app.overlay = None
        return True

    def draw(self, g, x, y, w, h):
        with counting(self.hardcore):
            self._draw(g, x, y, w, h)

    def _draw(self, g, x, y, w, h):
        c = self.c
        g.rect(0, 0, g.w, g.h, (0, 0, 0, 170))
        a = self.a
        pw, ph = 760, 400 + (70 if self.other else 0)
        px, py = (g.w - pw) // 2, (g.h - ph) // 2
        g.rrect(px, py, pw, ph, 22, c["panel"])
        unlocked = self.mine_known and ach_unlocked(a)
        achievement_badge(g, c, a, px + 36, py + 40, 160, unlocked)
        tx = px + 36 + 160 + 32
        tw = pw - (tx - px) - 36
        lines = g.wrap(a.get("Title") or "", 28, "bold", tw, 2)
        yy = py + 40 + g.text_lines(lines, tx, py + 40, 28, c["text"], "bold", 36)
        game_title = a.get("GameTitle") or self.game.get("Title")
        if game_title:
            g.text(game_title, tx, yy + 4, 17, c["dim"], "medium", max_w=tw)
            yy += 30
        g.rrect(tx, yy + 10, 110, 32, 16, c["accent"])
        g.text("%s pts" % a.get("Points", 0), tx + 55, yy + 26, 18, c["accent_text"], "bold", "center", valign="middle")
        type_tag(g, c, a, tx + 124, yy + 14)
        if is_missable(a) and not unlocked:
            g.text("Can be missed: check what it needs before you move on", tx, yy + 54, 15, MISSABLE_RED, "bold",
                   max_w=tw)
        dlines = g.wrap(a.get("Description") or "", 21, "regular", pw - 72, 4)
        g.text_lines(dlines, px + 36, py + 230, 21, c["text"], "regular", 30)
        when, hard = unlock_info(a)
        foot = ""
        if unlocked and when:
            foot = "Unlocked %s %s" % ("in hardcore" if hard else "in softcore", nice_date(when))
        elif self.mine_known:
            foot = "Not unlocked yet"
        r = rarity(a, self.game)
        if r is not None:
            foot += ("   ·   " if foot else "") + "%.1f%% of players have it" % (100 * r)
        if self.other:
            name, theirs = self.other
            g.rect(px + 36, py + ph - 128, pw - 72, 1, c["panel_hi"])
            status_pill(g, c, self.store.user, "You", a if self.mine_known else None, px + 36, py + ph - 108, pw // 2 - 50,
                        self.mine_known)
            status_pill(g, c, name, name, theirs, px + pw // 2, py + ph - 108, pw // 2 - 36)
        g.text(foot, px + 36, py + ph - 52, 17, c["dim"], "medium", max_w=pw - 72)
