"""Single-user web entry point for the existing studio. No credentials in the static directory."""
from contextlib import closing
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import studio

PORT = 18744
COOKIE = "__Host-igstudio"
DATA = Path("/var/lib/instagramolog")
LOGIN_PAGE = (HERE / "login.html").read_bytes()
FILES = {
    "/portal/login.css": (HERE / "login.css", "text/css"),
    "/portal/login.js": (HERE / "login.js", "text/javascript"),
    "/portal/frame.webp": (HERE / "frame.webp", "image/webp"),
    "/web/golos-cyrillic.woff2": (studio.BASE / "web/golos-cyrillic.woff2", "font/woff2"),
    "/web/golos-latin.woff2": (studio.BASE / "web/golos-latin.woff2", "font/woff2"),
}
MEMBER = b"""<script defer src="/portal/member.js"></script>
<style>
@media(max-width:1180px){
 .finder-mode #head{gap:16px}
 .finder-mode #head .nav-actions button span{display:none}
 .finder-mode #head .nav-actions button{height:40px;width:40px;padding:0}
}
@media(max-width:875px){
 .finder-mode #head{gap:8px}
 .finder-mode .section-nav{gap:9px}
}
@media(max-width:760px){
 .finder-mode #head{flex-wrap:wrap;row-gap:0;padding-top:9px;justify-content:space-between}
 .finder-mode .section-nav{order:3;justify-content:space-between;gap:8px;flex:0 0 100%}
 .finder-mode #head .section-nav button{height:44px;gap:5px}
}
@media(max-width:374px){
 .finder-mode .wordmark{font-size:15px;gap:5px}
 .finder-mode #head .nav-actions button{width:36px}
}
</style>
"""


class Sessions:
    def __init__(self, credential, directory, openssl="/usr/bin/openssl"):
        self.openssl = openssl
        login, self.verifier = credential.strip().split(":", 1)
        if login != "insta" or not re.fullmatch(r"\$6\$[./0-9A-Za-z]{1,16}\$[./0-9A-Za-z]{86}", self.verifier):
            raise ValueError("Unsupported studio credential")
        self.path = directory / "web-sessions.sqlite3"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS sessions (id BLOB PRIMARY KEY, expiry INTEGER NOT NULL)")
            db.execute("DELETE FROM sessions WHERE expiry <= ?", (int(time.time()),))

    def check(self, name, password):
        if (not isinstance(name, str) or not isinstance(password, str)
                or not re.fullmatch(r"[!-~]{1,100}", password)):
            return False
        # The initial installation used OpenSSL SHA-512 crypt. Keep the same hash.
        result = subprocess.run([self.openssl, "passwd", "-6", "-salt",
                                 self.verifier.split("$")[2], "-stdin"],
                                input=password.encode("ascii") + b"\n", capture_output=True,
                                check=True, timeout=5)
        return hmac.compare_digest(result.stdout.strip(), self.verifier.encode("ascii")) and name == "insta"

    def identifier(self, token):
        # A password change also revokes previously issued sessions.
        return hmac.digest(self.verifier.encode("ascii"), token.encode("ascii"), "sha256")

    def active(self, token):
        if not token:
            return False
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute("SELECT 1 FROM sessions WHERE id=? AND expiry>?",
                              (self.identifier(token), int(time.time()))).fetchone() is not None

    def change(self, old, lifetime=0):
        token = secrets.token_urlsafe(32) if lifetime else ""
        now = int(time.time())
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DELETE FROM sessions WHERE expiry<=? OR id=?", (now, self.identifier(old)))
            if token:
                db.execute("DELETE FROM sessions WHERE rowid NOT IN "
                           "(SELECT rowid FROM sessions ORDER BY rowid DESC LIMIT 31)")
                db.execute("INSERT INTO sessions VALUES (?,?)", (self.identifier(token), now+lifetime))
        return token


class Portal(studio.Handler):
    def token(self):
        for item in self.headers.get("Cookie", "").split(";"):
            name, _, value = item.strip().partition("=")
            if name == COOKIE and re.fullmatch(r"[a-zA-Z0-9_-]{43}", value):
                return value
        return ""

    def send(self, data, code=200, mime="application/json"):
        if mime == "text/html" and data is not LOGIN_PAGE:
            data = data.replace(b"</head>", MEMBER + b"</head>", 1)
        return super().send(data, code, mime)

    def end_headers(self):
        if getattr(self, "session_cookie", ""):
            self.send_header("Set-Cookie", self.session_cookie)
        if getattr(self, "sign_in", False):
            self.send_header("Content-Security-Policy", "default-src 'self'; object-src 'none'; "
                             "img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        super().end_headers()

    def do_GET(self):
        if self.headers.get("Host") != self.server.addr:
            return self.send({}, 403)
        path = self.path.partition("?")[0]
        if path in FILES:
            filename, mime = FILES[path]
            return self.send(filename.read_bytes(), mime=mime)
        if path in ("/", "/index.html", "/login"):
            self.path = "/"
        if not self.server.sessions.active(self.token()):
            if self.path == "/":
                self.sign_in = True
                return self.send(LOGIN_PAGE, mime="text/html")
            return self.send({"error": "Войдите в студию."}, 401)
        if self.path == "/session/status":
            return self.send({"ok": True})
        if self.path == "/portal/member.js":
            return self.send((HERE / "member.js").read_bytes(), mime="text/javascript")
        return super().do_GET()

    def do_POST(self):
        if (self.headers.get("Host") != self.server.addr
                or self.headers.get("Origin") != "http://" + self.server.addr
                or self.headers.get("X-Local") != "studio"):
            return self.send({}, 403)
        if self.path not in ("/session/login", "/session/logout"):
            if not self.server.sessions.active(self.token()):
                return self.send({"error": "Войдите в студию."}, 401)
            return super().do_POST()
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2048 or self.headers.get_content_type() != "application/json":
                return self.send({}, 400)
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                return self.send({}, 400)
        except (ValueError, RecursionError):
            return self.send({}, 400)
        try:
            seconds, age = 0, "; Max-Age=0"
            if self.path == "/session/login":
                if not self.server.sessions.check(body.get("username"), body.get("password")):
                    return self.send({"ok": False}, 401)
                remember = body.get("remember") is True
                seconds = (30*86400) if remember else 12*3600
                age = f"; Max-Age={seconds}" if remember else ""
            value = self.server.sessions.change(self.token(), seconds)
        except (sqlite3.Error, OSError, subprocess.SubprocessError):
            return self.send({"ok": False}, 503)
        self.session_cookie = f"{COOKIE}={value}; Path=/; HttpOnly; Secure; SameSite=Lax{age}"
        return self.send({"ok": True})


def make_server(port, directory, credential, openssl="/usr/bin/openssl"):
    sessions = Sessions(credential, directory, openssl)
    server = studio.make_server(port, directory)
    server.RequestHandlerClass = Portal
    server.sessions = sessions
    return server


if __name__ == "__main__":
    secret = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "studio-password"
    with make_server(PORT, DATA, secret.read_text("ascii")) as server:
        threading.Thread(target=server.app.watch, daemon=True).start()
        try:
            server.serve_forever()
        finally:
            server.app.close()
