"""Adding friends. The RA Web API is read-only, so RA Hub can't follow people for you.
Instead: look someone up, then either add them to RA Hub only (stored on the handheld),
or scan a QR code to open their RA page on your phone and tap Follow there."""
from ..data import nice_date
from ..ui import PAD, Screen, Scroller, avatar, empty_note, focus_ring, panel, section_title
from .login import Keyboard

PROFILE_URL = "https://retroachievements.org/user/%s"


def qr_texture(g, url, size):
    try:
        import qrcode
        from PIL import Image
        q = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
        q.add_data(url)
        q.make(fit=True)
        m = q.get_matrix()
        n = len(m)
        im = Image.new("L", (n, n), 255)
        im.putdata([0 if v else 255 for row in m for v in row])
        return g.pil_texture(im.resize((size, size), Image.NEAREST))
    except Exception as e:
        print("qr failed:", e, flush=True)
        return None


class FollowQR(Screen):
    """Overlay: QR code to someone's RA profile, to follow them from your phone."""

    def __init__(self, app, name):
        super().__init__(app)
        self.name = name
        self.tex = None

    def hints(self):
        return [("A", "I followed them"), ("B", "Close")]

    def close(self):
        self.app.overlay = None
        self.app.g.free(self.tex)
        self.tex = None

    def handle(self, btn):
        if btn == "a":
            self.close()
            self.store.refresh()  # picks up the new follow
        elif btn == "b":
            self.close()
        return True

    def draw(self, g, x, y, w, h):
        c = self.c
        g.rect(0, 0, g.w, g.h, (0, 0, 0, 215))
        pw, ph = 760, 470
        px, py = (g.w - pw) // 2, 110
        panel(g, c, px, py, pw, ph, False, r=22)
        size = 300
        qx, qy = px + 40, py + (ph - size) // 2
        if self.tex is None:
            self.tex = qr_texture(g, PROFILE_URL % self.name, size) or False
        g.rrect(qx - 12, qy - 12, size + 24, size + 24, 16, (255, 255, 255))
        if self.tex:
            g.blit(self.tex, qx, qy, size, size)
        tx, tw = qx + size + 44, px + pw - (qx + size + 44) - 36
        g.text("Follow %s" % self.name, tx, py + 70, 28, c["text"], "bold", max_w=tw)
        lines = g.wrap("RA Hub can't follow people for you (RetroAchievements doesn't allow apps to). "
                       "Scan this to open their page on your phone, sign in, and tap Follow.", 18, "medium", tw, 6)
        yy = py + 120 + g.text_lines(lines, tx, py + 120, 18, c["dim"], "medium", 26)
        lines = g.wrap("Then press A here and they show up in Friends.", 17, "bold", tw, 2)
        g.text_lines(lines, tx, yy + 18, 17, c["accent"], "bold", 24)
        g.text("retroachievements.org/user/%s" % self.name, px + pw // 2, py + ph - 34, 14, c["faint"], "medium",
               "center", max_w=pw - 40)


class AddFriendScreen(Screen):
    title = "Add a friend"
    subtitle = "Search by username"
    ROW_H = 84

    def __init__(self, app):
        super().__init__(app)
        self.query = ""
        self.result = None      # profile dict
        self.error = None
        self.searching = False
        self.col = 0            # 0 = search side, 1 = followers list
        self.focus = 0          # left side: 0 search, 1 add, 2 follow
        self.sel = 0
        self.scroll = Scroller()
        self.note = None
        self.store.load_followers()

    # ----- data -----
    def suggestions(self):
        out = []
        for f in self.store.followers or []:
            if not self.store.is_friend(f["User"]) and f["User"].lower() != self.store.user.lower():
                out.append(f)
        return out

    def actions(self):
        if not self.result:
            return []
        name = self.result["User"]
        if self.store.follows_on_ra(name):
            return []
        if self.store.is_friend(name):
            return [("follow", "Follow on RetroAchievements"), ("remove", "Remove from RA Hub")]
        return [("add", "Add to RA Hub"), ("follow", "Follow on RetroAchievements")]

    def search(self, name):
        name = name.strip()
        if not name:
            return
        self.query, self.result, self.error, self.note = name, None, None, None
        if name.lower() == self.store.user.lower():
            self.error = "That's you!"
            return
        if self.store.offline:
            self.error = "Can't search while offline"
            return
        self.searching = True

        def done(profile, err):
            self.searching = False
            self.result, self.error = profile, err
            self.focus = 1 if profile and self.actions() else 0
        self.store.lookup_user(name, done)

    def do(self, action):
        name = self.result["User"]
        if action == "add":
            self.store.add_local(name)
            self.app.settings["local_friends"] = list(self.store.local_friends)
            self.note = "%s is now in your friends list" % name
            self.app.sound.play("chime")
        elif action == "remove":
            self.store.remove_local(name)
            self.app.settings["local_friends"] = list(self.store.local_friends)
            self.note = "Removed %s" % name
        elif action == "follow":
            self.app.overlay = FollowQR(self.app, name)
        self.focus = min(self.focus, len(self.actions()))

    # ----- input -----
    def hints(self):
        if self.col == 1:
            return [("A", "Look up"), ("B", "Back")]
        return [("A", "Type a name" if self.focus == 0 else "Select"), ("B", "Back")]

    def handle(self, btn):
        sugg = self.suggestions()
        acts = self.actions()
        if btn == "b":
            self.app.pop()
        elif btn == "right" and sugg:
            self.col = 1
        elif btn == "left":
            self.col = 0
        elif btn == "down":
            if self.col == 0:
                self.focus = min(len(acts), self.focus + 1)
            elif sugg:
                self.sel = min(len(sugg) - 1, self.sel + 1)
        elif btn == "up":
            if self.col == 0:
                self.focus = max(0, self.focus - 1)
            else:
                self.sel = max(0, self.sel - 1)
        elif btn == "a":
            if self.col == 1 and sugg:
                self.col = 0
                self.search(sugg[min(self.sel, len(sugg) - 1)]["User"])
            elif self.focus == 0:
                self.app.overlay = Keyboard(self.app, "RetroAchievements username", self.query, self.search)
            elif acts:
                self.do(acts[min(self.focus, len(acts)) - 1][0])
        else:
            return False
        return True

    def update(self, dt):
        self.scroll.update(dt)

    # ----- drawing -----
    def draw(self, g, x, y, w, h):
        c = self.c
        lw = int((w - 2 * PAD - 24) * 0.6)
        lx, ly, lh = x + PAD, y + 16, h - 32
        panel(g, c, lx, ly, lw, lh)
        # search field
        fx, fy, fw, fh = lx + 28, ly + 28, lw - 56, 64
        g.rrect(fx, fy, fw, fh, 14, c["panel_lo"])
        if self.col == 0 and self.focus == 0:
            focus_ring(g, c, fx, fy, fw, fh, 14)
        g.text(self.query or "Search a username…", fx + 22, fy + fh // 2, 22,
               c["text"] if self.query else c["faint"], "medium", valign="middle", max_w=fw - 44)
        cy = fy + fh + 28
        if self.searching:
            empty_note(g, c, "Looking up %s…" % self.query, lx, cy, lw, lh - (cy - ly))
        elif self.error:
            empty_note(g, c, self.error, lx, cy, lw, lh - (cy - ly))
        elif self.result:
            self.draw_result(g, c, lx + 28, cy, lw - 56, ly + lh - cy - 24)
        else:
            lines = g.wrap("Press A to type a username. You can add people to RA Hub only, or follow them on "
                           "RetroAchievements from your phone.", 18, "medium", lw - 56, 4)
            g.text_lines(lines, lx + 28, cy + 8, 18, c["dim"], "medium", 26)
        # followers suggestions
        rx = lx + lw + 24
        rw = x + w - PAD - rx
        panel(g, c, rx, ly, rw, lh)
        section_title(g, c, "Follows you", rx + 22, ly + 22)
        sugg = self.suggestions()
        if not sugg:
            msg = "Loading…" if self.store.followers is None else "No new followers"
            return empty_note(g, c, msg, rx, ly + 50, rw, lh - 50)
        self.sel = min(self.sel, len(sugg) - 1)
        top, avail = ly + 60, lh - 76
        self.scroll.follow(self.sel * (self.ROW_H + 10), self.ROW_H, avail, len(sugg) * (self.ROW_H + 10))
        g.push_clip(rx, top, rw, avail)
        for i, f in enumerate(sugg):
            ry = top + i * (self.ROW_H + 10) - int(self.scroll.offset)
            focused = self.col == 1 and i == self.sel
            panel(g, c, rx + 14, ry, rw - 28, self.ROW_H, focused, r=14)
            avatar(g, c, f["User"], rx + 26, ry + 12, self.ROW_H - 24, False)
            tx = rx + 26 + self.ROW_H - 24 + 16
            g.text(f["User"], tx, ry + 14, 20, c["text"], "bold", max_w=rw - (tx - rx) - 30)
            g.text("{:,} pts".format(int(f.get("Points") or 0)), tx, ry + 44, 16, c["accent"], "bold")
        g.pop_clip()

    def draw_result(self, g, c, x, y, w, h):
        p = self.result
        name = p["User"]
        size = 96
        avatar(g, c, name, x, y, size, False)
        tx = x + size + 22
        g.text(name, tx, y + 6, 28, c["text"], "bold", max_w=w - size - 22)
        g.text("{:,} points · {:,} softcore".format(int(p.get("TotalPoints") or 0),
                                                    int(p.get("TotalSoftcorePoints") or 0)),
               tx, y + 46, 18, c["accent"], "bold", max_w=w - size - 22)
        g.text("Member since " + nice_date(p.get("MemberSince")), tx, y + 74, 15, c["dim"], "medium")
        yy = y + size + 18
        motto = (p.get("Motto") or "").strip()
        if motto:
            g.text("“%s”" % motto, x, yy, 17, c["dim"], "regular", max_w=w)
            yy += 34
        acts = self.actions()
        if not acts:
            g.text("You already follow %s on RetroAchievements" % name, x, yy + 10, 18, c["good"], "bold", max_w=w)
            return
        for i, (key, label) in enumerate(acts):
            by = yy + 8 + i * 66
            focused = self.col == 0 and self.focus == i + 1
            primary = i == 0 and key == "add"
            g.rrect(x, by, w, 54, 14, c["accent"] if primary else c["panel_hi"])
            if focused:
                focus_ring(g, c, x, by, w, 54, 14)
            g.text(label, x + w // 2, by + 27, 19, c["accent_text"] if primary else c["text"], "bold", "center",
                   valign="middle")
        if self.note:
            g.text(self.note, x, yy + 8 + len(acts) * 66 + 6, 16, c["good"], "bold", max_w=w)
