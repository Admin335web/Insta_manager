"""Правила проекта. Замеры отделены от стартовых примеров."""
import datetime as dt
import json
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

from diagnostics.stage0 import NAMES
from sources import clean, instagram_url, iso, item, now, number, object_url

BASE = Path(__file__).resolve().parent
HOUR = 3600000
SITES = {"instagram.com": "Instagram", "youtube.com": "YouTube",
         "youtu.be": "YouTube", "tiktok.com": "TikTok", "vimeo.com": "Vimeo",
         "vk.com": "VK", "dailymotion.com": "Dailymotion"}


def initial():
    # Один каталог для локального сервера и открытия с диска.
    src = (BASE / "web/examples.js").read_text("utf-8").strip()
    projects = json.loads(src.removeprefix("const PROJECTS = ").removesuffix(";"))
    return {"projects": projects, "selected": projects[0]["id"]}


def get_project(state, pid):
    for project in state["projects"]:
        if project["id"] == pid:
            return project
    raise ValueError("Проект не найден.")


def configure(project, values):
    for key in ("name", "topic", "market", "query", "filming"):
        if key in values:
            v = str(values[key]).strip()[:180 if key == "filming" else 90]
            if not v and key in ("name", "topic", "query"):
                raise ValueError("Заполните название, тему и поисковую фразу.")
            project[key] = v
    for key in ("translate", "auto"):
        if key in values:
            project[key] = bool(values[key])
    for key, limit in (("handles", 20), ("feeds", 8)):
        if key not in values:
            continue
        rows = [x for x in re.split(r"[\s,]+", values[key]) if x]
        if key == "handles":
            rows = [x.lower().removeprefix("@") for x in rows]
            if any(not NAMES.fullmatch(x) or ".." in x or x.endswith(".") for x in rows):
                raise ValueError("Проверьте имена Instagram.")
        elif any(not re.fullmatch(r"UC[a-zA-Z0-9_-]{22}", x) for x in rows):
            raise ValueError("Проверьте ID каналов YouTube.")
        project[key] = list(dict.fromkeys(rows))
        if len(project[key]) > limit:
            raise ValueError(f"В списке допустимо до {limit} записей.")
    views = number(values.get("minViews", project.get("minViews", 3000)))
    ratio = float(values.get("minRatio", project.get("minRatio", 2)))
    interval = number(values.get("interval", project.get("interval", 6)))
    if not views or not 1 <= ratio <= 100 or interval not in (6, 12, 24):
        raise ValueError("Проверьте пороги и интервал.")
    project.update(minViews=views, minRatio=ratio, interval=interval)


def manual(project, values):
    url = object_url(str(values.get("url", "")).strip())
    parts = urlsplit(url)
    host = parts.hostname or ""
    site = next((v for k, v in SITES.items() if host == k or host.endswith("." + k)), "")
    if not site:
        raise ValueError("Нужна HTTPS-ссылка на поддерживаемую площадку.")
    if site == "Instagram":
        url = instagram_url(url)
    elif site == "YouTube":
        video_id = parse_qs(parts.query).get("v", [parts.path.rstrip("/").split("/")[-1]])[0]
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            raise ValueError("Укажите ссылку на видео YouTube.")
        url = "https://www.youtube.com/watch?v=" + video_id
    date = values.get("date") or None
    if date and (iso(date) != date or date > dt.date.today().isoformat()):
        raise ValueError("Нужна дата публикации в формате ГГГГ-ММ-ДД, не позже сегодня.")
    counts = [values.get(k) for k in ("views", "likes", "comments")]
    if any(x not in ("", None) and number(x) is None for x in counts):
        raise ValueError("Счётчик должен быть целым неотрицательным числом или пустым.")
    video = item(site, url, values.get("title") or project["topic"],
                 values.get("author"), date, *counts)
    video["origin"] = "manual"
    return video


def add_many(project, records):
    if not isinstance(records, list) or not 1 <= len(records) <= 200:
        raise ValueError("Добавьте от 1 до 200 строк.")
    seen = {v["url"] for v in project["videos"]}
    new = []
    for i, record in enumerate(records, 1):
        try:
            video = manual(project, record)
        except ValueError as exc:
            raise ValueError(f"Запись {i}. {exc}") from None
        if video["url"] in seen:
            if len(records) == 1:
                raise ValueError("Этот ролик уже в проекте.")
            continue
        seen.add(video["url"])
        new.append(video)
    project["videos"][:0] = new
    return len(new)


def observe(video, count, at):
    if count is None or not at:
        return
    series = video.get("samples", [])
    if series and (at < series[-1][0] or count < series[-1][1]):
        series = []
    series = [v for v in series if 0 <= at - v[0] <= 48 * HOUR]
    if not series or at - series[-1][0] >= HOUR:
        series.append([at, count])
    video["samples"] = series[-49:]
    video["countAt"] = at


def merge(project, result):
    rows, logs, query = result
    seen = {v["url"]: v for v in project["videos"]}
    before = len(seen)
    for row in rows:
        url = row["url"]
        old = seen.get(url, {})
        if old.get("origin") == "manual":
            continue
        if old and row["source"] == "Instagram":
            if row.get("provider") not in ("graph", "reel"):
                continue
            if old.get("provider") == "graph" and row.get("provider") == "reel":
                old.update(title=row["title"], originalTitle=row.get("originalTitle", row["title"]))
                if row.get('proof'):
                    old['proof'] = row['proof']
                if row.get("experiment"):
                    old["experiment"] = row["experiment"]
                continue
            if row.get("provider") == "graph" and old.get("originalTitle"):
                row.update(title=old["title"], originalTitle=old["originalTitle"], approximate=[])
        if old.get("origin") == "archive" and row["source"] == "YouTube":
            row["title"] = old["title"]
        observe(old, row.get("views"), row["updated"])
        # Если источник скрыл счётчик, текущий срез остаётся без него.
        old.update(row)
        seen[url] = old
    keep, regular = [], []
    for row in seen.values():
        pinned = row.get("shots") or row["origin"] == "manual" or row["url"] in project["saved"]
        (keep if pinned else regular).append(row)
    regular.sort(key=lambda x: x.get("updated", 0), reverse=True)
    project.update(videos=keep + regular[:350], last=now(), log=logs,
                   effective=query, added=len(seen) - before)


def change(state, op, data):
    pid = data.get("id")
    if op == "create":
        topic = str(data.get("topic") or "").strip()[:90]
        if not topic:
            raise ValueError("Укажите тему.")
        project = dict(id=secrets.token_hex(7), videos=[], hidden=[], saved={})
        configure(project, dict(topic=topic, name=data.get("name") or topic,
                  market=data.get("market") or "Любой рынок", query=data.get("query") or topic,
                  translate=data.get("translate", False), feeds="", handles="", auto=True))
        state["projects"].append(project)
        state["selected"] = project["id"]
        return project
    p = get_project(state, pid)
    if op == "select":
        state["selected"] = pid
    elif op == "update":
        configure(p, data)
    elif op in ("add", "import"):
        add_many(p, [data] if op == "add" else data.get("records"))
    elif op == "restore":
        p["hidden"] = []
        p["reasons"] = {}
    elif op in ("hide", "save", "remove"):
        url = data.get("url", "")
        draft = re.fullmatch(r"idea:" + re.escape(pid) + r":\d{1,20}", url)
        if not draft and url not in p["saved"] and not any(x["url"] == url for x in p["videos"]):
            raise ValueError("Ролик не найден в этом проекте.")
        if op == "hide":
            if url not in p["hidden"]:
                p["hidden"].append(url)
            p.setdefault("reasons", {})[url] = clean(data.get("reason"), 140)
        elif op == "save":
            script = data["script"]
            shots = script["shots"]
            if (not isinstance(shots, list) or len(shots) != 4 or
                    not all(isinstance(x, str) and x.strip() and len(x) <= 500
                            for x in [script["title"], script["hook"], *shots])):
                raise ValueError("Нужны название, начало и 4 кадра до 500 символов каждый.")
            p["saved"][url] = dict(title=script["title"], hook=script["hook"], shots=shots,
                                   caption=str(script.get("caption", ""))[:2200],
                                   stage="Идея", time=now())
            extra = p["saved"][url]
            if "directions" in script:
                cues = script["directions"]
                if (not isinstance(cues, list) or len(cues) != 4 or
                        any(not isinstance(c, dict) or not all(
                            isinstance(c.get(k), str) and len(c[k]) <= 300
                            for k in ("camera", "voice", "overlay")) for c in cues)):
                    raise ValueError("Проверьте указания для четырёх кадров.")
                extra["directions"] = [{k: c[k] for k in ("camera", "voice", "overlay")} for c in cues]
            for name in ("why", "format", "payoff", "audience"):
                if script.get(name):
                    extra[name] = clean(script[name], 360)
            if re.fullmatch(r"[0-9a-f]{64}", str(script.get("board",""))):
                extra["board"] = script["board"]
            if url in p["hidden"]:
                p["hidden"].remove(url)
            p.get("reasons", {}).pop(url, None)
        else:
            p["saved"].pop(url, None)
    elif op != "refresh":
        raise ValueError("Неизвестная операция.")
    return p
