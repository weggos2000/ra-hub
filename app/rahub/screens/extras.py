"""The More section: Achievement of the Week, stats, trophy case, Want to Play, head-to-head,
plus per-game leaderboards."""
from datetime import datetime, timedelta, timezone

from ..data import ach_unlocked, ago, nice_date, parse_time, progress_numbers
from ..ui import (PAD, Screen, Scroller, achievement_badge, avatar, empty_note, focus_ring, panel, pct,
                  section_title)
from .games import AchievementPopup, GameScreen


def local_day(s):
    t = parse_time(s)
    return t.astimezone().date() if t else None


def friend_names(store):
    return [f["User"] for f in store.friends]


class PickFriend(Screen):
    """Overlay: choose one of your friends."""

    def __init__(self, app, title, on_pick):
        super().__init__(app)
        self.heading, self.on_pick = title, on_pick
        self.sel = 0

    def items(self):
        st = self.store
        return sorted(friend_names(st), key=lambda n: (not st.friend_online(n), n.lower()))

    def hints(self):
        return [("A", "Choose"), ("B", "Cancel")]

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
            self.on_pick(items[self.sel])
        return True

    def draw(self, g, x, y, w, h):
        c = self.c
        g.rect(0, 0, g.w, g.h, (0, 0, 0, 190))
        items = self.items()
        pw, row = 520, 64
        ph = min(480, 90 + max(1, len(items)) * row)
        px, py = (g.w - pw) // 2, (g.h - ph) // 2 - 20
        panel(g, c, px, py, pw, ph, False, r=20)
        g.text(self.heading, px + 28, py + 22, 22, c["text"], "bold")
        if not items:
            return empty_note(g, c, "No friends yet: add some in the Friends tab", px, py + 50, pw, ph - 50)
        visible = (ph - 80) // row
        first = max(0, min(self.sel - visible + 1, len(items) - visible)) if self.sel >= visible else 0
        for i, name in enumerate(items[first:first + visible]):
            k = first + i
            ry = py + 66 + i * row
            if k == self.sel:
                g.rrect(px + 14, ry, pw - 28, row - 8, 12, c["panel_hi"])
            avatar(g, c, name, px + 26, ry + 6, row - 20, self.store.friend_online(name))
            g.text(name, px + 26 + row - 20 + 16, ry + (row - 8) // 2, 20, c["text"], "bold", valign="middle")


# ---------------------------------------------------------------- stats

RANGES = ["7 days", "30 days", "90 days", "1 year", "All time"]


def _month_start(d, back=0):
    y, m = d.year, d.month - back
    while m <= 0:
        m += 12
        y -= 1
    return d.replace(year=y, month=m, day=1)


def buckets(rng, earned):
    """[(first_day, last_day, label)] covering the range, oldest first."""
    today = datetime.now().date()
    if rng in ("7 days", "30 days"):
        n = 7 if rng == "7 days" else 30
        return [(today - timedelta(days=k), today - timedelta(days=k),
                 (today - timedelta(days=k)).strftime("%a" if n == 7 else "%d %b")) for k in range(n - 1, -1, -1)]
    if rng == "90 days":
        out = []
        end = today
        for _ in range(13):
            start = end - timedelta(days=6)
            out.append((start, end, start.strftime("%d %b")))
            end = start - timedelta(days=1)
        return list(reversed(out))
    if rng == "1 year":
        months = 12
    else:
        days = [d for d in (local_day(a.get("DateAwarded")) for a in earned) if d]
        first = min(days) if days else today
        months = (today.year - first.year) * 12 + today.month - first.month + 1
        if months > 36:  # long history: one bar per year
            return [(today.replace(year=y, month=1, day=1), today.replace(year=y, month=12, day=31), str(y))
                    for y in range(first.year, today.year + 1)]
    out = []
    for k in range(months - 1, -1, -1):
        start = _month_start(today, k)
        nxt = _month_start(today, k - 1) if k else today + timedelta(days=1)
        out.append((start, nxt - timedelta(days=1), start.strftime("%b" if months <= 12 else "%b %y")))
    return out


def in_range(earned, first, last):
    out = []
    for a in earned:
        d = local_day(a.get("DateAwarded"))
        if d and first <= d <= last:
            out.append(a)
    return out


def series(earned, bks):
    vals = [0] * len(bks)
    for a in earned:
        d = local_day(a.get("DateAwarded"))
        if not d:
            continue
        for i, (s, e, _l) in enumerate(bks):
            if s <= d <= e:
                vals[i] += int(a.get("Points") or 0)
                break
    return vals


def bar_chart(g, c, values, x, y, w, h):
    top = max(values) if values and max(values) > 0 else 1
    n = len(values)
    gap = 2 if n > 40 else 3 if n > 20 else 6
    bw = max(2, (w - gap * (n - 1)) / n)
    for i, v in enumerate(values):
        bh = int((h - 4) * v / top) if v else 0
        bx = int(x + i * (bw + gap))
        g.rrect(bx, y + h - 4, int(bw), 4, 2, c["track"])
        if bh:
            g.rrect(bx, y + h - bh, int(bw), bh, min(4, int(bw) // 2), c["accent"] if i == n - 1 else c["accent2"])
    return bw, gap


def streaks(earned):
    days = sorted({d for d in (local_day(a.get("DateAwarded")) for a in earned) if d})
    longest, run, prev = 0, 0, None
    for d in days:
        run = run + 1 if prev and (d - prev).days == 1 else 1
        longest = max(longest, run)
        prev = d
    today = datetime.now().date()
    have = set(days)
    cur, d = 0, today if today in have else today - timedelta(days=1)
    while d in have:
        cur += 1
        d -= timedelta(days=1)
    return cur, longest


def range_phrase(rng):
    return "all time" if rng == "All time" else "last " + rng.replace("1 year", "year")


class StatsScreen(Screen):
    title = "Stats"

    @property
    def rng(self):
        r = self.app.settings["stats_range"]
        return r if r in RANGES else "30 days"

    @property
    def subtitle(self):
        return "%s · %s" % (range_phrase(self.rng), "hardcore" if self.app.settings["hardcore_only"] else "all unlocks")

    def hints(self):
        return [("Y", "Range: " + self.rng), ("L1 R1", "Range"), ("B", "Back")]

    def handle(self, btn):
        if btn == "b":
            self.app.pop()
        elif btn in ("y", "r1", "l1", "right", "left"):
            d = -1 if btn in ("l1", "left") else 1
            self.app.settings["stats_range"] = RANGES[(RANGES.index(self.rng) + d) % len(RANGES)]
        else:
            return False
        return True

    def draw(self, g, x, y, w, h):
        c = self.c
        earned = self.store.earned()
        if earned is None:
            return empty_note(g, c, "Loading your unlocks…", x, y, w, h)
        if not earned:
            return empty_note(g, c, "No unlocks yet", x, y, w, h)
        bks = buckets(self.rng, earned)
        vals = series(earned, bks)
        part = in_range(earned, bks[0][0], bks[-1][1])
        # range chips
        cx, cy, cw, chh = x + PAD, y + 16, w - 2 * PAD, 236
        panel(g, c, cx, cy, cw, chh, False, r=18)
        unit = {"7 days": "day", "30 days": "day", "90 days": "week"}.get(self.rng, "month")
        if bks and bks[0][2].isdigit():
            unit = "year"
        section_title(g, c, "Points per " + unit, cx + 22, cy + 18)
        chip_x = cx + cw - 22
        for r in reversed(RANGES):
            tw = g.text_size(r, 14, "bold")[0] + 20
            chip_x -= tw
            on = r == self.rng
            g.rrect(chip_x, cy + 14, tw, 26, 13, c["accent"] if on else c["panel_lo"])
            g.text(r, chip_x + tw // 2, cy + 27, 14, c["accent_text"] if on else c["dim"], "bold", "center",
                   valign="middle")
            chip_x -= 8
        bw, gap = bar_chart(g, c, vals, cx + 22, cy + 56, cw - 44, chh - 100)
        n = len(bks)
        step = max(1, round(n / 6))
        for i in range(0, n, step):
            g.text(bks[i][2], int(cx + 22 + i * (bw + gap)), cy + chh - 34, 13, c["faint"], "medium")
        if not any(vals):
            g.text("No unlocks in this range · last one %s" % ago(earned[0].get("DateAwarded")), cx + cw // 2, cy + 110,
                   18, c["dim"], "medium", "center")
        # tiles
        by = cy + chh + 18
        bh = y + h - 16 - by
        lw = int((w - 2 * PAD - 20) * 0.62)
        cur, longest = streaks(earned)
        totals = {}
        for a in part:
            d = local_day(a.get("DateAwarded"))
            totals[d] = totals.get(d, 0) + int(a.get("Points") or 0)
        best_day = max(totals, key=totals.get) if totals else None
        games = {a.get("GameID") for a in part}
        tiles = [
            ("Points", "{:,}".format(sum(vals)), c["accent"]),
            ("Unlocks", "{:,}".format(len(part)), None),
            ("Games played", str(len(games)), None),
            ("Current streak", "%d day%s" % (cur, "" if cur == 1 else "s"), c["good"] if cur else None),
            ("Longest streak", "%d day%s" % (longest, "" if longest == 1 else "s"), None),
            ("Best day" + (" · " + best_day.strftime("%d %b %Y") if best_day else ""),
             "{:,} pts".format(totals.get(best_day, 0)), None),
        ]
        gap = 14
        tw = (lw - 2 * gap) // 3
        th = (bh - gap) // 2
        for i, (label, value, col) in enumerate(tiles):
            tx = cx + (i % 3) * (tw + gap)
            ty = by + (i // 3) * (th + gap)
            g.rrect(tx, ty, tw, th, 14, c["panel"])
            g.text(value, tx + 18, ty + 16, 30, col or c["text"], "bold", max_w=tw - 30)
            g.text(label, tx + 18, ty + th - 34, 15, c["dim"], "medium", max_w=tw - 30)
        # consoles
        rx = cx + lw + 20
        rw = x + w - PAD - rx
        panel(g, c, rx, by, rw, bh, False, r=18)
        section_title(g, c, "Top consoles", rx + 22, by + 18, "by unlocks")
        counts = {}
        for a in part:
            k = a.get("ConsoleName") or "?"
            counts[k] = counts.get(k, 0) + 1
        top = sorted(counts.items(), key=lambda kv: -kv[1])[:4]
        if not top:
            empty_note(g, c, "Nothing in this range", rx, by + 40, rw, bh - 40)
        for i, (name, n) in enumerate(top):
            ry = by + 56 + i * 52
            g.text(name, rx + 22, ry, 17, c["text"], "medium", max_w=rw - 110)
            g.text(str(n), rx + rw - 22, ry, 17, c["accent"], "bold", "right")
            g.progress(rx + 22, ry + 28, rw - 44, 8, n / top[0][1], c["track"], c["accent2"])


# ---------------------------------------------------------------- trophy case

class TrophyCaseScreen(Screen):
    title = "Trophy case"
    SORTS = ["Newest", "Oldest", "Points", "Game"]
    SIZE, GAP = 92, 14

    def __init__(self, app):
        super().__init__(app)
        self.sort = "Newest"
        self.sel = 0
        self.cols = 11
        self.scroll = Scroller()

    @property
    def subtitle(self):
        e = self.items()
        return "%d badges" % len(e) if e is not None else None

    def items(self):
        e = self.store.earned()
        if e is None:
            return None
        if self.sort == "Oldest":
            return list(reversed(e))
        if self.sort == "Points":
            return sorted(e, key=lambda a: -int(a.get("Points") or 0))
        if self.sort == "Game":
            return sorted(e, key=lambda a: ((a.get("GameTitle") or "").lower(), a.get("DateAwarded") or ""))
        return e

    def hints(self):
        return [("A", "Details"), ("Y", "Sort: " + self.sort), ("B", "Back")]

    def handle(self, btn):
        items = self.items() or []
        n = len(items)
        if btn == "b":
            self.app.pop()
        elif btn == "y":
            self.sort = self.SORTS[(self.SORTS.index(self.sort) + 1) % len(self.SORTS)]
            self.sel = 0
        elif not n:
            return btn in ("a", "up", "down", "left", "right")
        elif btn == "right":
            self.sel = min(n - 1, self.sel + 1)
        elif btn == "left":
            self.sel = max(0, self.sel - 1)
        elif btn == "down":
            self.sel = min(n - 1, self.sel + self.cols)
        elif btn == "up":
            self.sel = max(0, self.sel - self.cols)
        elif btn == "a":
            self.app.overlay = AchievementPopup(self.app, items[self.sel])
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        items = self.items()
        if items is None:
            return empty_note(g, c, "Loading your badges…", x, y, w, h)
        if not items:
            return empty_note(g, c, "No badges yet. Go unlock something!", x, y, w, h)
        size, gap = self.SIZE, self.GAP
        self.cols = max(1, (w - 2 * PAD + gap) // (size + gap))
        gw = self.cols * (size + gap) - gap
        gx = x + (w - gw) // 2
        info_h = 92
        area_h = h - info_h - 24
        self.sel = min(self.sel, len(items) - 1)
        row = self.sel // self.cols
        rows = (len(items) + self.cols - 1) // self.cols
        self.scroll.follow(row * (size + gap), size, area_h - 24, rows * (size + gap))
        g.push_clip(x, y + 4, w, area_h)
        top = y + 16 - int(self.scroll.offset)
        for i, a in enumerate(items):
            bx = gx + (i % self.cols) * (size + gap)
            by = top + (i // self.cols) * (size + gap)
            if by > y + area_h or by + size < y:
                continue
            achievement_badge(g, c, a, bx, by, size, True)
            if i == self.sel:
                focus_ring(g, c, bx, by, size, size, 14)
        g.pop_clip()
        a = items[self.sel]
        iy = y + h - info_h - 12
        panel(g, c, x + PAD, iy, w - 2 * PAD, info_h, False, r=16)
        g.text(a.get("Title") or "", x + PAD + 22, iy + 14, 22, c["text"], "bold", max_w=w - 2 * PAD - 300)
        g.text("%s · %s" % (a.get("GameTitle") or "", a.get("ConsoleName") or ""), x + PAD + 22, iy + 50, 16,
               c["dim"], "medium", max_w=w - 2 * PAD - 300)
        g.text("%s pts" % a.get("Points", 0), x + w - PAD - 22, iy + 14, 22, c["accent"], "bold", "right")
        g.text(("Hardcore · " if a.get("HardcoreAchieved") else "Softcore · ") + nice_date(a.get("DateAwarded")),
               x + w - PAD - 22, iy + 50, 16, c["good"] if a.get("HardcoreAchieved") else c["dim"], "medium", "right")


# ---------------------------------------------------------------- want to play

GAME_URL = "https://retroachievements.org/game/%s"


def save_wtp(app):
    app.settings["local_wtp"] = [{k: v for k, v in e.items() if k != "Local"} for e in app.store.local_wtp]


def wtp_entry(info, gid):
    """A Want to Play entry from game info (GetGameInfoAndUserProgress or GetGameList row)."""
    achs = (info.get("Achievements") or {}).values()
    return {"ID": int(gid), "Title": info.get("Title"), "ImageIcon": info.get("ImageIcon"),
            "ConsoleName": info.get("ConsoleName"),
            "AchievementsPublished": int(info.get("NumAchievements") or len(achs) or 0),
            "PointsTotal": int(info.get("Points") or sum(int(a.get("Points") or 0) for a in achs) or 0)}


def toggle_wtp(app, info, gid):
    """Add to / remove from the RA Hub Want to Play list. Returns a message."""
    st = app.store
    state = st.wtp_state(gid)
    if state == "ra":
        return "Already on your RetroAchievements list"
    if state == "local":
        st.remove_wtp(gid)
        save_wtp(app)
        return "Removed from Want to Play"
    st.add_wtp(wtp_entry(info, gid))
    save_wtp(app)
    app.sound.play("chime")
    return "Added to Want to Play"


class LinkQR(Screen):
    """Overlay: a QR code that opens a retroachievements.org page on your phone."""

    def __init__(self, app, url, heading, text):
        super().__init__(app)
        self.url, self.heading, self.text = url, heading, text
        self.tex = None

    def hints(self):
        return [("B", "Close")]

    def handle(self, btn):
        if btn in ("b", "a"):
            self.app.overlay = None
            self.app.g.free(self.tex)
            self.tex = None
        return True

    def draw(self, g, x, y, w, h):
        from .addfriend import qr_texture
        c = self.c
        g.rect(0, 0, g.w, g.h, (0, 0, 0, 215))
        pw, ph = 760, 440
        px, py = (g.w - pw) // 2, 120
        panel(g, c, px, py, pw, ph, False, r=22)
        size = 300
        qx, qy = px + 40, py + (ph - size) // 2
        if self.tex is None:
            self.tex = qr_texture(g, self.url, size) or False
        g.rrect(qx - 12, qy - 12, size + 24, size + 24, 16, (255, 255, 255))
        if self.tex:
            g.blit(self.tex, qx, qy, size, size)
        tx = qx + size + 44
        tw = px + pw - tx - 36
        lines = g.wrap(self.heading, 26, "bold", tw, 2)
        yy = py + 60 + g.text_lines(lines, tx, py + 60, 26, c["text"], "bold", 34)
        body = g.wrap(self.text, 18, "medium", tw, 7)
        g.text_lines(body, tx, yy + 16, 18, c["dim"], "medium", 26)
        g.text(self.url.replace("https://", ""), px + pw // 2, py + ph - 34, 14, c["faint"], "medium", "center")


class WantToPlayScreen(Screen):
    title = "Want to Play"
    ROW_H = 104

    def __init__(self, app):
        super().__init__(app)
        self.sel = 0
        self.scroll = Scroller()

    @property
    def subtitle(self):
        items = self.store.want_to_play()
        return ("%d games" % len(items)) if items else None

    def current(self):
        items = self.store.want_to_play() or []
        return items[min(self.sel, len(items) - 1)] if items else None

    def hints(self):
        cur = self.current()
        return [("A", "Open") if cur else None, ("X", "Find games"),
                ("Y", "Remove") if cur and cur.get("Local") else None, ("B", "Back")]

    def handle(self, btn):
        items = self.store.want_to_play() or []
        if btn == "b":
            self.app.pop()
        elif btn == "x":
            self.app.push(FindGamesScreen(self.app))
        elif btn == "down" and items:
            self.sel = min(len(items) - 1, self.sel + 1)
        elif btn == "up":
            self.sel = max(0, self.sel - 1)
        elif btn == "a" and items:
            gm = self.current()
            self.app.push(GameScreen(self.app, gm["ID"], gm.get("Title")))
        elif btn == "y" and items and self.current().get("Local"):
            self.store.remove_wtp(self.current()["ID"])
            save_wtp(self.app)
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        items = self.store.want_to_play()
        if items is None:
            return empty_note(g, c, "Loading…", x, y, w, h)
        if not items:
            return empty_note(g, c, "Nothing here yet. Press X to find games, or press A on a game's "
                                    "'Want to Play' button.", x, y, w, h)
        mine = {int(p.get("GameID") or 0): p for p in self.store.progress}
        self.sel = min(self.sel, len(items) - 1)
        self.scroll.follow(self.sel * (self.ROW_H + 12), self.ROW_H, h - 32, len(items) * (self.ROW_H + 12))
        g.push_clip(x, y, w, h)
        top = y + 16 - int(self.scroll.offset)
        for i, gm in enumerate(items):
            ry = top + i * (self.ROW_H + 12)
            if ry > y + h or ry + self.ROW_H < y:
                continue
            rx, rw = x + PAD, w - 2 * PAD
            panel(g, c, rx, ry, rw, self.ROW_H, i == self.sel, r=16)
            isz = self.ROW_H - 24
            g.image(gm.get("ImageIcon"), rx + 12, ry + 12, isz, isz, "", c["panel_lo"], radius=12)
            tx = rx + 12 + isz + 20
            nw = g.text(gm.get("Title") or "", tx, ry + 16, 22, c["text"], "bold", max_w=rw - (tx - rx) - 330)
            if gm.get("Local"):
                lw = g.text_size("RA HUB", 12, "bold")[0] + 14
                g.rrect(tx + nw + 12, ry + 21, lw, 20, 6, c["panel_hi"] if i != self.sel else c["panel_lo"])
                g.text("RA HUB", tx + nw + 19, ry + 23, 12, c["dim"], "bold")
            g.text(gm.get("ConsoleName") or "", tx, ry + 52, 17, c["dim"], "medium")
            n = int(gm.get("AchievementsPublished") or 0)
            g.text("%d achievements" % n, rx + rw - 20, ry + 18, 18, c["text"], "medium", "right")
            g.text("{:,} points".format(int(gm.get("PointsTotal") or 0)), rx + rw - 20, ry + 48, 16, c["accent"],
                   "bold", "right")
            p = mine.get(int(gm.get("ID") or 0))
            if p:
                got, total = progress_numbers(p)
                g.text("started · %d/%d" % (got, total), rx + rw - 20, ry + 72, 14, c["good"], "bold", "right")
        g.pop_clip()


# ---------------------------------------------------------------- finding games

class FindGamesScreen(Screen):
    """Pick a console, then browse every game on it that has achievements."""
    title = "Find games"
    subtitle = "Pick a console"
    ROW_H = 64
    COLS = 3

    def __init__(self, app):
        super().__init__(app)
        self.sel = 0
        self.scroll = Scroller()

    def items(self):
        cs = self.store.consoles() or []
        mine = {}
        for p in self.store.progress:
            mine[p.get("ConsoleName")] = mine.get(p.get("ConsoleName"), 0) + 1
        # consoles you play first, then the rest A-Z
        return sorted(cs, key=lambda c: (-mine.get(c.get("Name"), 0), c.get("Name", "").lower())), mine

    def hints(self):
        return [("A", "Browse"), ("B", "Back")]

    def handle(self, btn):
        items, _ = self.items()
        n = len(items)
        if btn == "b":
            self.app.pop()
        elif not n:
            return False
        elif btn == "right":
            self.sel = min(n - 1, self.sel + 1)
        elif btn == "left":
            self.sel = max(0, self.sel - 1)
        elif btn == "down":
            self.sel = min(n - 1, self.sel + self.COLS)
        elif btn == "up":
            self.sel = max(0, self.sel - self.COLS)
        elif btn == "a":
            cs = items[self.sel]
            self.app.push(ConsoleGamesScreen(self.app, cs["ID"], cs.get("Name")))
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        items, mine = self.items()
        if not items:
            return empty_note(g, c, "Loading consoles…" if self.store.fetching("consoles") else
                              "Couldn't load the console list", x, y, w, h)
        gap = 14
        cw = (w - 2 * PAD - gap * (self.COLS - 1)) // self.COLS
        self.sel = min(self.sel, len(items) - 1)
        rows = (len(items) + self.COLS - 1) // self.COLS
        self.scroll.follow((self.sel // self.COLS) * (self.ROW_H + gap), self.ROW_H, h - 32, rows * (self.ROW_H + gap))
        g.push_clip(x, y, w, h)
        top = y + 16 - int(self.scroll.offset)
        for i, cs in enumerate(items):
            cx = x + PAD + (i % self.COLS) * (cw + gap)
            cy = top + (i // self.COLS) * (self.ROW_H + gap)
            if cy > y + h or cy + self.ROW_H < y:
                continue
            panel(g, c, cx, cy, cw, self.ROW_H, i == self.sel, r=14)
            n = mine.get(cs.get("Name"), 0)
            g.text(cs.get("Name") or "", cx + 20, cy + self.ROW_H // 2, 19, c["text"], "bold", valign="middle",
                   max_w=cw - 120)
            if n:
                g.text("%d played" % n, cx + cw - 18, cy + self.ROW_H // 2, 14, c["accent"], "bold", "right",
                       valign="middle")
        g.pop_clip()


class ConsoleGamesScreen(Screen):
    ROW_H = 84

    def __init__(self, app, console_id, name):
        super().__init__(app)
        self.cid, self.name = console_id, name or ""
        self.sel = 0
        self.query = ""
        self.note = None
        self.scroll = Scroller()

    @property
    def title(self):
        return self.name

    @property
    def subtitle(self):
        items = self.items()
        if items is None:
            return None
        return ('"%s" · %d games' % (self.query, len(items))) if self.query else "%d games" % len(items)

    def items(self):
        gl = self.store.game_list(self.cid)
        if gl is None:
            return None
        games = [x for x in gl if isinstance(x, dict)]
        if self.query:
            q = self.query.lower()
            games = [x for x in games if q in (x.get("Title") or "").lower()]
        # hacks, demos and homebrew ("~Hack~ ...") after the real games
        return sorted(games, key=lambda x: ((x.get("Title") or "").startswith("~"), (x.get("Title") or "").lower()))

    def hints(self):
        cur = self.current()
        state = self.store.wtp_state(cur["ID"]) if cur else None
        return [("A", "Open") if cur else None,
                ("X", "Remove from list" if state == "local" else "Want to Play") if cur and state != "ra" else None,
                ("Y", "Search"), ("L1 R1", "Letter"), ("B", "Back")]

    def current(self):
        items = self.items() or []
        return items[min(self.sel, len(items) - 1)] if items else None

    def set_query(self, q):
        self.query, self.sel = q.strip(), 0

    def handle(self, btn):
        items = self.items() or []
        n = len(items)
        self.note = None if btn not in ("x",) else self.note
        if btn == "b":
            if self.query:
                self.set_query("")
            else:
                self.app.pop()
        elif btn == "y":
            from .login import Keyboard
            self.app.overlay = Keyboard(self.app, "Search " + self.name, self.query, self.set_query)
        elif not n:
            return False
        elif btn == "down":
            self.sel = min(n - 1, self.sel + 1)
        elif btn == "up":
            self.sel = max(0, self.sel - 1)
        elif btn in ("r1", "l1"):
            # jump to the next / previous starting letter
            first = lambda i: ((items[i].get("Title") or " ")[0]).upper()
            cur = first(self.sel)
            rng = range(self.sel + 1, n) if btn == "r1" else range(self.sel - 1, -1, -1)
            target = None
            for i in rng:
                if first(i) != cur:
                    target = i
                    break
            if target is not None and btn == "l1":
                letter = first(target)
                while target > 0 and first(target - 1) == letter:
                    target -= 1
            self.sel = target if target is not None else (n - 1 if btn == "r1" else 0)
        elif btn == "a":
            gm = items[self.sel]
            self.app.push(GameScreen(self.app, gm["ID"], gm.get("Title")))
        elif btn == "x":
            gm = items[self.sel]
            self.note = (gm["ID"], toggle_wtp(self.app, gm, gm["ID"]))
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        items = self.items()
        if items is None:
            return empty_note(g, c, "Loading games…", x, y, w, h)
        if not items:
            return empty_note(g, c, "No games match \"%s\" (B to clear)" % self.query if self.query else "No games",
                              x, y, w, h)
        played = {int(p.get("GameID") or 0): p for p in self.store.progress}
        self.sel = min(self.sel, len(items) - 1)
        gap = 10
        self.scroll.follow(self.sel * (self.ROW_H + gap), self.ROW_H, h - 32, len(items) * (self.ROW_H + gap))
        g.push_clip(x, y, w, h)
        top = y + 16 - int(self.scroll.offset)
        first = max(0, int(self.scroll.offset) // (self.ROW_H + gap) - 1)
        last = min(len(items), first + h // (self.ROW_H + gap) + 3)
        for i in range(first, last):
            gm = items[i]
            ry = top + i * (self.ROW_H + gap)
            rx, rw = x + PAD, w - 2 * PAD
            panel(g, c, rx, ry, rw, self.ROW_H, i == self.sel, r=14)
            isz = self.ROW_H - 20
            g.image(gm.get("ImageIcon"), rx + 10, ry + 10, isz, isz, "", c["panel_lo"], radius=10)
            tx = rx + 10 + isz + 18
            g.text(gm.get("Title") or "", tx, ry + 14, 20, c["text"], "bold", max_w=rw - (tx - rx) - 260)
            g.text("%d achievements · %s points" % (int(gm.get("NumAchievements") or 0),
                                                    "{:,}".format(int(gm.get("Points") or 0))),
                   tx, ry + 46, 15, c["dim"], "medium")
            state = self.store.wtp_state(gm["ID"])
            p = played.get(int(gm["ID"]))
            tag, col = None, c["dim"]
            if p:
                got, total = progress_numbers(p)
                tag, col = "Played · %d/%d" % (got, total), c["good"]
            elif state:
                tag, col = "On Want to Play", c["accent"]
            if self.note and self.note[0] == gm["ID"] and i == self.sel:
                tag, col = self.note[1], c["accent"]
            if tag:
                g.text(tag, rx + rw - 20, ry + self.ROW_H // 2, 15, col, "bold", "right", valign="middle")
        g.pop_clip()


# ---------------------------------------------------------------- head-to-head

class HeadToHeadScreen(Screen):
    ROW_H = 92

    def __init__(self, app, friend):
        super().__init__(app)
        self.friend = friend
        self.sel = 0
        self.scroll = Scroller()

    @property
    def title(self):
        return "You vs " + self.friend

    @property
    def subtitle(self):
        return "counting hardcore" if self.app.settings["hardcore_only"] else "counting all unlocks"

    def common(self):
        theirs = self.store.friend_progress(self.friend)
        if theirs is None:
            return None
        t = {int(p["GameID"]): p for p in theirs}
        out = []
        for p in self.store.progress:
            q = t.get(int(p["GameID"]))
            if q:
                out.append((p, q))
        recent = lambda pq: max(pq[0].get("MostRecentAwardedDate") or "", pq[1].get("MostRecentAwardedDate") or "")
        out.sort(key=recent, reverse=True)
        return out

    def hints(self):
        return [("A", "Compare game"), ("B", "Back")]

    def handle(self, btn):
        items = self.common() or []
        if btn == "b":
            self.app.pop()
        elif btn == "down" and items:
            self.sel = min(len(items) - 1, self.sel + 1)
        elif btn == "up":
            self.sel = max(0, self.sel - 1)
        elif btn == "a" and items:
            p, _q = items[self.sel]
            self.app.push(GameScreen(self.app, p["GameID"], p.get("Title"), friend=self.friend))
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        items = self.common()
        # scoreboard
        bx, by, bw, bh = x + PAD, y + 16, w - 2 * PAD, 150
        panel(g, c, bx, by, bw, bh, False, r=20)
        wins = losses = ties = 0
        for p, q in items or []:
            a, b = progress_numbers(p)[0], progress_numbers(q)[0]
            wins += a > b
            losses += a < b
            ties += a == b
        av = 96
        avatar(g, c, self.store.user, bx + 28, by + (bh - av) // 2, av)
        g.text("You", bx + 28 + av + 20, by + 40, 26, c["text"], "bold")
        g.text("ahead in %d" % wins, bx + 28 + av + 20, by + 80, 18, c["accent"], "bold")
        avatar(g, c, self.friend, bx + bw - 28 - av, by + (bh - av) // 2, av, self.store.friend_online(self.friend))
        g.text(self.friend, bx + bw - 28 - av - 20, by + 40, 26, c["text"], "bold", "right", max_w=300)
        g.text("ahead in %d" % losses, bx + bw - 28 - av - 20, by + 80, 18, c["accent2"], "bold", "right")
        mid = bx + bw // 2
        g.text("%d  –  %d" % (wins, losses), mid, by + 36, 46, c["text"], "bold", "center")
        if items is not None:
            verdict = ("Tied" if wins == losses else "You lead" if wins > losses else self.friend + " leads")
            extra = (" · %d tied" % ties) if ties else ""
            g.text("%s · %d games in common%s" % (verdict, len(items), extra), mid, by + 100, 16, c["dim"], "medium",
                   "center")
        # list
        ly = by + bh + 16
        lh = y + h - ly
        if items is None:
            return empty_note(g, c, "Loading %s's games…" % self.friend, x, ly, w, lh)
        if not items:
            return empty_note(g, c, "You don't have any games in common yet", x, ly, w, lh)
        self.sel = min(self.sel, len(items) - 1)
        self.scroll.follow(self.sel * (self.ROW_H + 10), self.ROW_H, lh - 16, len(items) * (self.ROW_H + 10))
        g.push_clip(x, ly, w, lh)
        top = ly + 4 - int(self.scroll.offset)
        for i, (p, q) in enumerate(items):
            ry = top + i * (self.ROW_H + 10)
            if ry > y + h or ry + self.ROW_H < ly:
                continue
            self.row(g, c, p, q, bx, ry, bw, self.ROW_H, i == self.sel)
        g.pop_clip()

    def row(self, g, c, p, q, x, y, w, h, focused):
        panel(g, c, x, y, w, h, focused, r=16)
        isz = h - 24
        g.image(p.get("ImageIcon"), x + 12, y + 12, isz, isz, "", c["panel_lo"], radius=10)
        tx = x + 12 + isz + 18
        g.text(p.get("Title") or "", tx, y + 14, 19, c["text"], "bold", max_w=380)
        g.text(p.get("ConsoleName") or "", tx, y + 44, 15, c["dim"], "medium")
        a, total = progress_numbers(p)
        b, _ = progress_numbers(q)
        # two bars, mirrored around the middle
        cx = x + w - 360
        bw = 150
        g.text(str(a), cx - 12, y + h // 2, 20, c["accent"] if a > b else c["text"], "bold", "right", valign="middle")
        g.progress(cx, y + h // 2 - 6, bw, 12, pct(a, total), c["track"], c["accent"])
        g.progress(cx + bw + 20, y + h // 2 - 6, bw, 12, pct(b, total), c["track"], c["accent2"])
        g.text(str(b), x + w - 18, y + h // 2, 20, c["accent2"] if b > a else c["text"], "bold", "right",
               valign="middle")
        g.text("of %d" % total, cx + bw + 10, y + 14, 13, c["faint"], "medium", "center")


# ---------------------------------------------------------------- game leaderboards

class GameLeaderboardsScreen(Screen):
    ROW_H = 96

    def __init__(self, app, gid, game_title):
        super().__init__(app)
        self.gid, self.game_title = int(gid), game_title or ""
        self.sel = 0
        self.scroll = Scroller()

    title = "Leaderboards"

    @property
    def subtitle(self):
        return self.game_title

    def hints(self):
        return [("A", "Rankings"), ("B", "Back")]

    def handle(self, btn):
        lbs = self.store.game_leaderboards(self.gid) or []
        if btn == "b":
            self.app.pop()
        elif btn == "down" and lbs:
            self.sel = min(len(lbs) - 1, self.sel + 1)
        elif btn == "up":
            self.sel = max(0, self.sel - 1)
        elif btn == "a" and lbs:
            self.app.push(LeaderboardEntriesScreen(self.app, lbs[self.sel], self.gid, self.game_title))
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        lbs = self.store.game_leaderboards(self.gid)
        mine = self.store.my_game_leaderboards(self.gid) or {}
        if lbs is None:
            return empty_note(g, c, "Loading leaderboards…", x, y, w, h)
        if not lbs:
            return empty_note(g, c, "This game has no leaderboards", x, y, w, h)
        self.sel = min(self.sel, len(lbs) - 1)
        self.scroll.follow(self.sel * (self.ROW_H + 10), self.ROW_H, h - 32, len(lbs) * (self.ROW_H + 10))
        g.push_clip(x, y, w, h)
        top = y + 16 - int(self.scroll.offset)
        for i, lb in enumerate(lbs):
            ry = top + i * (self.ROW_H + 10)
            if ry > y + h or ry + self.ROW_H < y:
                continue
            rx, rw = x + PAD, w - 2 * PAD
            panel(g, c, rx, ry, rw, self.ROW_H, i == self.sel, r=16)
            g.text(lb.get("Title") or "", rx + 22, ry + 14, 21, c["text"], "bold", max_w=rw - 400)
            g.text(lb.get("Description") or "", rx + 22, ry + 50, 16, c["dim"], "medium", max_w=rw - 400)
            top_e = lb.get("TopEntry") or {}
            if top_e:
                g.text("#1 %s" % top_e.get("User", ""), rx + rw - 22, ry + 14, 16, c["dim"], "medium", "right",
                       max_w=340)
                g.text(top_e.get("FormattedScore") or "", rx + rw - 22, ry + 36, 19, c["text"], "bold", "right")
            else:
                g.text("No entries yet", rx + rw - 22, ry + 22, 16, c["faint"], "medium", "right")
            me = mine.get(lb.get("ID"))
            if me:
                g.text("You: #%s · %s" % (me.get("Rank"), me.get("FormattedScore")), rx + rw - 22, ry + 64, 15,
                       c["accent"], "bold", "right")
        g.pop_clip()


class LeaderboardEntriesScreen(Screen):
    ROW_H = 64

    def __init__(self, app, lb, gid, game_title):
        super().__init__(app)
        self.lb, self.gid, self.game_title = lb, gid, game_title
        self.sel = 0
        self.scroll = Scroller()

    @property
    def title(self):
        return self.lb.get("Title") or "Leaderboard"

    @property
    def subtitle(self):
        return self.game_title

    def entries(self):
        d = self.store.leaderboard_entries(self.lb["ID"])
        return None if d is None else d.get("Results", [])

    def hints(self):
        return [("B", "Back")]

    def handle(self, btn):
        n = len(self.entries() or [])
        if btn == "b":
            self.app.pop()
        elif btn == "down" and n:
            self.sel = min(n - 1, self.sel + 1)
        elif btn == "up":
            self.sel = max(0, self.sel - 1)
        elif btn == "r1" and n:
            self.sel = min(n - 1, self.sel + 8)
        elif btn == "l1":
            self.sel = max(0, self.sel - 8)
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    def draw(self, g, x, y, w, h):
        c = self.c
        # left: about + your entry
        lw = 380
        lx, ly, lh = x + PAD, y + 16, h - 32
        panel(g, c, lx, ly, lw, lh, False, r=18)
        lines = g.wrap(self.lb.get("Description") or "", 18, "regular", lw - 48, 6)
        yy = ly + 24 + g.text_lines(lines, lx + 24, ly + 24, 18, c["text"], "regular", 26)
        g.text(("Lower is better" if self.lb.get("RankAsc") else "Higher is better"), lx + 24, yy + 14, 15,
               c["dim"], "medium")
        me = (self.store.my_game_leaderboards(self.gid) or {}).get(self.lb.get("ID"))
        section_title(g, c, "Your best", lx + 24, ly + lh - 150)
        if me:
            g.text("#%s" % me.get("Rank"), lx + 24, ly + lh - 116, 44, c["accent"], "bold")
            g.text(me.get("FormattedScore") or "", lx + lw - 24, ly + lh - 104, 24, c["text"], "bold", "right")
            g.text(ago(me.get("DateUpdated")), lx + 24, ly + lh - 52, 15, c["dim"], "medium")
        else:
            g.text("No entry yet", lx + 24, ly + lh - 110, 20, c["dim"], "medium")
        # right: rankings
        rx = lx + lw + 24
        rw = x + w - PAD - rx
        ents = self.entries()
        if ents is None:
            return empty_note(g, c, "Loading rankings…", rx, ly, rw, lh)
        if not ents:
            return empty_note(g, c, "Nobody has a score here yet", rx, ly, rw, lh)
        friends = {n.lower() for n in friend_names(self.store)}
        me_name = self.store.user.lower()
        self.sel = min(self.sel, len(ents) - 1)
        self.scroll.follow(self.sel * (self.ROW_H + 8), self.ROW_H, lh - 8, len(ents) * (self.ROW_H + 8))
        g.push_clip(rx - 6, ly - 6, rw + 12, lh + 12)
        top = ly + 4 - int(self.scroll.offset)
        for i, e in enumerate(ents):
            ry = top + i * (self.ROW_H + 8)
            if ry > ly + lh or ry + self.ROW_H < ly:
                continue
            name = e.get("User") or ""
            is_me, is_friend = name.lower() == me_name, name.lower() in friends
            panel(g, c, rx, ry, rw, self.ROW_H, i == self.sel, r=14,
                  color=c["panel_hi"] if (is_me or is_friend) and i != self.sel else None)
            rank = int(e.get("Rank") or i + 1)
            col = {1: c["mastered"], 2: (196, 204, 220), 3: (205, 127, 60)}.get(rank, c["dim"])
            g.text(str(rank), rx + 44, ry + self.ROW_H // 2, 20, col, "bold", "center", valign="middle")
            avatar(g, c, name, rx + 80, ry + 10, self.ROW_H - 20)
            nx = rx + 80 + self.ROW_H - 20 + 14
            nw = g.text(name, nx, ry + self.ROW_H // 2, 19, c["accent"] if is_me else c["text"], "bold",
                        valign="middle", max_w=rw - 420)
            if is_me or is_friend:
                tag = "You" if is_me else "Friend"
                tw = g.text_size(tag, 13, "bold")[0] + 16
                g.rrect(nx + nw + 10, ry + self.ROW_H // 2 - 11, tw, 22, 11, c["accent"] if is_me else c["panel_lo"])
                g.text(tag, nx + nw + 10 + tw // 2, ry + self.ROW_H // 2, 13, c["accent_text"] if is_me else c["dim"],
                       "bold", "center", valign="middle")
            g.text(e.get("FormattedScore") or "", rx + rw - 20, ry + 12, 19, c["text"], "bold", "right")
            g.text(nice_date(e.get("DateSubmitted")), rx + rw - 20, ry + 38, 13, c["faint"], "medium", "right")
        g.pop_clip()
