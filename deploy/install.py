#!/usr/bin/env python3
"""First install of the single-user studio on a dedicated name on an existing nginx host."""
import base64
import getpass
import hashlib
import io
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

REV = "0cfd7ba086938bc49f4748c12b71a5cd32d7e178"
MANIFEST = "1812ea7d87eabf68e8929b2c5d86e41df6245382f4450c4ae69479f5ad93af61"
REPO = "Admin335web/Insta_manager"
APP = Path("/opt/instagramolog")
CONF = Path("/etc/instagramolog")
DATA = Path("/var/lib/instagramolog")
ACME = Path("/var/www/instagramolog-acme")
UNIT = Path("/etc/systemd/system/instagramolog.service")
VHOST = Path("/etc/nginx/sites-available/instagramolog.conf")
LINK = Path("/etc/nginx/sites-enabled/instagramolog.conf")
LOGIN = "insta"
PORT = 18743

SERVICE = f"""[Unit]
Description=Instagramolog single-user studio
After=network.target

[Service]
Type=simple
DynamicUser=yes
User=instagramolog
StateDirectory=instagramolog
StateDirectoryMode=0700
WorkingDirectory={APP}
EnvironmentFile={CONF}/studio.env
ExecStart=/usr/bin/python3 -B -E -s {APP}/studio.py --no-browser --port {PORT} --data-dir {DATA}
Restart=on-failure
RestartSec=4
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
PrivateDevices=yes
ProtectSystem=strict
ProtectHome=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictSUIDSGID=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX AF_NETLINK

[Install]
WantedBy=multi-user.target
"""


def virtual_host(domain, tls):
    response = f"308 https://{domain}$request_uri" if tls else "503"
    http = f"""server {{
    listen 80;
    server_name {domain};
    location ^~ /.well-known/acme-challenge/ {{
        root {ACME};
        default_type text/plain;
        try_files $uri =404;
    }}
    location / {{ return {response}; }}
}}
"""
    if not tls:
        return http
    return http + f"""
# Only the studio's HTTPS origin may satisfy the local server's POST check.
map $http_origin $instagramolog_origin {{
    default "";
    "https://{domain}" "http://127.0.0.1:{PORT}";
}}
server {{
    listen 443 ssl;
    server_name {domain};
    ssl_certificate /etc/letsencrypt/live/{domain}/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/{domain}/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    add_header X-Robots-Tag "noindex, nofollow, noarchive" always;
    add_header Strict-Transport-Security "max-age=86400" always;
    auth_basic "Instagramolog";
    auth_basic_user_file {CONF}/htpasswd;
    client_max_body_size 500k;
    location / {{
        proxy_pass http://127.0.0.1:{PORT};
        proxy_http_version 1.1;
        proxy_set_header Host 127.0.0.1:{PORT};
        proxy_set_header Origin $instagramolog_origin;
        proxy_set_header Authorization "";
        proxy_set_header Cookie "";
        proxy_set_header Connection "";
        proxy_read_timeout 360s;
        proxy_cache off;
    }}
}}
"""


def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def run(*args, stdin=None, quiet=True, timeout=60):
    cmd = [str(arg) for arg in args]
    result = subprocess.run(cmd, input=stdin, stdout=subprocess.PIPE if quiet else None,
                            check=True, timeout=timeout)
    return result.stdout


def release():
    url = f"https://codeload.github.com/{REPO}/zip/{REV}"
    with urllib.request.urlopen(url, timeout=45) as response:
        archive = response.read(8_000_001)
    check(len(archive) <= 8_000_000, "Слишком большой архив")
    prefix = f"Insta_manager-{REV}/"
    files = {}
    with zipfile.ZipFile(io.BytesIO(archive)) as z:
        check(sum(i.file_size for i in z.infolist()) <= 12_000_000, "Превышен размер распаковки")
        for info in z.infolist():
            check(info.filename.startswith(prefix), "Неожиданный каталог в архиве")
            name = info.filename[len(prefix):]
            if info.is_dir():
                continue
            path = PurePosixPath(name)
            check(re.fullmatch(r"[A-Za-z0-9._/-]+", name) and ".." not in path.parts and
                  not path.is_absolute() and name == str(path) and name not in files, "Недопустимое имя файла")
            if ((len(path.parts) == 1 and (name == "index.html" or path.suffix == ".py"))
                or (path.parts[0] in ("web", "diagnostics")
                    and path.suffix in (".css", ".js", ".py", ".woff2", ".txt", ".csv"))):
                files[name] = z.read(info)
    digest = hashlib.sha256()
    for name, data in sorted(files.items()):
        digest.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    check(digest.hexdigest() == MANIFEST, "Загруженные файлы не прошли проверку SHA-256")
    return files


def put(path, content, mode=0o644, gid=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(content if isinstance(content, bytes) else content.encode())
            stream.flush()
            if gid is not None:
                os.fchown(stream.fileno(), 0, gid)
            os.fchmod(stream.fileno(), mode)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def nginx_reload():
    run("nginx", "-t")
    run("systemctl", "reload", "nginx")
    time.sleep(0.7)


def probe(domain, path, *, tls=True, auth="", origin=None, body=None, want=200):
    port, scheme = (443, "https") if tls else (80, "http")
    cmd = ["curl", "-q", "--noproxy", "*", "-sS", "--max-time", "12",
           "--resolve", f"{domain}:{port}:127.0.0.1", "-w", "\n%{http_code}"]
    if origin is not None:
        cmd += ["-H", f"Origin: {origin}"]
    if body is not None:
        cmd += ["-H", "Content-Type: application/json", "-H", "X-Local: studio",
                "--data-raw", json.dumps(body)]
    # No passwords in command arguments, the console, nginx logs or curl config files.
    cfg = f'header = "Authorization: Basic {auth}"\n'.encode() if auth else b""
    result = run(*cmd, "--config", "-", f"{scheme}://{domain}{path}", stdin=cfg)
    payload, status = result.rsplit(b"\n", 1)
    check(int(status) == want, f"{path}: ожидался HTTP {want}, получен {status.decode()}")
    return payload


def health():
    for _ in range(30):
        try:
            res = run("curl", "-q", "--noproxy", "*", "-sf", "--max-time", "3",
                      f"http://127.0.0.1:{PORT}/health")
            if json.loads(res) == {"service": "instagramolog", "version": 3, "mode": "live"}:
                return
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
        time.sleep(0.5)
    raise RuntimeError("Студия не запустилась. Проверьте journalctl -u instagramolog.service")


def verify(domain, auth, has_key):
    origin = f"https://{domain}"
    probe(domain, "/", tls=False, want=308)
    for path in ("/", "/data", "/web/app.js"):
        probe(domain, path, want=401)
    check(b'data-mode="server"' in probe(domain, "/", auth=auth), "Проверка страницы")
    check(probe(domain, "/web/app.js", auth=auth), "Не загружается клиент")
    state = json.loads(probe(domain, "/data", auth=auth))
    check(state["searchConnected"] == has_key, "Настройка поиска не применилась")
    body = {"id": state["selected"]}
    for bad in ("https://other.invalid", None):
        probe(domain, "/select", auth=auth, origin=bad, body=body, want=403)
    check(json.loads(probe(domain, "/select", auth=auth, origin=origin, body=body))["selected"] == body["id"],
          "Не удалось сохранить выбранный проект")
    run("systemctl", "restart", UNIT.name)
    health()
    check(json.loads(probe(domain, "/data", auth=auth))["selected"] == body["id"],
          "Не удалось восстановить данные после перезапуска")


def preflight(domain, ip):
    import grp
    import pwd
    check(len(domain) < 254 and "." in domain and all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
        for part in domain.split(".")), "Проверьте доменное имя")
    check(str(ipaddress.IPv4Address(ip)) == ip, "Проверьте адрес IPv4")
    for binary in ("nginx", "systemctl", "certbot", "openssl", "curl", "/usr/bin/python3"):
        check(shutil.which(binary), f"На VPS не найден {binary}")
    run("systemctl", "is-active", "--quiet", "nginx")
    check(VHOST.parent.is_dir() and LINK.parent.is_dir(), "Нужна схема nginx sites-enabled")
    config = run("nginx", "-T").decode("utf-8", "replace")
    check(not any(domain in row.split() for row in re.findall(r"\bserver_name\s+([^;]+);", config)),
          "Для этого домена уже настроен nginx. Существующая конфигурация сохранена.")
    check("$instagramolog_origin" not in config, "Имя переменной nginx уже занято")
    match = re.search(r"(?m)^\s*user\s+([\w-]+)(?:\s+([\w-]+))?\s*;", config)
    check(match, "В nginx.conf не удалось определить пользователя nginx")
    gid = grp.getgrnam(match[2]).gr_gid if match[2] else pwd.getpwnam(match[1]).pw_gid
    for path in (APP, CONF, VHOST, LINK, ACME, UNIT):
        check(not os.path.lexists(path), f"{path} уже существует. Перезаписи не будет.")
    check(subprocess.run(["systemctl", "cat", UNIT.name],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode != 0,
          "Служба с таким именем уже установлена")
    for group in (False, True):
        try:
            (grp.getgrnam if group else pwd.getpwnam)("instagramolog")
        except KeyError:
            continue
        raise RuntimeError("Имя системной учётной записи занято")
    actual = Path("/var/lib/private/instagramolog")
    if os.path.lexists(DATA) or os.path.lexists(actual):
        check(DATA.is_symlink() and DATA.resolve() == actual and not actual.is_symlink() and actual.is_dir()
              and not any(actual.iterdir()), "Есть сохранённые данные студии. Установка остановлена.")
    with socket.socket() as server:
        server.bind(("127.0.0.1", PORT))
    print("Проверяю DNS на сервере...", flush=True)
    deadline = time.monotonic() + 120
    while True:
        try:
            addresses = {x[4][0] for x in socket.getaddrinfo(domain, 80, type=socket.SOCK_STREAM)}
        except socket.gaierror:
            addresses = set()
        if addresses == {ip}:
            break
        if addresses or time.monotonic() > deadline:
            raise RuntimeError(f"DNS ещё не готов. Для {domain} ожидается только {ip}, "
                               f"получено {sorted(addresses)}. Повторите запуск после обновления DNS.")
        time.sleep(10)
    return gid


def ask():
    check(sys.stdin.isatty(), "Для скрытого ввода нужен интерактивный терминал")
    print("Логин сайта — insta. Ввод при наборе не отображается.")
    while True:
        password = getpass.getpass("Придумайте отдельный пароль сайта (12–100 символов латиницей, цифрами или знаками): ")
        if not re.fullmatch(r"[!-~]{12,100}", password):
            print("Используйте 12–100 печатных ASCII-символов без пробелов.")
            continue
        if getpass.getpass("Повторите пароль сайта: ") == password:
            break
        print("Пароли не совпадают.")
    while True:
        key = getpass.getpass("Ключ проекта OpenAI для поиска и генерации (Enter — пропустить): ").strip()
        if not key or re.fullmatch(r"sk-[A-Za-z0-9_-]{16,512}", key):
            break
        print("Проверьте формат ключа или нажмите Enter, чтобы пока пропустить.")
    hashed = run("openssl", "passwd", "-6", "-stdin", stdin=password.encode() + b"\n").strip().decode()
    check(hashed.startswith("$6$"), "Не удалось подготовить вход")
    return hashed, base64.b64encode(f"{LOGIN}:{password}".encode()).decode(), key


def get_cert(domain):
    challenge = ACME / ".well-known" / "acme-challenge"
    challenge.mkdir(parents=True)
    nonce = secrets.token_hex(18)
    file = challenge / nonce
    put(file, nonce)
    try:
        check(probe(domain, f"/.well-known/acme-challenge/{nonce}", tls=False) == nonce.encode(),
              "Проверочный файл недоступен через nginx")
    finally:
        file.unlink(missing_ok=True)
    print("Выпускаю сертификат для", domain, flush=True)
    run("certbot", "certonly", "--webroot", "-w", ACME, "--non-interactive",
        "--keep-until-expiring", "--cert-name", domain, "-d", domain,
        "--deploy-hook", "nginx -t && systemctl reload nginx", quiet=False, timeout=240)


def install(domain, ip):
    check(sys.platform == "linux" and os.geteuid() == 0, "Запустите на VPS под root")
    check(sys.version_info >= (3, 10), "Нужен Python 3.10 или новее")
    import fcntl
    lock = os.open("/run/instagramolog-install.lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    os.umask(0o022)
    gid = preflight(domain, ip)
    print("Загружаю проверенную версию", REV[:12], flush=True)
    files = release()
    hashed, auth, key = ask()
    deploy(domain, gid, files, hashed, auth, key)


def deploy(domain, gid, files, hashed, auth, key):
    dirs = []
    linked = started = vhost_created = unit_created = False
    try:
        for path in (CONF, APP, ACME):
            path.mkdir(mode=0o750 if path == CONF else 0o755)
            dirs.append(path)
        os.chown(CONF, 0, gid)
        put(CONF / "htpasswd", f"{LOGIN}:{hashed}\n", 0o640, gid)
        put(CONF / "studio.env", f"OPENAI_API_KEY={key}\n", 0o600)
        for path, content in files.items():
            target = APP / path
            target.parent.mkdir(parents=True, exist_ok=True)
            put(target, content)
        put(APP / "REVISION", REV + "\n")
        put(UNIT, SERVICE)
        unit_created = True
        run("systemctl", "daemon-reload")
        started = True
        run("systemctl", "start", UNIT.name)
        health()
        print("Служба отвечает на локальном порту. Проверяю nginx...", flush=True)
        put(VHOST, virtual_host(domain, False))
        vhost_created = True
        LINK.symlink_to(VHOST)
        linked = True
        nginx_reload()
        get_cert(domain)
        put(VHOST, virtual_host(domain, True))
        nginx_reload()
        print("Проверяю HTTPS, вход, сохранение и перезапуск...", flush=True)
        verify(domain, auth, bool(key))
        run("systemctl", "enable", UNIT.name)
        run("systemctl", "is-active", "--quiet", UNIT.name)
    except BaseException:
        print("Откатываю созданную конфигурацию. Данные и сертификаты сохраняются.", flush=True)
        if linked and LINK.is_symlink() and LINK.readlink() == VHOST:
            LINK.unlink()
            nginx_reload()
        if vhost_created:
            VHOST.unlink(missing_ok=True)
        if started:
            run("systemctl", "disable", "--now", UNIT.name)
        if unit_created:
            UNIT.unlink(missing_ok=True)
            run("systemctl", "daemon-reload")
        for path in reversed(dirs):
            shutil.rmtree(path)
        raise
    print(f"\nГотово. Откройте https://{domain}/")
    print("Логин:", LOGIN, "· Версия:", REV[:12])
    print("OpenAI:", "ключ настроен, платных запросов не было" if key else "без ключа, доступен открытый поиск")


if __name__ == "__main__":
    try:
        check(len(sys.argv) == 3, "Запуск: python3 -I install.py ДОМЕН IPv4")
        install(sys.argv[1], sys.argv[2])
    except KeyboardInterrupt:
        sys.exit("Установка прервана")
    except (OSError, KeyError, RuntimeError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
        sys.exit(f"Стоп. {exc}")
