"""Инстаграмолог. Однопользовательская студия на этом компьютере."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import webbrowser

from projects import BASE, HOUR, change, get_project, initial, merge
from sources import Instagram, now, search

ADDRESS = "127.0.0.1"
DEFAULT_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "InstaStudio-Local-1"
MIME = {".js": "text/javascript", ".css": "text/css"}


def load(path):
    if not path.exists():
        return initial()
    try:
        state = json.loads(path.read_text("utf-8"))
        get_project(state, state["selected"])
        for p in state["projects"]:
            if not (isinstance(p["videos"], list) and isinstance(p["saved"], dict)
                    and isinstance(p["hidden"], list) and p["topic"] and p["query"]):
                raise ValueError
        return state
    except (KeyError, ValueError, TypeError):
        raise ValueError(f"Ошибка чтения {path}. Проверьте файл и резервную копию .bak.") from None


def store(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, allow_nan=False), "utf-8")
    if path.exists():
        backup = path.with_suffix(".json.bak.tmp")
        backup.write_bytes(path.read_bytes())
        os.replace(backup, path.with_suffix(".json.bak"))
    os.replace(temp, path)


class Studio:
    def __init__(self, directory, offline=False, instagram=None):
        self.file = Path(directory) / "projects.json"
        self.state = load(self.file)
        self.offline, self.instagram = offline, instagram
        self.pending = set()
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(max_workers=3)
        self.stopped = threading.Event()
        self.warning = ""

    def snapshot(self):
        with self.lock:
            return {**self.state, "pending": sorted(self.pending), "offline": self.offline,
                    "instagram": bool(self.instagram), "warning": self.warning}

    def commit(self, state):
        store(self.file, state)
        self.state = state
        self.warning = ""

    def perform(self, op, data):
        with self.lock:
            pid = data.get("id")
            if op in ("update", "refresh") and pid in self.pending:
                raise ValueError("Дождитесь завершения поиска.")
            if op == "refresh" and self.offline:
                raise ValueError("Включён автономный режим.")
            state = deepcopy(self.state)
            p = change(state, op, data)
            if op == "refresh":
                if now() - p.get("last", 0) < 15000:
                    raise ValueError("Повторите поиск через 15 секунд.")
            else:
                self.commit(state)
            if op == "refresh" or (op in ("create", "update") and p.get("auto")):
                self.schedule(p)
            return self.snapshot()

    def schedule(self, project):
        with self.lock:
            pid = project["id"]
            if self.offline or self.stopped.is_set() or pid in self.pending:
                return
            self.pending.add(pid)
            self.pool.submit(self.refresh, deepcopy(project))

    def refresh(self, project):
        pid = project["id"]
        try:
            try:
                result = search(project, self.instagram)
            except Exception:
                result = [], [["Поиск", "Источники недоступны"]], project["query"]
            with self.lock:
                # Пока шёл запрос, пользователь мог сохранить идеи или добавить ролики.
                state = deepcopy(self.state)
                merge(get_project(state, pid), result)
                self.commit(state)
        except Exception:
            self.warning = "Не удалось записать обновление. Проверьте место и доступ к папке данных."
        finally:
            with self.lock:
                self.pending.discard(pid)

    def tick(self):
        with self.lock:
            for p in self.state["projects"]:
                if p.get("auto") and now() - p.get("last", 0) >= p.get("interval", 6) * HOUR:
                    self.schedule(p)

    def watch(self):
        while not self.stopped.is_set():
            self.tick()
            self.stopped.wait(60)

    def close(self):
        self.stopped.set()
        self.pool.shutdown(wait=False, cancel_futures=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data, code=200, mime="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        thumbs = "" if self.server.app.offline else " https://i.ytimg.com"
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; connect-src 'self'; script-src 'self' 'unsafe-inline'; "
                         f"style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:{thumbs}; "
                         "media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; "
                         "form-action 'none'; object-src 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.addr:
            return self.send({}, 403)
        if self.path == "/data":
            return self.send(self.server.app.snapshot())
        if self.path == "/health":
            return self.send({"service": "instagramolog", "version": 2})
        if self.path in ("/", "/index.html"):
            page = (BASE / "index.html").read_bytes()
            return self.send(page.replace(b'data-mode="file"', b'data-mode="server"'), mime="text/html")
        if self.path in self.server.assets:
            path = self.server.assets[self.path]
            return self.send(path.read_bytes(), mime=MIME[path.suffix])
        self.send({}, 404)

    def do_POST(self):
        if (self.headers.get("Origin") != "http://" + self.server.addr
                or self.headers.get("Host") != self.server.addr
                or self.headers.get("X-Local") != "studio"):
            return self.send({}, 403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 512000:
                return self.send({"error": "Допустимый размер запроса до 500 КБ."}, 413)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                return self.send({}, 400)
            result = self.server.app.perform(self.path[1:], data)
        except OSError:
            return self.send({"error": "Ошибка записи. Изменения не применены."}, 500)
        except ValueError as err:
            return self.send({"error": str(err)[:180]}, 400)
        except (KeyError, AttributeError, TypeError, OverflowError):
            return self.send({"error": "Проверьте формат данных."}, 400)
        self.send(result)


def make_server(port, directory, offline=False, instagram=None):
    server = ThreadingHTTPServer((ADDRESS, port), Handler)
    try:
        server.app = Studio(directory, offline, instagram)
        server.addr = f"{ADDRESS}:{server.server_port}"
        server.assets = {"/web/" + f.name: f for f in (BASE / "web").iterdir()
                         if f.suffix in MIME and f.is_file() and not f.is_symlink()}
    except Exception:
        server.server_close()
        raise
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18742)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--no-browser", "--check", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--instagram", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Порт от 1 до 65535.")
    api = None
    if args.instagram:
        api = Instagram(os.environ.get("META_ACCESS_TOKEN", "").strip(),
                        os.environ.get("IG_USER_ID", "").strip(),
                        os.environ.get("META_GRAPH_VERSION", "v27.0").strip())
    with make_server(args.port, args.data_dir, args.offline, api) as server:
        url = "http://" + server.addr + "/"
        print("Инстаграмолог ·", url, "\nДанные ·", server.app.file, flush=True)
        print("Сверните окно. Для остановки нажмите Ctrl+C.", flush=True)
        if not args.offline:
            threading.Thread(target=server.app.watch, daemon=True).start()
        if not args.no_browser:
            threading.Timer(0.3, webbrowser.open, args=(url,)).start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.app.close()


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        sys.exit(str(exc))
    except OSError as exc:
        sys.exit(f"Проверьте папку данных и доступность порта. {exc}")
