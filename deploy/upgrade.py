#!/usr/bin/env python3
"""Install the form login over deploy/install.py, preserving its password, projects and certificate."""
import hashlib
import io
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

FILES = {
    "frame.webp": "6a65e7f450563b5875061f21220d1dd0d7aaaa1b7414e7383f5f996038ca9b06",
    "login.css": "ad7e39ca391ca5a4e0ecce1be5d406cb1de42da8441dd80771fe4810c927774d",
    "login.html": "0be86bf93fdde57ed19088f5b9a24ca236908f67efdb6911ce5e3549634334dd",
    "login.js": "f5ebbbad7812e8edaa40f13882137c4abb97ddad614008f6adb57a3babcd9b42",
    "member.js": "69e57e34071f1685b7ec93536330594f8404b0541bb1f8c91562e24fda0e07d0",
    "serve.py": "0a03f7cb885313b50388c302fc08c9a9a2702cd2127cbafc0748f4e922d222e9"
}
APP = Path("/opt/instagramolog")
PORTAL = APP / "portal"
UNIT = Path("/etc/systemd/system/instagramolog.service")
DROP = UNIT.with_name(UNIT.name + ".d") / "30-portal.conf"
VHOST = Path("/etc/nginx/sites-available/instagramolog.conf")
LINK = Path("/etc/nginx/sites-enabled/instagramolog.conf")
PASSWORD = Path("/etc/instagramolog/htpasswd")
ROOT = "https://codeload.github.com/Admin335web/Insta_manager/zip/"
OVERRIDE = """[Service]
LoadCredential=studio-password:/etc/instagramolog/htpasswd
ExecStart=
ExecStart=/usr/bin/python3 -B -E -s /opt/instagramolog/portal/serve.py
"""
RATE = """map $uri $igstudio_login_key {
    default "";
    /session/login $binary_remote_addr;
}
limit_req_zone $igstudio_login_key zone=igstudio_logins:1m rate=6r/m;
"""


def ensure(test, text):
    if not test:
        raise RuntimeError(text)


def new_site(old):
    conf = old.replace("127.0.0.1:18743", "127.0.0.1:18744")
    conf = conf.replace("map $http_origin", RATE + "map $http_origin")
    conf = conf.replace('    auth_basic "Instagramolog";\n    auth_basic_user_file /etc/instagramolog/htpasswd;',
                        '    auth_basic off;\n    limit_req zone=igstudio_logins burst=7 nodelay;\n    limit_req_status 429;')
    conf = conf.replace('proxy_set_header Cookie "";', 'proxy_set_header Cookie $http_cookie;')
    ensure("auth_basic off;" in conf and "18743" not in conf and RATE in conf
           and "auth_basic_user_file" not in conf and "Cookie $http_cookie;" in conf,
           "Неожиданный формат nginx")
    return conf


def execute(*args, timeout=45):
    return subprocess.run(args, stdout=subprocess.PIPE, timeout=timeout, check=True).stdout


def digest(content):
    return hashlib.sha256(content).hexdigest()


def fetch(rev):
    with urllib.request.urlopen(ROOT + rev, timeout=45) as response:
        data = response.read(8_000_001)
    ensure(len(data) <= 8_000_000, "Архив слишком большой")
    result = {}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name, sha in FILES.items():
            info = archive.getinfo(f"Insta_manager-{rev}/deploy/portal/{name}")
            ensure(info.file_size <= 2_000_000, "Файл слишком большой")
            blob = archive.read(info)
            ensure(digest(blob) == sha, f"Не совпала контрольная сумма {name}")
            result[name] = blob
    compile(result["serve.py"], "serve.py", "exec")
    return result


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), 0o644)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def probe(domain, direct=False):
    if direct:
        url = "http://127.0.0.1:18744"
        args = []
    else:
        url = "https://" + domain
        args = ["--resolve", domain + ":443:127.0.0.1"]
    def get(path):
        return execute("curl", "-q", "-si", "--http1.1", "--noproxy", "*", "--max-time", "4", *args, url+path)
    for _ in range(32):
        try:
            main = get("/")
            if main.splitlines()[0].split()[1] == b"200" and b'id="sign-in"' in main:
                break
        except (subprocess.CalledProcessError, IndexError):
            pass
        time.sleep(.5)
    else:
        raise RuntimeError("Страница входа не отвечает")
    for path in ("/data", "/health", "/web/app.js"):
        res = get(path)
        ensure(res.splitlines()[0].split()[1] == b"401" and b"www-authenticate:" not in res.lower(),
               f"Проверка доступа не пройдена для {path}")
    for path in ("/portal/login.css", "/portal/login.js", "/portal/frame.webp", "/web/golos-cyrillic.woff2"):
        res = get(path)
        ensure(res.splitlines()[0].split()[1] == b"200", f"Ошибка загрузки {path}")


def reload_nginx():
    execute("nginx", "-t")
    execute("systemctl", "reload", "nginx")


def restart():
    execute("systemctl", "daemon-reload")
    execute("systemctl", "restart", UNIT.name)


def install(rev):
    import fcntl
    ensure(os.geteuid() == 0 and re.fullmatch("[0-9a-f]{40}", rev), "Нужна консоль root и версия обновления")
    lock = os.open("/run/instagramolog-install.lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    os.umask(0o022)
    ensure((APP/"REVISION").read_text().strip() == "0cfd7ba086938bc49f4748c12b71a5cd32d7e178",
           "Версия студии отличается. Файлы не менялись.")
    ensure(LINK.is_symlink() and LINK.resolve() == VHOST and not VHOST.is_symlink(),
           "Сначала проверьте настройки nginx для студии")
    old = VHOST.read_text()
    host = re.search(r"server_name ([a-z0-9.-]+);", old)
    ensure(host, "Не удалось найти домен студии")
    domain = host[1]
    if (DROP.is_file() and DROP.read_text() == OVERRIDE and
            all((PORTAL/name).is_file() and digest((PORTAL/name).read_bytes()) == sha for name, sha in FILES.items())):
        probe(domain)
        print("Обновление уже установлено. https://" + domain + "/")
        return
    ensure(digest(old.replace(domain, "NAME").encode()) ==
           "1ddba4785fc94519f5be6b2eee1da62ae21224702a752d4bc20312e3dcb5d896",
           "Конфигурация сайта изменилась. Перезаписи не будет.")
    ensure(digest(UNIT.read_bytes()) == "30a864b517b34b903683c2a2b2a334ea5054adb3f2b4af53d47128a61f252995",
           "Служба отличается от начальной версии")
    ensure(not os.path.lexists(PORTAL) and not os.path.lexists(DROP) and not DROP.parent.is_symlink(),
           "Каталог или настройки входа уже существуют")
    ensure(not PASSWORD.is_symlink() and re.fullmatch(rb"insta:\$6\$[./a-zA-Z0-9]{1,16}\$[./a-zA-Z0-9]{86}",
           PASSWORD.read_bytes().strip()), "Формат пароля отличается от начальной установки")
    ensure(int(execute("systemctl", "--version").split()[1]) >= 247, "Нужен systemd 247 или новее")
    ensure(Path("/usr/bin/openssl").is_file() and Path("/usr/bin/python3").is_file(), "Нужны OpenSSL и Python")
    execute("/usr/bin/python3", "-I", "-c", "import sqlite3, hmac")
    execute("systemctl", "is-active", "--quiet", UNIT.name)
    execute("nginx", "-t")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 18744))
    new = new_site(old)
    print("Загружаю и сверяю файлы страницы входа...", flush=True)
    files = fetch(rev)
    if not DROP.parent.exists():
        DROP.parent.mkdir(mode=0o755)
    stash = Path(tempfile.mkdtemp(prefix="instagramolog-backup-", dir="/root"))
    shutil.copy2(VHOST, stash / "nginx.conf")
    shutil.copy2(UNIT, stash / "studio.service")
    print(f"Резервная копия в {stash}", flush=True)
    PORTAL.mkdir(mode=0o755)
    try:
        for name, content in files.items():
            atomic(PORTAL/name, content)
        atomic(DROP, OVERRIDE.encode())
        print("Проверяю новую форму и защиту проектов...", flush=True)
        restart()
        probe(domain, direct=True)
        ensure(VHOST.read_text() == old, "Файл nginx был изменён параллельно")
        atomic(VHOST, new.encode())
        reload_nginx()
        probe(domain)
        execute("systemctl", "is-active", "--quiet", UNIT.name)
    except BaseException:
        print("Возвращаю прежний вход...", flush=True)
        if VHOST.read_text() == new:
            atomic(VHOST, old.encode())
            reload_nginx()
        DROP.unlink(missing_ok=True)
        restart()
        shutil.move(str(PORTAL), str(stash / "failed-portal"))
        raise
    print("Готово. Откройте https://" + domain + "/")
    print("Логин insta. Пароль остался прежним.")


if __name__ == "__main__":
    try:
        ensure(len(sys.argv) == 2, "Укажите идентификатор обновления")
        install(sys.argv[1])
    except KeyboardInterrupt:
        sys.exit("Установка прервана")
    except Exception as exc:
        sys.exit(f"Стоп. {exc}")
