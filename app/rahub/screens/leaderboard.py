"""Friends leaderboard: you and everyone you follow, ranked by hardcore, softcore, all or RetroPoints."""
from ..data import PREFS
from ..ui import PAD, Screen, Scroller, avatar, empty_note, panel

ALL_MODES = ["Hardcore", "Softcore", "Both", "RetroPoints"]
MODE_HELP = {
    "Hardcore": "Points from hardcore unlocks",
    "Softcore": "Points from softcore unlocks",
    "Both": "Hardcore and softcore points together",
    "RetroPoints": "Hardcore points weighted by how rare each achievement is",
}
BRONZE = (205, 127, 60)


def modes():
    """Softcore-based rankings are hidden when the app is set to hardcore only."""
    return ["Hardcore", "RetroPoints"] if PREFS["hardcore_only"] else ALL_MODES


def current_mode(app):
    m = app.settings["leaderboard_mode"]
    m = "Both" if m == "All" else m  # older settings files
    return m if m in modes() else "Hardcore"


def entries(store):
    """One entry per person: you plus everyone you follow."""
    out = []
    me = store.summary or {}
    out.append({"name": store.user, "me": True, "mutual": False,
                "hc": int(me.get("TotalPoints") or 0), "sc": int(me.get("TotalSoftcorePoints") or 0),
                "rp": me.get("TotalTruePoints"), "online": me.get("Status") == "Online"})
    for f in store.friends:
        s = store.friend_summaries.get(f["User"]) or {}
        out.append({"name": f["User"], "me": False, "mutual": bool(f.get("IsFollowingMe")),
                    "hc": int(s.get("TotalPoints", f.get("Points")) or 0),
                    "sc": int(s.get("TotalSoftcorePoints", f.get("PointsSoftcore")) or 0),
                    "rp": s.get("TotalTruePoints"), "online": store.friend_online(f["User"])})
    return out


def score(e, mode):
    if mode == "Softcore":
        return e["sc"]
    if mode == "Both":
        return e["hc"] + e["sc"]
    if mode == "RetroPoints":
        return int(e["rp"] or 0)
    return e["hc"]


def ranked(store, mode):
    """Entries sorted best first, each with a 'rank' (equal scores share a rank)."""
    es = entries(store)
    es.sort(key=lambda e: (-score(e, mode), not e["me"], e["name"].lower()))
    prev, rank = None, 0
    for i, e in enumerate(es):
        s = score(e, mode)
        if s != prev:
            rank, prev = i + 1, s
        e["rank"] = rank
        e["score"] = s
    return es


def my_standing(store, mode):
    """(my rank, number of people, my entry, list) or None when there's nobody to compare with."""
    es = ranked(store, mode)
    if len(es) < 2:
        return None
    me = next(e for e in es if e["me"])
    return me["rank"], len(es), me, es


def standing_text(store, mode):
    st = my_standing(store, mode)
    if not st:
        return None
    rank, n, me, es = st
    return "#%d of %d" % (rank, n)


def standing_message(store, mode):
    """'You're on top! 105 pts ahead of x' / '42 pts to pass y', or None."""
    st = my_standing(store, mode)
    if not st:
        return None
    rank, n, me, es = st
    idx = es.index(me)
    if rank == 1:
        nxt = next((e for e in es[idx + 1:] if e["score"] < me["score"]), None)
        if not nxt:
            return "Tied at the top"
        return "You're on top! %s ahead of %s" % ("{:,}".format(me["score"] - nxt["score"]), nxt["name"])
    above = next(e for e in reversed(es[:idx]) if e["score"] > me["score"])
    return "%s to pass %s" % ("{:,}".format(above["score"] - me["score"]), above["name"])


def hc_share(e):
    total = e["hc"] + e["sc"]
    return (e["hc"] / total) if total else None


def medal_color(c, rank):
    r, g, b = c["bg_top"][:3]
    light = (0.299 * r + 0.587 * g + 0.114 * b) > 150  # light themes need a darker silver
    return {1: c["mastered"], 2: (128, 138, 158) if light else (196, 204, 220), 3: BRONZE}.get(rank)


def draw_widget(g, app, x, y, w, h, focused, rows=3):
    """Home-screen widget: a mini ranking of you and your friends (A opens the full leaderboard)."""
    c = app.colors
    st = app.store
    mode = current_mode(app)
    panel(g, c, x, y, w, h, focused, r=18)
    g.text("LEADERBOARD", x + 22, y + 18, 17, c["dim"], "bold")
    tw = g.text_size("LEADERBOARD", 17, "bold")[0]
    g.text(mode, x + 22 + tw + 12, y + 18, 17, c["faint"], "medium")
    es = ranked(st, mode)
    if len(es) < 2:
        msg = "Loading…" if st.busy() else "Follow people to compete"
        return empty_note(g, c, msg, x, y + 30, w, h - 30)
    # always show the top rows, and make sure your own row is visible
    me_i = next(i for i, e in enumerate(es) if e["me"])
    shown = list(range(min(rows, len(es))))
    if me_i not in shown:
        shown[-1] = me_i
    top = y + 52
    rh = (y + h - 12 - top) // rows
    for slot, i in enumerate(shown):
        e = es[i]
        ry = top + slot * rh
        if e["me"]:
            g.rrect(x + 12, ry + 2, w - 24, rh - 4, 12, c["panel_lo"] if focused else c["panel_hi"])
        medal = medal_color(c, e["rank"])
        g.text(str(e["rank"]), x + 38, ry + rh // 2, 22, medal or c["dim"], "bold", "center", valign="middle")
        size = min(rh - 14, 46)
        avatar(g, c, e["name"], x + 60, ry + (rh - size) // 2, size, e["online"])
        if medal:
            g.ring(x + 57, ry + (rh - size) // 2 - 3, size + 6, size + 6, (size + 6) // 2, 2, medal)
        nx = x + 60 + size + 14
        pts = "{:,}".format(e["score"])
        pw = g.text_size(pts, 20, "bold")[0]
        g.text("You" if e["me"] else e["name"], nx, ry + rh // 2, 19, c["accent"] if e["me"] else c["text"], "bold",
               valign="middle", max_w=w - (nx - x) - pw - 40)
        g.text(pts, x + w - 24, ry + rh // 2, 20, medal or c["text"], "bold", "right", valign="middle")


class LeaderboardScreen(Screen):
    title = "Leaderboard"
    ROW_H = 84

    def __init__(self, app, select=None):
        super().__init__(app)
        self.sel = 0
        self.scroll = Scroller()
        self.follow_me = select is None  # select your own row on first draw
        self.select_name = select

    @property
    def subtitle(self):
        return "you and the people you follow"

    @property
    def mode(self):
        return current_mode(self.app)

    def set_mode(self, step):
        ms = modes()
        self.app.settings["leaderboard_mode"] = ms[(ms.index(self.mode) + step) % len(ms)]
        self.follow_me = True

    def hints(self):
        return [("A", "Open"), ("D-PAD", "Ranking"), ("B", "Back")]

    def handle(self, btn):
        es = ranked(self.store, self.mode)
        if btn in ("left", "l1", "x"):
            self.set_mode(-1 if btn != "x" else 1)
        elif btn in ("right", "r1"):
            self.set_mode(1)
        elif btn == "down":
            self.sel = min(len(es) - 1, self.sel + 1)
            self.follow_me = False
        elif btn == "up":
            self.sel = max(0, self.sel - 1)
            self.follow_me = False
        elif btn == "a" and es:
            e = es[min(self.sel, len(es) - 1)]
            if e["me"]:
                from .people import ProfileScreen
                self.app.push(ProfileScreen(self.app))
            else:
                from .people import FriendScreen
                self.app.push(FriendScreen(self.app, e["name"]))
        elif btn == "b":
            self.app.pop()
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    # ----- drawing -----
    def draw(self, g, x, y, w, h):
        c = self.c
        mode = self.mode
        es = ranked(self.store, mode)
        if self.select_name:
            self.sel = next((i for i, e in enumerate(es) if e["name"] == self.select_name), 0)
            self.select_name = None
        if self.follow_me:
            self.sel = next((i for i, e in enumerate(es) if e["me"]), 0)
        self.sel = min(self.sel, len(es) - 1)
        lx, ly, lw = x + PAD, y + 12, 470
        lh = h - 24
        self.draw_mode_bar(g, lx, ly, x + w - PAD - lx)
        top = ly + 62
        self.draw_podium(g, es, lx, top, lw, lh - 62)
        rx = lx + lw + 24
        rw = x + w - PAD - rx
        self.draw_list(g, es, rx, top, rw, y + h - 8 - top)

    def draw_mode_bar(self, g, x, y, w):
        c = self.c
        cx = x
        for m in modes():
            tw = g.text_size(m, 18, "bold")[0] + 32
            on = m == self.mode
            g.rrect(cx, y, tw, 40, 20, c["accent"] if on else c["panel"])
            g.text(m, cx + tw // 2, y + 20, 18, c["accent_text"] if on else c["dim"], "bold", "center", valign="middle")
            cx += tw + 10
        g.text(MODE_HELP[self.mode], x + w, y + 10, 16, c["faint"], "medium", "right", max_w=w - (cx - x) - 20)

    def draw_podium(self, g, es, x, y, w, h):
        c = self.c
        panel(g, c, x, y, w, h)
        if len(es) < 2:
            msg = "Loading…" if self.store.busy() else "Follow people on retroachievements.org to compete with them"
            lines = g.wrap(msg, 18, "medium", w - 60, 3)
            g.text_lines(lines, x + w // 2, y + h // 2 - 30, 18, c["faint"], "medium", 26, align="center")
            return
        # podium: 2nd left, 1st middle, 3rd right
        base = y + 300
        if len(es) == 2:  # two people: keep the pair centred
            slots = [(1, 0.7, 120, 96), (2, 0.3, 84, 76)]
        else:
            slots = [(1, 0.5, 120, 96), (2, 0.18, 84, 76), (3, 0.82, 60, 76)]
        for place, fx, block_h, size in slots:
            if place > len(es):
                continue
            e = es[place - 1]
            cx = x + int(w * fx)
            bw = 128
            col = medal_color(c, e["rank"]) or c["panel_hi"]
            g.rrect(cx - bw // 2, base - block_h, bw, block_h + 12, 12, c["panel_hi"])
            g.rrect(cx - bw // 2, base - block_h, bw, 6, 3, col)
            g.text(str(e["rank"]), cx, base - block_h + 14, 34, col, "bold", "center")
            ay = base - block_h - size - 64
            avatar(g, c, e["name"], cx - size // 2, ay, size, e["online"])
            g.ring(cx - size // 2 - 4, ay - 4, size + 8, size + 8, (size + 8) // 2, 3, col)
            g.text("You" if e["me"] else e["name"], cx, ay + size + 8, 17, c["accent"] if e["me"] else c["text"], "bold",
                   "center", max_w=bw + 20)
            g.text("{:,}".format(e["score"]), cx, ay + size + 30, 15, c["dim"], "medium", "center")
        # your standing
        rank, n, me, _ = my_standing(self.store, self.mode)
        sy = base + 30
        g.rrect(x + 20, sy, w - 40, y + h - 20 - sy, 14, c["panel_lo"])
        g.text("YOUR STANDING", x + 40, sy + 16, 14, c["faint"], "bold")
        g.text("#%d" % rank, x + 40, sy + 38, 40, medal_color(c, rank) or c["text"], "bold")
        rw = g.text_size("#%d" % rank, 40, "bold")[0]
        g.text("of %d" % n, x + 48 + rw, sy + 58, 18, c["dim"], "medium")
        msg = standing_message(self.store, self.mode)
        lines = g.wrap(msg, 17, "medium", w - 80, 2)
        g.text_lines(lines, x + 40, sy + 94, 17, c["text"], "medium", 23)

    def draw_list(self, g, es, x, y, w, h):
        c = self.c
        if not es:
            return empty_note(g, c, "Loading…", x, y, w, h)
        rh = self.ROW_H
        self.scroll.follow(self.sel * (rh + 10), rh, h, len(es) * (rh + 10), margin=8)
        g.push_clip(x - 8, y - 6, w + 16, h + 6)
        top = y - int(self.scroll.offset)
        best = max(1, es[0]["score"])
        for i, e in enumerate(es):
            ry = top + i * (rh + 10)
            if ry > y + h or ry + rh < y:
                continue
            self.draw_row(g, e, x, ry, w, rh, i == self.sel, best)
        g.pop_clip()

    def draw_row(self, g, e, x, y, w, h, focused, best):
        c = self.c
        panel(g, c, x, y, w, h, focused, r=14, color=None if not e["me"] or focused else c["panel_hi"])
        if e["me"]:
            g.rrect(x + 3, y + 14, 4, h - 28, 2, c["accent"])
        medal = medal_color(c, e["rank"])
        g.text(str(e["rank"]), x + 44, y + h // 2, 28, medal or c["dim"], "bold", "center", valign="middle")
        size = 56
        avatar(g, c, e["name"], x + 80, y + (h - size) // 2, size, e["online"])
        tx = x + 80 + size + 18
        name = e["name"]
        nw = g.text(name, tx, y + 12, 21, c["text"], "bold", max_w=w - (tx - x) - 220)
        tag = "You" if e["me"] else ("Follows you" if e["mutual"] else None)
        if tag:
            tw = g.text_size(tag, 13, "bold")[0] + 16
            g.rrect(tx + nw + 10, y + 15, tw, 22, 11, c["accent"] if e["me"] else c["panel_lo"])
            g.text(tag, tx + nw + 18, y + 17, 13, c["accent_text"] if e["me"] else c["dim"], "bold")
        # hardcore / softcore split bar
        bar_w = w - (tx - x) - 220
        share = hc_share(e)
        by = y + 50
        g.rrect(tx, by, bar_w, 10, 5, c["track"])
        if share is not None:  # the bar is this person's points: hardcore part in accent, softcore part dim
            g.rrect(tx, by, bar_w, 10, 5, c["dim"][:3] + (120,))
            hw = int(bar_w * share)
            if hw:
                g.rrect(tx, by, max(hw, 10), 10, 5, c["accent"])
            g.text("%d%% hardcore" % round(100 * share), tx + bar_w + 14, by - 5, 14, c["dim"], "medium")
        else:
            g.text("no points yet", tx + bar_w + 14, by - 5, 14, c["faint"], "medium")
        val = e["score"]
        g.text("{:,}".format(val), x + w - 20, y + 14, 26, medal or (c["accent"] if e["me"] else c["text"]), "bold", "right")
        unit = {"RetroPoints": "RetroPoints"}.get(self.mode, "pts")
        if self.mode == "RetroPoints" and e["rp"] is None:
            unit = "loading…"
        g.text(unit, x + w - 20, y + 48, 14, c["faint"], "medium", "right")
