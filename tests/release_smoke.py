"""Проверка чистого ZIP через команду запуска для данной системы."""
from contextlib import closing
import json
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import Request, build_opener, ProxyHandler
from zipfile import ZipFile

from tools.pack import build


def check():
    with TemporaryDirectory() as root:
        directory = Path(root) / "Студия тест"
        build(Path(root))
        with ZipFile(Path(root) / "Instagramolog-Windows.zip") as archive:
            archive.extractall(directory)
        with closing(socket.socket()) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        base = f"http://127.0.0.1:{port}"
        http = build_opener(ProxyHandler({}))
        windows = sys.platform == "win32"
        cmd = ["cmd.exe", "/d", "/c", "START.cmd"] if windows else [
            sys.executable, "-E", "-s", "-B", "-X", "utf8", "studio.py"]
        cmd.extend(["--port", str(port), "--offline", "--no-browser", "--data-dir", "local"])
        for iteration in range(2):
            process = subprocess.Popen(cmd, cwd=directory, stdin=subprocess.DEVNULL)
            try:
                deadline = time.monotonic() + 20
                while True:
                    try:
                        with http.open(base + "/health", timeout=2) as resp:
                            assert json.load(resp)["service"] == "instagramolog"
                        break
                    except OSError:
                        if process.poll() is not None or time.monotonic() >= deadline:
                            raise
                        time.sleep(.15)
                with http.open(base, timeout=3) as resp:
                    assert 'data-mode="server"' in resp.read().decode()
                if iteration == 0:
                    req = Request(base + "/create", json.dumps({"topic": "Глина"}).encode(),
                                  {"X-Local": "studio", "Origin": base, "Content-Type": "application/json"})
                    with http.open(req, timeout=3) as resp:
                        assert len(json.load(resp)["projects"]) == 4
                else:
                    with http.open(base + "/data", timeout=3) as resp:
                        state = json.load(resp)
                        assert state["offline"] and len(state["projects"]) == 4
                        assert state["projects"][-1]["topic"] == "Глина"
            finally:
                if process.poll() is None:
                    if windows:
                        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=True)
                    else:
                        process.terminate()
                process.wait(timeout=10)
    print("ZIP проверен. Создание и перезапуск прошли.")


if __name__ == "__main__":
    check()
