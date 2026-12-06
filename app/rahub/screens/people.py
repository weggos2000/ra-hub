"""Friends list, a friend's page, your profile, and the recent unlocks list."""
from ..data import PREFS, ago, award_visible, nice_date, progress_numbers
from ..ui import (PAD, Screen, Scroller, avatar, award_chip, empty_note, game_progress_numbers, mode_pill, play_mode, panel, pct,
                  section_title)
from .games import AchievementPopup, GameScreen, draw_achievement_row


def sorted_friends(app, include_offline=None):
    st = app.store
    fr = list(st.friends)
    if include_offline is None:
        include_offline = app.settings["show_offline_friends"]
    if not include_offline:
        fr = [f for f in fr if st.friend_online(f["User"])]
    how = app.settings["friend_sort"]
    pts = lambda f: -int((st.friend_summaries.get(f["User"]) or {}).get("TotalPoints") or f.get("Points") or 0)
    if how == "Name":
        fr.sort(key=lambda f: (f["User"] or "").lower())
    elif how == "Points":
        fr.sort(key=pts)
    else:
        fr.sort(key=lambda f: (not st.friend_online(f["User"]), pts(f)))
    return fr


def presence(store, name):
    s = store.friend_summaries.get(name) or {}
    msg = s.get("RichPresenceMsg") or ""
    when = s.get("RichPresenceMsgDate")
    online = store.friend_online(name)
    if online:
        return True, msg or "Online"
    last = (s.get("LastGame") or {}).get("Title")
    if when:
        return False, "Last seen %s%s" % (ago(when), (" · " + last) if last else "")
    return False, last or ""


def hc_percent_text(hc, sc):
    total = (hc or 0) + (sc or 0)
    if not total:
        return ""
    if not sc:
        return "100% hardcore"
    return "%d%% hardcore" % round(100 * hc / total)


class FriendsScreen(Screen):
    title = "Friends"
    ROW_H = 112

    def __init__(self, app):
        super().__init__(app)
        self.sel = 0
        self.scroll = Scroller()

    def items(self):
        return sorted_friends(self.app)

    def hints(self):
        return [("A", "Open") if self.items() else None, ("X", "Add friend"),
                ("Y", "Leaderboard") if self.store.friends else None]

    def handle(self, btn):
        n = len(self.items())
        if btn == "x":
            from .addfriend import AddFriendScreen
            self.app.push(AddFriendScreen(self.app))
            return True
        if btn == "down" and n:
            self.sel = min(n - 1, self.sel + 1)
        elif btn == "up":
            if self.sel == 0:
                return False
            self.sel -= 1
        elif btn == "y" and self.store.friends:
            from .leaderboard import LeaderboardScreen
            self.app.push(LeaderboardScreen(self.app))
        elif btn == "a" and n:
            self.app.push(FriendScreen(self.app, self.items()[self.sel]["User"]))
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        items = self.items()
        if not items:
            if self.store.busy():
                msg = "Loading friends…"
            elif self.store.friends:
                msg = "Nobody's online right now (offline friends are hidden in Settings)"
            else:
                msg = "No friends yet. Press X to add someone."
            return empty_note(g, c, msg, x, y, w, h)
        self.sel = min(self.sel, len(items) - 1)
        self.scroll.follow(self.sel * (self.ROW_H + 14), self.ROW_H, h - 32, len(items) * (self.ROW_H + 14))
        g.push_clip(x, y, w, h)
        top = y + 16 - int(self.scroll.offset)
        for i, f in enumerate(items):
            ry = top + i * (self.ROW_H + 14)
            if ry > y + h or ry + self.ROW_H < y:
                continue
            friend_row(g, self.app, f, x + PAD, ry, w - 2 * PAD, self.ROW_H, i == self.sel)
        g.pop_clip()

def friend_row(g, app, f, x, y, w, h, focused, compact=False):
    c = app.colors
    name = f["User"]
    online, status = presence(app.store, name)
    panel(g, c, x, y, w, h, focused, r=16)
    size = h - 28
    avatar(g, c, name, x + 14, y + 14, size, online)
    tx = x + 14 + size + 20
    s = app.store.friend_summaries.get(name) or {}
    pts = s.get("TotalPoints", f.get("Points", 0))
    soft = s.get("TotalSoftcorePoints", f.get("PointsSoftcore", 0))
    nw = g.text(name, tx, y + (12 if compact else 18), 20 if compact else 24, c["text"], "bold")
    if f.get("Local") and not compact:
        lx = tx + nw + 12
        lw = g.text_size("RA HUB", 12, "bold")[0] + 14
        g.rrect(lx, y + 23, lw, 20, 6, c["panel_hi"])
        g.text("RA HUB", lx + 7, y + 25, 12, c["dim"], "bold")
    right = "%s pts" % "{:,}".format(int(pts or 0))
    g.text(right, x + w - 18, y + (12 if compact else 18), 17 if compact else 19, c["accent"], "bold", "right")
    share = hc_percent_text(int(pts or 0), int(soft or 0))
    if not compact and share:
        g.text(share, x + w - 18, y + 48, 15, c["dim"], "medium", "right")
    g.text(status, tx, y + (40 if compact else 54), 15 if compact else 18, c["good"] if online else c["dim"],
           "medium", max_w=w - (tx - x) - (20 if compact else 280))
    if not compact:
        last = s.get("LastGame") or {}
        if last.get("ImageIcon"):
            g.image(last["ImageIcon"], x + w - 18 - 150 - 56, y + (h - 56) // 2, 56, 56, "", None, radius=10)


class FriendScreen(Screen):
    def __init__(self, app, name):
        super().__init__(app)
        self.name = name
        self.title = name
        self.confirm = False
        self.col = 0
        self.sel = [0, 0]
        self.scroll = [Scroller(), Scroller()]

    def summary(self):
        return self.store.friend_summaries.get(self.name) or {}

    def lists(self):
        s = self.summary()
        return self.store.recent_games(s), self.store.recent_unlocks(s)

    def hints(self):
        local = self.is_local()
        return [("A", "Compare game"), ("X", "Details") if self.col == 1 else None,
                ("Y", "Head-to-head"),
                ("L1", "Press L1 again to remove" if self.confirm else "Remove") if local else None, ("B", "Back")]

    def is_local(self):
        return any(f["User"] == self.name and f.get("Local") for f in self.store.friends)

    def handle(self, btn):
        games, unlocks = self.lists()
        lst = (games, unlocks)[self.col]
        if btn == "y":
            from .extras import HeadToHeadScreen
            self.app.push(HeadToHeadScreen(self.app, self.name))
            return True
        if btn == "l1" and self.is_local():
            if self.confirm:
                self.store.remove_local(self.name)
                self.app.settings["local_friends"] = list(self.store.local_friends)
                self.app.pop()
            else:
                self.confirm = True
            return True
        self.confirm = False
        if btn == "b":
            self.app.pop()
        elif btn in ("left", "right"):
            self.col = 0 if btn == "left" else 1
        elif btn == "down" and lst:
            self.sel[self.col] = min(len(lst) - 1, self.sel[self.col] + 1)
        elif btn == "up":
            self.sel[self.col] = max(0, self.sel[self.col] - 1)
        elif btn == "a" and lst:
            item = lst[min(self.sel[self.col], len(lst) - 1)]
            title = item.get("Title") if self.col == 0 else item.get("GameTitle")
            self.app.push(GameScreen(self.app, item["GameID"], title, friend=self.name))
        elif btn == "x" and lst and self.col == 1:
            self.app.overlay = AchievementPopup(self.app, lst[min(self.sel[1], len(lst) - 1)])
        else:
            return False
        return True

    def update(self, dt):
        for s in self.scroll:
            s.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        s = self.summary()
        online, status = presence(self.store, self.name)
        # header strip
        hx, hy, hw = x + PAD, y + 12, w - 2 * PAD
        panel(g, c, hx, hy, hw, 132)
        avatar(g, c, self.name, hx + 20, hy + 16, 100, online)
        g.text(self.name, hx + 140, hy + 18, 30, c["text"], "bold")
        g.text(status, hx + 140, hy + 62, 19, c["good"] if online else c["dim"], "medium", max_w=hw - 520)
        if s.get("MemberSince"):
            g.text("Member since " + nice_date(s.get("MemberSince")), hx + 140, hy + 94, 16, c["faint"], "medium")
        g.text("{:,}".format(int(s.get("TotalPoints") or 0)), hx + hw - 24, hy + 22, 34, c["accent"], "bold", "right")
        g.text("hardcore points", hx + hw - 24, hy + 66, 16, c["dim"], "medium", "right")
        extra = [hc_percent_text(int(s.get("TotalPoints") or 0), int(s.get("TotalSoftcorePoints") or 0))]
        if s.get("TotalSoftcorePoints"):
            extra.append("{:,} softcore".format(int(s["TotalSoftcorePoints"])))
        if s.get("Rank"):
            extra.append("Rank #{:,}".format(int(s["Rank"])))
        g.text(" · ".join(e for e in extra if e), hx + hw - 24, hy + 92, 16, c["dim"], "medium", "right")
        # two columns
        games, unlocks = self.lists()
        cy = hy + 132 + 22
        ch = y + h - cy - 8
        cw = (hw - 24) // 2
        for col, (label, lst) in enumerate((("Recently played", games), ("Recent unlocks", unlocks))):
            cx = hx + col * (cw + 24)
            section_title(g, c, label, cx + 4, cy)
            ly, lh = cy + 34, ch - 34
            if not lst:
                empty_note(g, c, "Loading…" if self.store.busy() else "Nothing yet", cx, ly, cw, lh)
                continue
            rh = 88
            sel = min(self.sel[col], len(lst) - 1)
            sc = self.scroll[col]
            sc.follow(sel * (rh + 10), rh, lh, len(lst) * (rh + 10), margin=8)
            g.push_clip(cx - 8, ly - 6, cw + 16, lh + 6)
            top = ly - int(sc.offset)
            for i, item in enumerate(lst):
                ry = top + i * (rh + 10)
                if ry > ly + lh or ry + rh < ly:
                    continue
                focused = (col == self.col and i == sel)
                if col == 0:
                    award = (s.get("Awarded") or {}).get(str(item.get("GameID"))) or {}
                    friend_game_row(g, c, item, award, cx, ry, cw, rh, focused)
                else:
                    draw_achievement_row(g, c, item, cx, ry, cw, rh, focused, show_game=True)
            g.pop_clip()


def friend_game_row(g, c, item, award, x, y, w, h, focused):
    panel(g, c, x, y, w, h, focused, r=14)
    size = h - 20
    g.image(item.get("ImageIcon"), x + 10, y + 10, size, size, "", c["panel_lo"], radius=10)
    tx = x + 10 + size + 16
    kind = play_mode(award.get("NumAchievedHardcore"), award.get("NumAchieved"))
    pw = mode_pill(g, c, kind, x + w - 14, y + 12, right=True)
    g.text(item.get("Title") or "", tx, y + 10, 19, c["text"], "bold", max_w=w - (tx - x) - 24 - pw)
    g.text("%s · %s" % (item.get("ConsoleName") or "", ago(item.get("LastPlayed"))), tx, y + 36, 15, c["dim"],
           "medium", max_w=w - (tx - x) - 16)
    got, total = progress_numbers(award)
    total = total or int(item.get("AchievementsTotal") or 0)
    if total:
        g.progress(tx, y + 64, w - (tx - x) - 90, 8, pct(got, total), c["track"], c["accent2"])
        g.text("%d/%d" % (got, total), x + w - 14, y + 58, 15, c["dim"], "medium", "right")


class ProfileScreen(Screen):
    title = "Profile"

    def __init__(self, app):
        super().__init__(app)
        self.sel = 0
        self.scroll = Scroller()

    def awards(self):
        a = (self.store.awards or {}).get("VisibleUserAwards") or []
        a = [x for x in a if award_visible(award_kind_from_profile(x)) or not award_kind_from_profile(x)]
        return sorted(a, key=lambda x: x.get("AwardedAt") or "", reverse=True)

    def hints(self):
        return [("A", "Open game")]

    def handle(self, btn):
        aw = self.awards()
        if btn == "down" and aw:
            self.sel = min(len(aw) - 1, self.sel + 1)
        elif btn == "up":
            if self.sel == 0:
                return False
            self.sel -= 1
        elif btn == "a" and aw:
            a = aw[self.sel]
            if a.get("AwardData"):
                self.app.push(GameScreen(self.app, a["AwardData"], a.get("Title")))
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        draw_profile(g, self.app, x, y, w, h, self)


def stat_tile(g, c, label, value, x, y, w, h, color=None):
    g.rrect(x, y, w, h, 14, c["panel_lo"])
    g.text(value, x + 18, y + 12, 30, color or c["text"], "bold", max_w=w - 30)
    g.text(label, x + 18, y + h - 32, 16, c["dim"], "medium", max_w=w - 30)


def draw_profile(g, app, x, y, w, h, scr):
    c = app.colors
    st = app.store
    s = st.summary or {}
    name = st.user
    lx, ly, lw = x + PAD, y + 12, min(470, int(w * 0.38))
    lh = h - 24
    panel(g, c, lx, ly, lw, lh)
    avatar(g, c, name, lx + (lw - 150) // 2, ly + 26, 150)
    g.text(name, lx + lw // 2, ly + 192, 30, c["text"], "bold", "center")
    if s.get("Motto"):
        g.text('"%s"' % s["Motto"], lx + lw // 2, ly + 234, 17, c["dim"], "regular", "center", max_w=lw - 40)
    if s.get("MemberSince"):
        g.text("Member since " + nice_date(s["MemberSince"]), lx + lw // 2, ly + 262, 16, c["faint"], "medium", "center")
    rp = s.get("RichPresenceMsg")
    if rp:
        g.rrect(lx + 20, ly + 300, lw - 40, 84, 14, c["panel_lo"])
        g.text("LAST SEEN DOING", lx + 38, ly + 312, 13, c["faint"], "bold")
        lines = g.wrap(rp, 17, "medium", lw - 76, 2)
        g.text_lines(lines, lx + 38, ly + 334, 17, c["text"], "medium", 23)
    cnt = st.counts()
    tiles = [
        ("Hardcore points", "{:,}".format(int(s.get("TotalPoints") or 0)), c["accent"]),
        ("Softcore points", "{:,}".format(int(s.get("TotalSoftcorePoints") or 0)), None),
        ("Rank", ("#{:,}".format(int(s["Rank"])) if s.get("Rank") else "—"), None),
        ("Games played", str(cnt["games"]), None),
        ("Beaten", str(cnt["beaten"]), c["beaten"]),
        ("Mastered", str(cnt["mastered"] + cnt["completed"]), c["mastered"]),
    ]
    if not app.settings["show_softcore"] or PREFS["hardcore_only"]:
        tiles.pop(1)
    rx = lx + lw + 24
    rw = x + w - PAD - rx
    cols = 3
    tw = (rw - 16 * (cols - 1)) // cols
    for i, (label, val, col) in enumerate(tiles):
        r, k = divmod(i, cols)
        stat_tile(g, c, label, val, rx + k * (tw + 16), ly + r * 104, tw, 90, col)
    if not s.get("Rank") and s.get("TotalRanked"):
        pass
    # awards list
    ay = ly + 2 * 104 + 14
    aw = scr.awards() if scr else []
    section_title(g, c, "Awards", rx + 4, ay, "%d" % len(aw) if aw else None)
    ay += 34
    ah = ly + lh - ay
    if not aw:
        empty_note(g, c, "No awards yet — beat or master a game to earn one", rx, ay, rw, ah)
        return
    rh = 76
    scr.sel = min(scr.sel, len(aw) - 1)
    scr.scroll.follow(scr.sel * (rh + 10), rh, ah, len(aw) * (rh + 10), margin=6)
    g.push_clip(rx - 8, ay - 6, rw + 16, ah + 6)
    top = ay - int(scr.scroll.offset)
    for i, a in enumerate(aw):
        ry = top + i * (rh + 10)
        if ry > ay + ah or ry + rh < ay:
            continue
        panel(g, c, rx, ry, rw, rh, i == scr.sel and scr is app.current_screen(), r=14)
        g.image(a.get("ImageIcon"), rx + 10, ry + 10, rh - 20, rh - 20, "", c["panel_lo"], radius=8)
        tx = rx + rh + 8
        g.text(a.get("Title") or "", tx, ry + 10, 19, c["text"], "bold", max_w=rw - (tx - rx) - 180)
        g.text("%s · %s" % (a.get("ConsoleName") or "", nice_date(a.get("AwardedAt"))), tx, ry + 40, 15, c["dim"], "medium")
        award_chip(g, c, award_kind_from_profile(a), rx + rw - 16, ry + (rh - 26) // 2, right=True)
    g.pop_clip()


def award_kind_from_profile(a):
    t = (a.get("AwardType") or "").lower()
    hard = int(a.get("AwardDataExtra") or 0) == 1
    if "mastery" in t or "completion" in t:
        return "mastered" if hard else "completed"
    if "beaten" in t:
        return "beaten-hardcore" if hard else "beaten-softcore"
    return None


class RecentScreen(Screen):
    title = "Recent unlocks"
    ROW_H = 96

    def __init__(self, app):
        super().__init__(app)
        self.sel = 0
        self.scroll = Scroller()

    def hints(self):
        return [("A", "Details"), ("B", "Back")]

    def handle(self, btn):
        items = self.store.recent_unlocks()
        if btn == "b":
            self.app.pop()
        elif btn == "down" and items:
            self.sel = min(len(items) - 1, self.sel + 1)
        elif btn == "up":
            self.sel = max(0, self.sel - 1)
        elif btn == "a" and items:
            self.app.overlay = AchievementPopup(self.app, items[self.sel])
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        items = self.store.recent_unlocks()
        if not items:
            return empty_note(g, c, "No recent unlocks", x, y, w, h)
        self.sel = min(self.sel, len(items) - 1)
        self.scroll.follow(self.sel * (self.ROW_H + 12), self.ROW_H, h - 32, len(items) * (self.ROW_H + 12))
        g.push_clip(x, y, w, h)
        top = y + 16 - int(self.scroll.offset)
        for i, a in enumerate(items):
            ry = top + i * (self.ROW_H + 12)
            if ry > y + h or ry + self.ROW_H < y:
                continue
            draw_achievement_row(g, c, a, x + PAD, ry, w - 2 * PAD, self.ROW_H, i == self.sel, show_game=True)
        g.pop_clip()
