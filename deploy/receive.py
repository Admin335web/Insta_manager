#!/usr/bin/env python3
"""Temporary, one-use HTTPS transfer into the studio's existing EnvironmentFile."""
import hashlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
import re
import signal
import socketserver
import stat
import subprocess
import sys
import tempfile
import time

ENV = Path("/etc/instagramolog/studio.env")
SITE = Path("/etc/nginx/sites-available/instagramolog.conf")
UNIT = Path("/etc/systemd/system/instagramolog.service")
OVER = Path(str(UNIT) + ".d/30-portal.conf")
VHOST_DIGEST = "1ab434f52e8a75fa108cda498f3a52604f928b508c2bf3f90f342f6622bfcabf"
SVC_DIGEST = "30a864b517b34b903683c2a2b2a334ea5054adb3f2b4af53d47128a61f252995"
DROP_DIGEST = "4db5ef707f4205d09231fbe4fab066825b6a10915a34d407cfaf02e51f8914d1"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(*args):
    subprocess.run(args, stdout=subprocess.DEVNULL, timeout=35, check=True)


def replace(path, data, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            os.fchmod(f.fileno(), mode)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def reload_web():
    run("nginx", "-t")
    run("systemctl", "reload", "nginx")


def restart():
    run("systemctl", "restart", UNIT.name)
    for _ in range(35):
        c = http.client.HTTPConnection("127.0.0.1", 18744, timeout=2)
        try:
            c.request("GET", "/")
            r = c.getresponse()
            if r.status == 200 and b'id="sign-in"' in r.read(30000):
                run("systemctl", "is-active", "--quiet", UNIT.name)
                return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            c.close()
        time.sleep(.35)
    raise RuntimeError("Служба не ответила")


def api_check(key):
    # No input or model, so the API validates the request but cannot generate output.
    c = http.client.HTTPSConnection("api.openai.com", timeout=10)
    try:
        c.request("POST", "/v1/responses", body=b"{}", headers={
            "Authorization": "Bearer " + key.decode("ascii"), "Content-Type": "application/json"})
        res = c.getresponse()
        body = res.read(32000).lower()
        if res.status == 400 and b"model" in body and b"invalid_request_error" in body:
            return "authorized"
        if b"unsupported_country" in body or b"unsupported region" in body:
            return "region"
        if res.status == 401:
            return "rejected"
        if res.status == 403 and b"scope" in body:
            return "permission"
        return "http_" + str(res.status)
    except (OSError, http.client.HTTPException):
        return "unreachable"
    finally:
        c.close()


def activate(key):
    old = ENV.read_bytes()
    check(old.strip() in (b"OPENAI_API_KEY=", b"OPENAI_API_KEY=" + key), "Настройки изменены")
    new = b"OPENAI_API_KEY=" + key + b"\n"
    api = api_check(key)
    if api == "rejected":
        return {"result":"rejected", "api":api}
    try:
        replace(ENV, new, 0o600)
        restart()
        check(ENV.stat().st_uid == 0 and stat.S_IMODE(ENV.stat().st_mode) == 0o600
              and hmac.compare_digest(ENV.read_bytes(), new), "Проверка записи не пройдена")
    except BaseException:
        replace(ENV, old, 0o600)
        restart()
        raise
    return {"result":"installed", "api":api}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.reply(200, {"ready":self.server.verifier})

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 84 <= size <= 600 or self.headers.get("Transfer-Encoding"):
            return self.reply(400, {})
        raw = self.rfile.read(size)
        proof, _, key = raw.partition(b"\n")
        if (len(raw) != size or len(proof) != 64
                or not hmac.compare_digest(sha(proof), self.server.verifier)
                or not re.fullmatch(rb"sk-[A-Za-z0-9_-]{16,512}", key)):
            return self.reply(403, {})
        self.server.result = {"result":"failed"}
        try:
            self.server.result = activate(key)
        except Exception:
            return self.reply(500, self.server.result)
        self.reply(200, self.server.result)


def temporary_config(previous, verifier, upstream):
    marker = "    location / {\n        proxy_pass http://127.0.0.1:18744;"
    check(previous.count(marker) == 1, "Изменена конфигурация сайта")
    route = f"""    location = /portal/connect-{verifier[:24]} {{
        access_log off;
        client_max_body_size 1k;
        client_body_buffer_size 2k;
        client_body_in_file_only off;
        client_body_timeout 8s;
        proxy_read_timeout 80s;
        proxy_buffering off;
        proxy_cache off;
        proxy_pass_request_headers off;
        proxy_set_header Host localhost;
        proxy_set_header Connection close;
        proxy_pass {upstream};
    }}
"""
    return previous.replace(marker, route + marker)


def receiver_class():
    class Receiver(socketserver.UnixStreamServer):
        timeout = 1
        result = None

        def get_request(self):
            sock, addr = super().get_request()
            sock.settimeout(6)
            return sock, addr

        def handle_error(self, request, client_address):
            pass
    return Receiver


def receive(verifier):
    import fcntl
    check(os.geteuid() == 0, "Нужна консоль root")
    check(re.fullmatch("[a-f0-9]{64}", verifier), "Неверный идентификатор передачи")
    os.umask(0o077)
    lock = os.open("/run/instagramolog-install.lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    check(not ENV.is_symlink() and ENV.is_file() and ENV.stat().st_uid == 0, "Проверьте studio.env")
    check(ENV.read_bytes().strip() == b"OPENAI_API_KEY=", "Ключ уже задан или настройки изменены. Перезаписи не было.")
    check(sha(UNIT.read_bytes()) == SVC_DIGEST and sha(OVER.read_bytes()) == DROP_DIGEST,
          "Настройки службы изменены")
    check(not SITE.is_symlink() and (Path("/etc/nginx/sites-enabled")/SITE.name).resolve() == SITE,
          "Сайт настроен по-другому")
    previous = SITE.read_text()
    match = re.search(r"\bserver_name ([a-z0-9.-]+);", previous)
    check(match and sha(previous.replace(match[1], "NAME").encode()) == VHOST_DIGEST, "Проверьте настройки сайта")
    run("systemctl", "is-active", "--quiet", UNIT.name)
    run("nginx", "-t")
    gid = (ENV.parent/"htpasswd").stat().st_gid

    def stop(*args):
        raise KeyboardInterrupt
    for sig in (signal.SIGHUP, signal.SIGTERM):
        signal.signal(sig, stop)

    with tempfile.TemporaryDirectory(prefix="ig-link-", dir="/run") as directory:
        path = Path(directory) / "one.sock"
        os.chown(directory, 0, gid)
        os.chmod(directory, 0o710)
        with receiver_class()(str(path), Handler) as receiver:
            receiver.verifier = verifier
            os.chown(path, 0, gid)
            os.chmod(path, 0o660)
            temp = temporary_config(previous, verifier, "http://unix:" + str(path) + ":/")
            try:
                replace(SITE, temp.encode(), 0o644)
                reload_web()
                print("Ожидаю одноразовую передачу с компьютера. Ничего вводить не нужно.", flush=True)
                deadline = time.monotonic() + 240
                while receiver.result is None and time.monotonic() < deadline:
                    receiver.handle_request()
            finally:
                for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
                    signal.signal(sig, signal.SIG_IGN)
                if SITE.read_text() == temp:
                    replace(SITE, previous.encode(), 0o644)
                    reload_web()
                else:
                    raise RuntimeError("Конфигурацию nginx изменили параллельно. Проверьте файл сайта.")
            check(receiver.result, "Время ожидания истекло. Повторите запуск с компьютера.")
            check(receiver.result["result"] == "installed", "Установка не выполнена. Статус " + receiver.result["result"])
            print("Ключ сохранён, студия перезапущена. Канал закрыт.")
            print("Проверка доступа к OpenAI —", receiver.result["api"])


if __name__ == "__main__":
    try:
        check(len(sys.argv) == 2, "Укажите идентификатор передачи")
        receive(sys.argv[1])
    except KeyboardInterrupt:
        sys.exit("Остановлено")
    except Exception as error:
        sys.exit("Стоп. " + (str(error) if isinstance(error, RuntimeError) else type(error).__name__))
