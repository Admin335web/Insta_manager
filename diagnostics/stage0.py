"""Инстаграмолог. Этап 0. Только чтение, Python 3.10+ без пакетов."""
from __future__ import annotations

import argparse
import csv
from collections import Counter
import datetime as dt
import getpass
import html
import http.client
import json
import os
from pathlib import Path
import re
import socket
import ssl
import sys
import time
from urllib.parse import urlencode, urlsplit
import warnings

ROOT = Path(__file__).resolve().parent
UTC = dt.timezone.utc
HOST = "graph.facebook.com"
NAMES = re.compile(r"[a-z0-9_][a-z0-9_.]{0,29}")
METRICS = ("view_count", "like_count", "comments_count", "media_url")
SCOPES = ("instagram_basic", "instagram_manage_insights", "pages_read_engagement",
          "pages_show_list", "ads_read", "ads_management")
CORE = ("id", "timestamp", "media_product_type", "media_type", "permalink")
MAX_READ = 4_000_000


def load_accounts(file):
    rows = []
    seen = set()
    with Path(file).open(encoding="utf-8-sig", newline="") as src:
        for i, row in enumerate(csv.DictReader(src, delimiter=";"), 2):
            name = (row.get("username") or "").strip().removeprefix("@").lower()
            topic = (row.get("topic") or "").strip()
            if (not NAMES.fullmatch(name) or name in seen or ".." in name or name.endswith(".")
                    or not 1 <= len(topic) <= 90 or not topic[0].isalnum()):
                raise ValueError(f"Строка {i} в CSV. Проверьте тему, имя и повторы.")
            seen.add(name)
            rows.append((topic, name))
    if not rows or len(rows) > 100:
        raise ValueError("В списке должно быть от 1 до 100 строк данных.")
    return rows


def request(host, path, query, token=""):
    """Never follow a redirect, never save a response body or put tokens in URLs."""
    if host != HOST or not path.startswith("/"):
        raise ValueError("Неизвестный адрес.")
    headers = {"Accept": "application/json", "User-Agent": "Instagramolog-stage0/1"}
    if token:
        headers["Authorization"] = "Bearer " + token
    conn = http.client.HTTPSConnection(host, timeout=9, context=ssl.create_default_context())
    try:
        conn.request("GET", path + ("?" + urlencode(query) if query else ""), headers=headers)
        response = conn.getresponse()
        raw = response.read(MAX_READ + 1)
        try:
            data = json.loads(raw) if len(raw) <= MAX_READ else None
        except (ValueError, UnicodeError):
            data = None
        allowed = ("x-app-usage", "x-page-usage", "x-business-use-case-usage")
        usage = {k: response.getheader(k) for k in allowed if response.getheader(k)}
        return response.status, data if isinstance(data, dict) else None, usage, ""
    except socket.gaierror:
        msg = "DNS не разрешил имя"
    except ssl.SSLError:
        msg = "ошибка TLS"
    except TimeoutError:
        msg = "тайм-аут"
    except (OSError, http.client.HTTPException, UnicodeError, ValueError):
        msg = "сбой соединения или неверный заголовок"
    finally:
        conn.close()
    return 0, None, {}, msg


def connectivity(host, path, key="", transport=request):
    status, data, _, err = transport(host, path, {}, key)
    if err:
        return err
    if data is None:
        return f"HTTP {status}, ответ API не подтверждён"
    if 300 <= status < 400:
        return f"HTTP {status}, перенаправление не выполнено"
    if status in (400, 401, 403) and "error" in data and not key:
        return f"HTTP {status}, получен ответ об ошибке без ключа. Доступ с ключом не проверен"
    return f"HTTP {status}, JSON. Доступ к данным не подтверждён"


def peaks(headers):
    result = {}
    def walk(v, name):
        if isinstance(v, list):
            for val in v:
                walk(val, name)
        elif isinstance(v, dict):
            for k, val in v.items():
                if k in ("call_count", "total_time", "total_cputime") and type(val) in (float, int):
                    field = name + "/" + k
                    result[field] = max(result.get(field, 0), val)
                elif isinstance(val, (dict, list)):
                    walk(val, name)
    for name, value in headers.items():
        try:
            walk(json.loads(value), name)
        except (ValueError, TypeError):
            pass
    return result


class Graph:
    def __init__(self, token, version, transport=request, cap=150):
        self.token, self.version, self.transport, self.cap = token, version, transport, cap
        self.calls = 0
        self.stop = ""
        self.log = []
        self.network_errors = 0

    def get(self, path, label, **query):
        if self.calls >= self.cap and not self.stop:
            self.stop = "лимит запросов запуска"
        if self.stop:
            return {}, self.stop, 0
        self.calls += 1
        status, data, headers, message = self.transport(HOST, f"/{self.version}/{path}", query, self.token)
        usage = peaks(headers)
        e = (data or {}).get("error") or {}
        if not isinstance(e, dict):
            e = {}
        code = e.get("code") if type(e.get("code")) is int else 0
        sub = e.get("error_subcode") if type(e.get("error_subcode")) is int else 0
        if not message and (not 200 <= status < 300 or e or data is None):
            message = f"HTTP {status}" + (f", Meta {code}" if code else "")
            if sub:
                message += f" / {sub}"
            if data is None:
                message += " без JSON"
        self.log.append(dict(operation=label, http=status, error=message, usage=usage))
        self.network_errors = self.network_errors + 1 if not status or status >= 500 else 0
        if status == 429 or code in (4, 17, 32, 613, 80004, 80006) or max(usage.values(), default=0) >= 85:
            self.stop = "ограничение API или занято от 85% квоты"
        elif code == 190 or status == 401:
            self.stop = "проверьте срок действия и тип токена"
        elif self.network_errors >= 2:
            self.stop = "две сетевые ошибки подряд"
        elif 300 <= status < 400 or (data is None and status and status < 500):
            self.stop = "неожиданный ответ, проверьте сеть"
        return (data or {}) if not message else {}, message, code


def check_permissions(g):
    data, error, _ = g.get("me/permissions", "permissions", limit=100)
    if error or not isinstance(data.get("data"), list):
        return error or "права не прочитаны"
    granted = {r.get("permission") for r in data["data"] if isinstance(r, dict) and r.get("status") == "granted"}
    return ", ".join(p for p in SCOPES if p in granted) or "целевые разрешения не найдены"


def find_account(g, explicit="", interactive=False):
    if explicit and not re.fullmatch(r"[0-9]{5,30}", explicit):
        return "", "Нужен цифровой ID своего Instagram, а не имя или ID страницы Facebook."
    if explicit:
        return explicit, "ID указан вручную"
    profiles = {}
    query = dict(fields="instagram_business_account{id,username}", limit=100)
    for _ in range(5):
        d, error, _ = g.get("me/accounts", "accounts", **query)
        if error:
            return "", error + ". Проверьте pages_show_list или задайте IG_USER_ID."
        for page in d.get("data", []):
            profile = page.get("instagram_business_account") or {}
            key = str(profile.get("id", ""))
            if re.fullmatch(r"[0-9]{5,30}", key):
                name = str(profile.get("username", ""))
                profiles[key] = name if NAMES.fullmatch(name.lower()) else "без имени"
        paging = d.get("paging") or {}
        cursor = (paging.get("cursors") or {}).get("after")
        if not paging.get("next"):
            break
        if not cursor:
            return "", "Список неполный. Укажите IG_USER_ID."
        query["after"] = cursor
    else:
        return "", "Список слишком длинный. Укажите IG_USER_ID."
    if len(profiles) == 1:
        return next(iter(profiles)), "один профиль найден автоматически"
    if len(profiles) > 1 and interactive:
        for i, (num, name) in enumerate(profiles.items(), 1):
            print(f"{i}. @{name}   …{num[-4:]}")
        answer = input("Номер своего профиля (Enter, чтобы остановиться) > ").strip()
        if answer.isdigit() and 1 <= int(answer) <= len(profiles):
            return list(profiles)[int(answer)-1], "выбран из списка"
    if profiles:
        return "", "Несколько профилей. Задайте IG_USER_ID."
    return "", "Привязанный профиль не найден. Проверьте страницу Facebook и pages_show_list."


def age_days(stamp, now):
    if not isinstance(stamp, str):
        return None
    try:
        date = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if date.tzinfo is None or date > now:
            return None
        return (now - date).total_seconds() / 86400
    except (ValueError, TypeError, OverflowError):
        return None


def is_reel(row):
    product = row.get("media_product_type")
    if product:
        return product == "REELS"
    try:
        u = urlsplit(row.get("permalink") or "")
        return u.hostname in ("www.instagram.com", "instagram.com") and u.path.startswith("/reel/")
    except (ValueError, TypeError):
        return False


def available(row, key):
    value = row.get(key)
    if key == "media_url":
        return isinstance(value, str) and value.startswith("https://")
    return type(value) is int and value >= 0


def summarize(rows, now):
    reels = [r for r in rows if is_reel(r)]
    totals = {k: sum(available(r, k) for r in reels) for k in METRICS}
    totals.update(posts=len(rows), reels=len(reels), older=0, unknown_age=0,
                  window=0, usable=0, together=0, unidentified_video=0)
    for r in rows:
        if r.get("media_type") == "VIDEO" and not r.get("media_product_type") and not is_reel(r):
            totals["unidentified_video"] += 1
    for r in reels:
        days = age_days(r.get("timestamp"), now)
        if days is None:
            totals["unknown_age"] += 1
        elif days > 7:
            totals["older"] += 1
        if days is not None and 7 <= days <= 120:
            totals["window"] += 1
            if available(r, "view_count"):
                totals["usable"] += 1
        if all(available(r, field) for field in METRICS[:3]):
            totals["together"] += 1
    return totals


def scan(g, uid, topic, name, now, max_pages, *, on_reel=None):
    if not NAMES.fullmatch(name) or ".." in name or name.endswith("."):
        raise ValueError("Недопустимое имя профиля.")
    metrics = METRICS if on_reel is None else METRICS[:3]
    marker = len(g.log)
    row = dict(topic=topic, username=name, bd=None, coverage="нет замера", pages=0,
               error="", requests=0, peak=None, counts=None)
    if not uid or g.stop:
        row["error"] = g.stop or "нет доступа"
        return row
    def ask(fields, after=""):
        edge = "media.limit(25)" + (f".after({after})" if after else "")
        select = "id" + ("," + edge + "{" + ",".join(fields) + "}" if fields else "")
        return g.get(uid, name, fields=f"business_discovery.username({name}){{{select}}}")
    collected, cursors = {}, set()
    after, fields = "", list(CORE + metrics)
    problems = []
    for _ in range(max_pages):
        data, err, code = ask(fields, after)
        if err and not after and code in (10, 100, 200) and not g.stop:
            # Distinguish an unavailable account from an unavailable field.
            orig = err
            basic, fail, _ = ask([])
            if not (basic.get("business_discovery") or {}).get("id"):
                row["bd"] = False
                problems.append(fail or orig)
                break
            row["bd"] = True
            fields = list(CORE)
            data, err, _ = ask(fields)
            if err:
                fields.remove("media_product_type")
                data, err, _ = ask(fields)
                problems.append("тип по ссылке")
            if not err:
                for k in metrics:
                    if g.stop:
                        break
                    test, issue, _ = ask(fields+[k])
                    if issue or not (test.get("business_discovery") or {}).get("media"):
                        problems.append(k + " " + (issue or "не подтверждено"))
                    else:
                        fields.append(k)
                        data = test
        bd = data.get("business_discovery") or {}
        if not bd:
            if row["bd"] is None:
                row["bd"] = False
            problems.append(err or "нет business_discovery")
            break
        row["bd"] = True
        media = bd.get("media") or {}
        if not isinstance(media.get("data"), list):
            problems.append("нет списка публикаций")
            break
        row["pages"] += 1
        for item in media["data"]:
            if isinstance(item, dict) and item.get("id"):
                collected[str(item["id"])] = item
            else:
                problems.append("объект без ID")
        paging = media.get("paging") or {}
        cursor = (paging.get("cursors") or {}).get("after")
        row["coverage"] = "часть"
        if not media["data"] or (not cursor and not paging.get("next")):
            row["coverage"] = "конец выдачи"
            break
        if not isinstance(cursor, str) or not re.fullmatch(r"[A-Za-z0-9_.=+/\-:]{1,2048}", cursor) or cursor in cursors:
            problems.append("неподходящий или повторный курсор")
            break
        if g.stop:
            problems.append(g.stop)
            break
        cursors.add(cursor)
        after = cursor
    if row["pages"]:
        row["counts"] = summarize(list(collected.values()), now)
        if on_reel:
            for publication in collected.values():
                if is_reel(publication):
                    on_reel(publication)
    row["error"] = " · ".join(dict.fromkeys(problems))
    row["requests"] = len(g.log) - marker
    row["peak"] = max((x for entry in g.log[marker:] for x in entry["usage"].values()), default=None)
    return row


def check_tag(g, uid, tag):
    if not tag:
        return "Выключено. Для проверки выберите один тег."
    if not uid or g.stop:
        return "Нет доступа или проверка остановлена"
    def remaining():
        d, err, _ = g.get(uid + "/recently_searched_hashtags", "tags.used", fields="id", limit=30)
        if err or not isinstance(d.get("data"), list) or (d.get("paging") or {}).get("next"):
            return "неизвестно"
        return str(max(0, 30 - len({str(t["id"]) for t in d["data"] if t.get("id")})))
    before = remaining()
    if before == "0":
        return "Свободных тегов нет. Поиск пропущен."
    data, error, _ = g.get("ig_hashtag_search", "tags.lookup", user_id=uid, q=tag)
    recs = data.get("data") or []
    hid = str(recs[0].get("id", "")) if recs else ""
    if not hid.isdigit():
        status = error or "ID не найден"
    else:
        d, err, _ = g.get(hid+"/recent_media", "tags.recent", user_id=uid, fields="id", limit=10)
        status = "ID найден. " + (err or (f"Постов в ответе: {len(d['data'])}" if isinstance(d.get("data"), list) else "нет data"))
    return f"#{tag} · {status}. Остаток до и после: {before} / {remaining()} из 30."


def verdict(rows, level, stopped):
    measured = [r for r in rows if r["bd"] is not None]
    passed = [r for r in measured if r["bd"]]
    history = [r for r in passed if (r["counts"] or {}).get("usable", 0) >= 11]
    topics = {r["topic"] for r in rows}
    notes = []
    if not measured:
        return "Решение отложено. Нет измерений Business Discovery. Данные не заменены нулями."
    if level == "standard" and passed:
        notes.append("При указанном вами Standard получены ответы для части выборки. Это не гарантирует доступ после изменения ролей или режима приложения.")
    elif passed:
        notes.append("Доступ подтверждён только в текущей конфигурации. Достаточность Standard отдельно не доказана.")
    else:
        notes.append("Проверьте связку страницы, роли, токен, разрешения и режим приложения. Отказ сам по себе не доказывает необходимость App Review.")
    if stopped or len(measured) != len(rows) or len(measured) < 20 or len(topics) < 3:
        notes.append("Выборка неполна. Повторить проверку до выбора источника.")
    elif len(history) >= 10 and {r["topic"] for r in history} == topics:
        notes.append("Предварительно использовать официальный API для поиска по просмотрам. Отдельно оценить покрытие видео и реакций.")
    elif not history:
        notes.append("Пока оставить ручной ввод. Проверить глубину страниц и причины пропусков. При подтверждённом дефиците сравнить лицензированного поставщика.")
    else:
        notes.append("Сохранить официальный API для доступных профилей. Для пробелов проверить другой список и глубину, затем оценить поставщика. Покупка не выполняется.")
    return " ".join(notes)


def make_html(report):
    esc = lambda s: html.escape(str(s)) if s is not None else "—"
    def table(headers, records):
        return ("<div class=scroll><table><thead><tr>" +
                "".join("<th>"+esc(s)+"</th>" for s in headers) +
                "</tr></thead><tbody>" + "".join("<tr>"+"".join("<td>"+esc(s)+"</td>" for s in r)+"</tr>" for r in records)
                + "</tbody></table></div>")
    rows = report["accounts"]
    samples = [r for r in rows if r["counts"] is not None]
    result = """<!DOCTYPE html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Инстаграмолог · Проверка доступа</title>
<style>body{background:#101820;color:#f4f7f9;font:16px/1.53 Segoe UI,Arial,sans-serif;max-width:1230px;padding:3vw;margin:auto}h1{font-size:clamp(28px,4vw,47px);letter-spacing:-.03em;line-height:1.13;margin:14px 0}h2{font-size:22px;margin-top:30px}
b,small,h2{color:#93e5c4}small{font-weight:bold;letter-spacing:.08em}p{max-width:990px}aside{background:#1c3135;border-left:4px solid #93e5c4;padding:16px 21px;margin:22px 0}.scroll{overflow:auto}table{border-collapse:collapse;min-width:100%;font-size:14px}td,th{padding:10px;border-bottom:1px solid #35454f;text-align:left}th{background:#233440;color:#cff5e4}tr:nth-child(even){background:#15232f}td:nth-child(1){white-space:nowrap}section{display:flex;flex-wrap:wrap;gap:14px;margin:20px 0}section div{background:#1b2a36;min-width:140px;padding:12px 19px;border-radius:7px;flex:1}strong{font-size:28px;display:block}footer{margin-top:24px;color:#b9c9cf}@media print{body,b,h2,aside,small,footer,th,td{color:black;background:white}section div{background:#eee}.scroll{overflow:visible}td,th{font-size:8pt;padding:2px}tr{break-inside:avoid}@page{size:landscape}}</style>
<small>ИНСТАГРАМОЛОГ &nbsp; / &nbsp; ЭТАП 0</small><h1>Проверка доступа</h1>"""
    result += "<p>" + esc(report["date"] + " · " + report["mode"] + " · " + report["version"]) + "</p>"
    cards = [(len(rows), "кандидатов"),(len({r["topic"] for r in rows}), "тем"),
             (sum(r["bd"] is not None for r in rows), "проверено через Meta"),
             (sum(r["counts"]["reels"] for r in samples) if samples else None,"Reels в ответах")]
    result += "<section>"+"".join("<div><strong>"+esc(num)+"</strong>"+title+"</div>" for num,title in cards)+"</section>"
    result += "<aside>"+esc(report["decision"])+"</aside>"
    result += table(["Проверка", "Результат"],report["checks"].items())
    result += "<h2>Покрытие по темам</h2>"
    groups=[]
    for topic in dict.fromkeys(r["topic"] for r in rows):
        a=[r for r in rows if r["topic"]==topic]
        m=[r for r in a if r["bd"] is not None]
        c=[r["counts"] for r in a if r["counts"] is not None]
        groups.append([topic,len(a),len(m),sum(r["bd"] is True for r in m) if m else None,
            sum(x["usable"]>=11 for x in c) if c else None,sum(x["together"] for x in c) if c else None])
    result+=table(["Тема","В списке","Попытки BD","Ответ BD","Авторы с 11+","Reels с тремя метриками"],groups)
    result+="<p>Для сравнения из архива нужны минимум 11 разных Reels возрастом 7–120 дней с доступными просмотрами, включая оцениваемый ролик. Это предварительная проверка объёма. Нулевую медиану использовать нельзя.</p>"
    result+="<h2>Аккаунты и наличие полей</h2><p>Числа под названиями полей показывают, у скольких Reels они доступны. Нулевой счётчик считается доступным. Прочерк означает отсутствие замера. Наличие ссылки на видео не гарантирует права или возможность скачать файл.</p>"
    entries=[]
    for row in rows:
        counts=row["counts"] or {}
        entries.append(["@"+row["username"],row["topic"],{True:"да",False:"нет",None:None}[row["bd"]],
                       *(counts.get(k) for k in ("reels","older","usable",*METRICS)),
                       row["requests"],row["peak"],row["coverage"],row["error"]])
    result+=table(["Профиль","Тема","BD","Reels",">7 дн.","7–120 с V","V","Лайки","Комм.","URL","GET","Пик, %","Охват выгрузки","Примечание"],entries)
    result+="<p>BD — Business Discovery. V — просмотры. Пик — максимальная загрузка из доступных заголовков Meta, а не цена запроса. Для неполных страниц указана нижняя граница. В JSON есть детализация по страницам, ошибкам и неизвестным датам.</p>"
    result+="<h2>Как читать результат</h2><p>Один успешный ответ не подтверждает доступ на всех аккаунтах. В отчёте уровень доступа указан со слов владельца. Для оценки Standard используйте профиль с ролью в приложении и внешние профили без роли. Хештеги проверяются отдельно.</p>"
    result+="<footer>Только чтение. Ролики, токены, временные ссылки, исходные ответы и данные своего профиля не сохраняются. Смета и порядок запуска — в инструкции к комплекту.</footer></html>"
    return result


def run(args, transport=request, now=None):
    rows = load_accounts(args.accounts)
    now = now or dt.datetime.now(UTC)
    checks = {}
    if not re.fullmatch(r"v[0-9]{1,3}\.[0-9]{1,2}", args.version):
        raise ValueError("Укажите версию в формате v27.0.")
    token, uid, tag = "", "", ""
    if args.live:
        token = os.environ.get("META_ACCESS_TOKEN","").strip()
        level = args.level
        tag = (args.hashtag or "").strip().lstrip("#")
        if args.interactive:
            if not token:
                if not sys.stdin.isatty():
                    raise ValueError("Для скрытого ввода откройте обычное окно терминала.")
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    token = getpass.getpass("Временный Facebook User Access Token (ввод скрыт) > ").strip()
            if token:
                choice = input("Уровень вашего приложения 1 Standard, 2 Advanced, Enter неизвестно > ").strip()
                level = {"1":"standard", "2":"advanced"}.get(choice, "unknown")
                tag = input("Один хештег без # (занимает слот на 7 дней, Enter пропустить) > ").strip().lstrip("#")
        if not token or not token.isascii() or any(not 33<=ord(c)<=126 for c in token):
            raise ValueError("Нужен корректный META_ACCESS_TOKEN для режима Meta.")
        if tag and not re.fullmatch(r"\w{1,80}",tag):
            raise ValueError("Введите один хештег без пробелов.")
    else:
        level = "unknown"
        if args.hashtag or args.interactive:
            raise ValueError("Для параметров Meta нужен режим --live.")
    if args.offline:
        checks["Meta"] = "Офлайн. Сетевые запросы выключены"
    else:
        checks["graph.facebook.com"] = connectivity(HOST, "/"+args.version+"/me", transport=transport)
    checks["Сервер"] = "Проверка относится только к компьютеру, где запущен тест."
    g = Graph(token, args.version, transport, args.cap)
    if token:
        checks["Права токена"] = check_permissions(g)
        uid, msg = find_account(g, os.environ.get("IG_USER_ID","").strip(), args.interactive)
        checks["Свой профиль"] = msg
    else:
        checks["Свой профиль"] = "Режим без токена. Подключение профиля не запрашивалось."
    checks["Уровень приложения"] = level
    checks["Хештеги"] = check_tag(g, uid, tag)
    result = []
    for i, (topic, name) in enumerate(rows,1):
        if uid and not g.stop:
            print(f"{i}/{len(rows)}  @{name}", flush=True)
            if i>1 and transport is request:
                time.sleep(.25)
        result.append(scan(g, uid, topic, name, now, args.pages))
        if not token:
            result[-1]["error"]="без авторизации"
    checks["Запросы к Graph с авторизацией"] = str(g.calls) + " из " + str(g.cap) + " разрешённых на один запуск"
    if g.stop:
        checks["Остановка"] = g.stop
    report = dict(date=now.strftime("%Y-%m-%d %H:%M UTC"), mode="Проверка Meta" if token else "Локальная диагностика",
                  version=args.version, checks=checks, accounts=result, log=g.log, decision=verdict(result,level,g.stop))
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--offline",action="store_true",help="Только проверка CSV")
    mode.add_argument("--live",action="store_true",help="Запросить Meta с токеном из META_ACCESS_TOKEN")
    p.add_argument("--interactive",action="store_true",help="Скрытый ввод и выбор своего профиля")
    p.add_argument("--accounts",type=Path,default=ROOT/"accounts.csv")
    p.add_argument("--out",type=Path,default=ROOT/"reports")
    p.add_argument("--level",choices=["unknown","standard","advanced"],default="unknown")
    p.add_argument("--hashtag")
    p.add_argument("--version",default="v27.0")
    p.add_argument("--pages",type=int,choices=range(1,11),default=4,metavar="1..10")
    p.add_argument("--cap",type=int,choices=range(1,301),default=150,metavar="1..300")
    p.add_argument("--open",action="store_true",help="Открыть готовый локальный отчёт")
    args=p.parse_args()
    report=run(args)
    args.out.mkdir(exist_ok=True,parents=True)
    name=dt.datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f") + ("-meta" if args.live else "-local")
    path=args.out/(name+".html")
    html_text=make_html(report)
    json_text=json.dumps(report,ensure_ascii=False,indent=2)
    for var in ("META_ACCESS_TOKEN",):
        val=os.environ.get(var,"").strip()
        if len(val)>12 and (val in html_text or val in json_text):
            raise ValueError("Запись остановлена. В выводе обнаружен секрет.")
    path.write_text(html_text,encoding="utf-8")
    path.with_suffix(".json").write_text(json_text,encoding="utf-8")
    print(report["decision"])
    print("Отчёт",path)
    if args.open:
        import webbrowser
        webbrowser.open(path.resolve().as_uri())
    if args.live and not any(r["bd"] for r in report["accounts"]):
        return 2
    return 0


if __name__=="__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and not stream.isatty():
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main())
    except (KeyboardInterrupt,EOFError,getpass.GetPassWarning):
        sys.exit("Ввод отменён или скрытый ввод недоступен.")
    except ValueError as exc:
        sys.exit(str(exc) if type(exc) is ValueError else "Проверьте формат CSV и кодировку UTF-8.")
    except OSError:
        sys.exit("Проверьте доступ к accounts.csv и право записи в папку reports.")
