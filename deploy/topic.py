"""Upgrade an existing Instagramolog portal without touching its state or credentials."""
from hashlib import sha256
import http.client
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from zipfile import ZipFile

APP = Path('/opt/instagramolog')
BASE = '0cfd7ba086938bc49f4748c12b71a5cd32d7e178'
SERVICE = 'instagramolog.service'
URL = 'https://codeload.github.com/Admin335web/Insta_manager/zip/'
# Only the listed runtime files are installed. Both the old and new bytes must match.
FILES = {
    "discovery.py": [
        "3ad4ef3f242fd888105c530b4eaaf1c88f69d4c625b965e32b50a6e072d4f539",
        "33a00b2ab64f333dcb2eafbb46a8dbbcb74027d949cdd761f94abbc1b1510dcb"
    ],
    "projects.py": [
        "e430a4b3cd6b55d6725af5d575338deadfce8494e99c55fb668df80e063ba0c7",
        "f555094a10f4b3f91b926af5ab0fff33d948d6587d0d83bbf50f297337b35d2f"
    ],
    "storyboards.py": [
        "82ceb5b5ffddd1a7028d6ff1c496bcd00c21042b9bad2ad1da00399765a30052",
        "63e7a29ba3c9605d13500d3a2fc4b6b3d4baf27a6955e2ca21b3457cbf58b728"
    ],
    "studio.py": [
        "43b8ec0503a901d29678a994bec9d3759298fe6611bd08946d157631861db7bc",
        "4bf3b12d0caf3632c22e48d3f041d894b1c7f8fe6ab16a59aa94eb81a8b091de"
    ],
    "video_search.py": [
        "ba5980e661fc805d5e4e4a0e745f606776634bb30fe3a3c8f56d7e88d767e114",
        "95046b85653e3e88c4e7663a678e211b11e87c02b35be8311e87b377bbff7734"
    ],
    "workbench.py": [
        "509298d8d084fbccd1ad6674f6f5d2fca0163099066be185fee6db299b3d13dc",
        "d347818d26e2f3cf166f8f95e73187889f8012fb5c13c386a54aa98344481437"
    ],
    "web/app.js": [
        "d9310bcd01cfa5dd2d27b70284a6e406746a0a58cc1c30f3ca0e56ae1f074fe8",
        "cd42e416529451a9ac6564d8ed12946354984fc2eb5b204b140d2cd49492c648"
    ],
    "web/discover.js": [
        "b8338a8a4cb1b5df9db439bd75ccd1f09a9ba7adadbce44c44bef4ccb5fbd43b",
        "d19fcfe1dbcaae22d6bf78d8ea2458123c8267e626325702d1286a3102b577b1"
    ],
    "web/feed.js": [
        "fe3f4f5d8866adab48fecf66c1f5b7fe653c86acbc35601f698c9320ee3a254f",
        "42660844e70c65c705b390789cb83389f82cebdf5a2c1130de382ad349d33aab"
    ],
    "web/ideas.js": [
        "f67f419bd1847b5a04d0b8167064173390c801e5d4b168c3b2eaaad54f25ba3a",
        "a467ad6ee69c3e68fdc21906389577704f3a0a49d2b12c4af5b0ab009b85ff3f"
    ],
    "web/research.js": [
        "ba071119e4dc328878d88d251c194c60a000c180c634b10e53a27fe44d1a3fda",
        "7b4cbf580688eb4c197e37d7375e6ee5f0be02f2d31faf622a6808ae4106fd5c"
    ],
    "web/storyboard.js": [
        "1874d171fc2ba5dabf44fea89b9093f9e5769efe92fda87fe0476b1d5d0a9ec7",
        "d3bc4f5f176ed2d40a1aaa20cd125649ad78273643c0040d2c7144dea9e225cf"
    ],
    "web/studio.css": [
        "7b6b91f9c77c89a738193805c3b0901bbfb7d04e70df9d283ef66e740f1d6154",
        "daff2f80b0c8b38112ac49dac919375b042bc534f6242a5bd5b4f09d22b5004f"
    ]
}


def check(value, message):
    if not value:
        raise RuntimeError(message)


def fetch(revision):
    with urllib.request.urlopen(URL + revision, timeout=45) as response:
        raw = response.read(9_000_001)
    check(len(raw) <= 9_000_000, 'Превышен размер пакета')
    new = {}
    with ZipFile(io.BytesIO(raw)) as archive:
        for name, (_, digest) in FILES.items():
            info = archive.getinfo(f'Insta_manager-{revision}/{name}')
            check(info.file_size < 1_000_000, 'Некорректный размер файла')
            blob = archive.read(info)
            check(sha256(blob).hexdigest() == digest, 'Не совпала сумма файла ' + name)
            if name.endswith('.py'):
                compile(blob, name, 'exec')
            new[name] = blob
    return new


def atomic(path, blob):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(blob)
            f.flush()
            os.fchmod(f.fileno(), 0o644)
            os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def service(action):
    subprocess.run(['systemctl', action, SERVICE], check=True, timeout=100)


def get(path):
    conn = http.client.HTTPConnection('127.0.0.1', 18744, timeout=3)
    try:
        conn.request('GET',path)
        res = conn.getresponse()
        return res.status, res.getheader('X-Studio-Version'), res.read(120000)
    finally:
        conn.close()


def probe(current):
    for _ in range(30):
        try:
            status, version, body = get('/')
            if status == 200 and b'id="sign-in"' in body and (not current or version == 'topics-2'):
                break
        except (OSError, http.client.HTTPException):
            pass
        time.sleep(.5)
    else:
        raise RuntimeError('Не удалось проверить страницу входа')
    for route in ('/data','/web/research.js','/health'):
        check(get(route)[0] == 401, 'Проверка доступа не пройдена для ' + route)
    check(get('/portal/login.js')[0] == 200, 'Не загружается форма входа')


def upgrade(revision):
    import fcntl
    check(os.geteuid() == 0 and re.fullmatch('[a-f0-9]{40}', revision), 'Нужны root и версия пакета')
    lock = os.open('/run/instagramolog-install.lock',os.O_CREAT|os.O_WRONLY|os.O_NOFOLLOW,0o600)
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    check(APP.is_dir() and APP.resolve() == APP, 'Студия не найдена')
    old = {}
    for name in [*FILES,'REVISION']:
        path = APP / name
        check(path.is_file() and path.resolve()==path and path.stat().st_uid==0,
              'Проверьте локальный файл ' + name)
        old[name] = path.read_bytes()
    installed = old['REVISION'].decode().strip()
    check(installed in (BASE,revision), 'Другая версия студии. Ничего не изменено.')
    for name, pair in FILES.items():
        check(sha256(old[name]).hexdigest() == pair[int(installed == revision)],
              'Локальные изменения в ' + name + '. Файлы не заменены.')
    probe(installed == revision)
    if installed == revision:
        print('Поиск по теме уже установлен.')
        return
    print('Скачиваю и проверяю обновление...',flush=True)
    new = fetch(revision)
    new['REVISION'] = (revision + '\n').encode()
    backup = Path(tempfile.mkdtemp(prefix='instagramolog-topic-', dir='/root'))
    for name, blob in old.items():
        out = backup/name
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_bytes(blob)
    print('Резервная копия программы:',backup,flush=True)
    try:
        service('stop')
        for name, blob in new.items():
            atomic(APP/name,blob)
        service('start')
        probe(True)
    except BaseException:
        print('Восстанавливаю предыдущую версию...',flush=True)
        for name, blob in old.items():
            atomic(APP/name,blob)
        service('restart')
        probe(False)
        raise
    print('Готово. Обновите страницу https://insta.deck-wood.ru/ и откройте «Поиск по теме».')


if __name__ == '__main__':
    try:
        upgrade(sys.argv[1])
    except Exception as exc:
        sys.exit('Не удалось обновить студию. ' + str(exc)[:240])

