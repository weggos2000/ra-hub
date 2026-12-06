"""Signing in: on-screen keyboard, or type the details on your phone via a QR code."""
import html
import http.server
import secrets
import socket
import threading
import urllib.parse

from ..data import check_account, retroarch_username
from ..ui import PAD, Screen, empty_note, panel

KEY_ROWS = [
    list("1234567890"),
    list("qwertyuiop"),
    list("asdfghjkl-"),
    list("zxcvbnm_.@"),
    ["SHIFT", "SPACE", "DEL", "DONE"],
]
SPECIAL_SPAN = {"SHIFT": 2, "SPACE": 4, "DEL": 2, "DONE": 2}


class Keyboard(Screen):
    """Full-screen on-screen keyboard overlay. A types, X deletes, Y shift, START done, B cancel."""

    def __init__(self, app, label, value, on_done, secret=False):
        super().__init__(app)
        self.label, self.value, self.original = label, value, value
        self.on_done = on_done
        self.shift = False
        self.r, self.k = 1, 0

    def hints(self):
        return [("A", "Type"), ("X", "Delete"), ("Y", "Shift"), ("START", "Done"), ("B", "Cancel")]

    def row_cols(self, r):
        row = KEY_ROWS[r]
        if r < 4:
            return [(i, 1) for i in range(len(row))]
        out, col = [], 0
        for key in row:
            out.append((col, SPECIAL_SPAN[key]))
            col += SPECIAL_SPAN[key]
        return out

    def move_row(self, d):
        # keep roughly the same horizontal spot when moving between rows
        col = self.row_cols(self.r)[self.k][0]
        self.r = (self.r + d) % len(KEY_ROWS)
        cols = self.row_cols(self.r)
        self.k = max(i for i, (c0, span) in enumerate(cols) if c0 <= col) if self.r == 4 else min(col, len(cols) - 1)

    def finish(self, ok):
        self.app.overlay = None
        if ok:
            self.on_done(self.value.strip())

    def press_key(self):
        key = KEY_ROWS[self.r][self.k]
        if key == "SHIFT":
            self.shift = not self.shift
        elif key == "SPACE":
            self.value += " "
        elif key == "DEL":
            self.value = self.value[:-1]
        elif key == "DONE":
            self.finish(True)
        elif len(self.value) < 64:
            self.value += key.upper() if self.shift else key

    def handle(self, btn):
        if btn == "up":
            self.move_row(-1)
        elif btn == "down":
            self.move_row(1)
        elif btn in ("left", "right"):
            n = len(KEY_ROWS[self.r])
            self.k = (self.k + (1 if btn == "right" else -1)) % n
        elif btn == "a":
            self.press_key()
        elif btn in ("x", "l1"):
            self.value = self.value[:-1]
        elif btn == "r1":
            self.value += " "
        elif btn == "y":
            self.shift = not self.shift
        elif btn == "start":
            self.finish(True)
        elif btn == "b":
            self.finish(False)
        return True

    def draw(self, g, x, y, w, h):
        c = self.c
        g.rect(0, 0, g.w, g.h, (0, 0, 0, 190))
        kw, kh, gap = 92, 62, 10
        pw = 10 * kw + 9 * gap + 64
        ph = 5 * kh + 4 * gap + 160
        px, py = (g.w - pw) // 2, (g.h - 52 - ph) // 2 + 6
        g.rrect(px, py, pw, ph, 24, c["panel"])
        g.text(self.label, px + 32, py + 22, 18, c["dim"], "bold")
        g.rrect(px + 32, py + 50, pw - 64, 60, 14, c["panel_lo"])
        shown = self.value
        g.text(shown or " ", px + 52, py + 63, 26, c["text"], "medium", max_w=pw - 120)
        tw = min(g.text_size(shown, 26, "medium")[0], pw - 120) if shown else 0
        g.rect(px + 54 + tw, py + 62, 3, 36, c["accent"])
        ky = py + 134
        for r, row in enumerate(KEY_ROWS):
            for i, (col, span) in enumerate(self.row_cols(r)):
                key = row[i]
                kx = px + 32 + col * (kw + gap)
                kww = span * kw + (span - 1) * gap
                ry = ky + r * (kh + gap)
                focused = r == self.r and i == self.k
                special = r == 4
                bg = c["accent"] if focused else (c["panel_hi"] if special or (key == "SHIFT" and self.shift) else c["panel_lo"])
                if key == "SHIFT" and self.shift and not focused:
                    bg = c["accent2"]
                g.rrect(kx, ry, kww, kh, 12, bg)
                label = {"SHIFT": "Shift", "SPACE": "Space", "DEL": "Delete", "DONE": "Done"}.get(key)
                if label is None:
                    label = key.upper() if self.shift else key
                g.text(label, kx + kww // 2, ry + kh // 2, 24 if r < 4 else 20,
                       c["accent_text"] if focused else c["text"], "bold" if r == 4 else "medium", "center",
                       valign="middle")


PAGE = """<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1">
<title>RA Hub sign in</title><style>
body{{font-family:system-ui,sans-serif;background:#0d1120;color:#eef1f8;margin:0;padding:24px}}
.card{{max-width:440px;margin:auto;background:#1d243a;border-radius:18px;padding:24px}}
h1{{font-size:22px;margin:0 0 6px}} p{{color:#98a3bc;line-height:1.45}} a{{color:#f5c542}}
label{{display:block;margin:18px 0 6px;color:#98a3bc;font-weight:600;font-size:14px}}
input{{width:100%;box-sizing:border-box;padding:12px;border-radius:10px;border:1px solid #2a3452;
background:#151a2b;color:#eef1f8;font-size:17px}}
button{{margin-top:22px;width:100%;padding:14px;border:0;border-radius:12px;background:#f5c542;color:#181408;
font-size:17px;font-weight:700}}</style></head><body><div class="card">{body}</div></body></html>"""

FORM = """<h1>Sign in to RA Hub</h1>
<p>Your Web API key is on your <a href="https://retroachievements.org/settings" target="_blank">RetroAchievements
settings page</a> (look for <b>Web API Key</b>). Copy it, then paste it below.</p>
<form method="post"><label>Username</label>
<input name="u" value="{user}" autocapitalize="off" autocorrect="off" autocomplete="off" spellcheck="false">
<label>Web API key</label>
<input name="k" autocapitalize="off" autocorrect="off" autocomplete="off" spellcheck="false">
<button>Send to handheld</button></form>"""

SENT = "<h1>Sent!</h1><p>Look at your handheld: it's checking your details now. You can close this page.</p>"


def local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("1.1.1.1", 80))  # no packets are sent; this just picks the outgoing interface
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return None


class PhoneLogin:
    """A tiny web form on the local network, only while the sign-in screen is open.
    The path has a random code so other devices can't stumble on it."""

    def __init__(self, username=""):
        self.username = username
        self.token = secrets.token_urlsafe(4)
        self.result = None
        self.server = None
        self.url = None

    def start(self):
        ip = local_ip()
        if not ip:
            return
        owner = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _ok_path(self):
                return self.path.split("?")[0].rstrip("/") == "/" + owner.token

            def _send(self, code, body):
                data = PAGE.format(body=body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                if not self._ok_path():
                    return self._send(404, "<h1>Not found</h1>")
                self._send(200, FORM.format(user=html.escape(owner.username, quote=True)))

            def do_POST(self):
                if not self._ok_path():
                    return self._send(404, "<h1>Not found</h1>")
                n = min(int(self.headers.get("Content-Length") or 0), 4096)
                form = urllib.parse.parse_qs(self.rfile.read(n).decode("utf-8", "replace"))
                u = (form.get("u") or [""])[0].strip()[:64]
                k = (form.get("k") or [""])[0].strip()[:64]
                owner.result = (u, k)
                self._send(200, SENT)

        for port in (8765, 0):
            try:
                self.server = http.server.ThreadingHTTPServer(("0.0.0.0", port), Handler)
                break
            except OSError:
                continue
        if not self.server:
            return
        self.server.daemon_threads = True
        self.url = "http://%s:%d/%s" % (ip, self.server.server_address[1], self.token)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        if self.server:
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            self.server.server_close()
            self.server = None


class LoginScreen(Screen):
    title = "Sign in"

    def __init__(self, app, first_run=False):
        super().__init__(app)
        self.first_run = first_run
        st = app.settings
        self.user = st["username"] or retroarch_username()
        self.key = st["api_key"]
        self.focus = 0 if not self.user else (1 if not self.key else 2)
        self.status, self.status_ok = "", None
        self.checking = False
        self.phone = PhoneLogin(self.user)
        self.phone.start()
        self.qr_tex = None
        self.qr_size = 0

    @property
    def subtitle(self):
        return "RetroAchievements account"

    def hints(self):
        h = [("A", "Edit" if self.focus < 2 else "Sign in")]
        h.append(("B", "Quit" if self.first_run else "Back"))
        return h

    def leave(self):
        self.phone.stop()
        self.app.g.free(self.qr_tex)
        self.qr_tex = None

    def submit(self):
        if self.checking:
            return
        self.checking = True
        self.status, self.status_ok = "Checking with RetroAchievements…", None
        user, key = self.user.strip(), self.key.strip()

        def job():
            ok, msg, profile = check_account(user, key, self.app.cafile)
            self.checking = False
            self.status, self.status_ok = msg, ok
            if ok:
                self.pending_signin = (profile.get("User") or user, key)
        threading.Thread(target=job, daemon=True).start()

    def handle(self, btn):
        if self.checking:
            return btn != "menu"
        if btn == "up":
            self.focus = max(0, self.focus - 1)
        elif btn == "down":
            self.focus = min(2, self.focus + 1)
        elif btn == "a":
            if self.focus == 0:
                self.app.overlay = Keyboard(self.app, "RetroAchievements username", self.user,
                                            lambda v: self._set("user", v))
            elif self.focus == 1:
                self.app.overlay = Keyboard(self.app, "Web API key", self.key, lambda v: self._set("key", v))
            else:
                self.submit()
        elif btn == "start":
            self.submit()
        elif btn == "b":
            if self.first_run:
                return False  # app quits
            self.leave()
            self.app.pop()
        else:
            return btn in ("left", "right", "x", "y", "l1", "r1", "select")
        return True

    def _set(self, field, v):
        setattr(self, field, v)
        self.status = ""
        if field == "user" and not self.key:
            self.focus = 1
        elif self.user and self.key:
            self.focus = 2

    def update(self, dt):
        if self.phone.result:
            self.user, self.key = self.phone.result
            self.phone.result = None
            self.focus = 2
            self.submit()
        pending = getattr(self, "pending_signin", None)
        if pending:
            self.pending_signin = None
            self.leave()
            self.app.sign_in(*pending)

    def qr(self, g, size):
        if self.qr_tex is None and self.phone.url:
            try:
                import qrcode
                from PIL import Image
                q = qrcode.QRCode(border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
                q.add_data(self.phone.url)
                q.make(fit=True)
                m = q.get_matrix()
                n = len(m)
                im = Image.new("L", (n, n), 255)
                im.putdata([0 if v else 255 for row in m for v in row])
                im = im.resize((size, size), Image.NEAREST)
                self.qr_tex = g.pil_texture(im)
                self.qr_size = size
            except Exception as e:
                print("qr failed:", e, flush=True)
                self.phone.url = self.phone.url  # keep the URL text; just no code
                self.qr_tex = False
        return self.qr_tex

    def field(self, g, label, value, x, y, w, focused, placeholder):
        c = self.c
        g.text(label, x, y, 17, c["dim"], "bold")
        panel(g, c, x, y + 28, w, 64, focused, r=14, color=c["panel_lo"] if not focused else c["panel_hi"])
        if value:
            g.text(value, x + 20, y + 28 + 18, 24, c["text"], "medium", max_w=w - 40)
        else:
            g.text(placeholder, x + 20, y + 28 + 20, 20, c["faint"], "medium", max_w=w - 40)

    def draw(self, g, x, y, w, h):
        c = self.c
        lx, ly, lw = x + PAD, y + 16, 700
        lh = h - 32
        panel(g, c, lx, ly, lw, lh)
        g.text("Sign in with your RetroAchievements account", lx + 32, ly + 26, 24, c["text"], "bold")
        g.text("Your Web API key is on retroachievements.org, under Settings (\"Web API Key\").", lx + 32, ly + 62, 16,
               c["dim"], "regular", max_w=lw - 64)
        self.field(g, "USERNAME", self.user, lx + 32, ly + 100, lw - 64, self.focus == 0, "Press A to type")
        self.field(g, "WEB API KEY", self.key, lx + 32, ly + 206, lw - 64, self.focus == 1, "Press A to type")
        by = ly + 330
        bfocus = self.focus == 2
        g.rrect(lx + 32, by, lw - 64, 62, 16, c["accent"] if bfocus else c["panel_hi"])
        if bfocus:
            from ..ui import focus_ring
            focus_ring(g, c, lx + 32, by, lw - 64, 62, 16)
        g.text("Checking…" if self.checking else "Sign in", lx + lw // 2, by + 31, 22,
               c["accent_text"] if bfocus else c["text"], "bold", "center", valign="middle")
        if self.status:
            color = c["good"] if self.status_ok else (c["dim"] if self.status_ok is None else (240, 110, 100))
            lines = g.wrap(self.status, 18, "medium", lw - 64, 2)
            g.text_lines(lines, lx + 32, by + 84, 18, color, "medium", 24)
        # phone panel
        rx = lx + lw + 24
        rw = x + w - PAD - rx
        panel(g, c, rx, ly, rw, lh)
        g.text("Or use your phone", rx + rw // 2, ly + 26, 22, c["text"], "bold", "center")
        if not self.phone.url:
            return empty_note(g, c, "Connect to Wi-Fi first", rx, ly + 40, rw, lh - 40)
        size = min(rw - 120, 280)
        tex = self.qr(g, size)
        qx, qy = rx + (rw - size) // 2, ly + 70
        g.rrect(qx - 12, qy - 12, size + 24, size + 24, 16, (255, 255, 255))
        if tex:
            g.blit(tex, qx, qy, size, size)
        g.text("Scan, paste your key,", rx + rw // 2, qy + size + 30, 17, c["dim"], "medium", "center")
        g.text("and tap Send", rx + rw // 2, qy + size + 54, 17, c["dim"], "medium", "center")
        g.text("Phone and handheld must be on the same Wi-Fi", rx + rw // 2, qy + size + 86, 16, c["accent"], "bold",
               "center", max_w=rw - 24)
        g.text(self.phone.url, rx + rw // 2, ly + lh - 40, 14, c["faint"], "medium", "center", max_w=rw - 24)
