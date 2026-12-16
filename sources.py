"""Чтение публичных лент и явно подключённых профилей."""
import concurrent.futures as cf
import datetime as dt
import html
import json
import re
import threading
import time
import urllib.error
import urllib.parse as u
import urllib.request as web
import xml.etree.ElementTree as ET

from diagnostics import stage0

utc = dt.timezone.utc

def iso(v):
    try:
        if isinstance(v, (float, int)):
            v = dt.datetime.fromtimestamp(v, tz=utc).isoformat()
        return dt.datetime.fromisoformat(re.sub('([+-]\\d\\d)(\\d\\d)$', '\\1:\\2', str(v).replace('Z', '+00:00'))).date().isoformat()
    except Exception:
        return None

def now():
    return int(time.time() * 1000)

def clean(x, n=150):
    return re.sub('\\s+', ' ', html.unescape(str(x or ''))).strip()[:n]

def number(n):
    return int(n) if re.fullmatch('[0-9]{1,15}', str(n)) else None

def object_url(url):
    try:
        p = u.urlsplit(url)
        if p.scheme == 'https' and p.hostname and ('.' in p.hostname) and (not p.username) and (not p.password) and (p.port in (None, 443)) and (len(url) <= 1024) and (not re.search('[\\s\\\\]', url)):
            return u.urlunsplit(p._replace(fragment=''))
    except ValueError:
        pass
    return ''

def get(base, params):
    req = web.Request(base + '?' + u.urlencode(params), headers={'User-Agent': 'InstaStudio/1.0 (public video feed reader)', 'Accept': 'application/json,application/atom+xml,application/xml'})
    with web.urlopen(req, timeout=8) as r:
        raw = r.read(3000001)
        if len(raw) > 3000000:
            raise ValueError('Ответ слишком большой')
    if base.endswith('.xml'):
        return raw
    return json.loads(raw)

def item(source, url, title, author, date, v=None, l=None, c=None):
    if not object_url(url) or not title:
        return None
    return dict(source=source, url=object_url(url), title=clean(title), author=clean(author, 74) or 'Автор не указан', date=iso(date), views=number(v), likes=number(l), comments=number(c), updated=now(), origin='network')

def related_reels(description, parent):
    """Сохраняем ссылку отдельно. Статистика родительского ролика ей не принадлежит."""
    if not description or not parent:
        return []
    codes = re.findall(r"https?://(?:www\.)?instagram\.com/(?:[\w.]+/)?reel/([\w-]{7,20})(?![\w-])",
                       description, re.ASCII)
    rows = []
    for code in list(dict.fromkeys(codes))[:4]:
        row = item("Instagram", f"https://www.instagram.com/reel/{code}/", parent["title"],
                   "Автор не указан", None)
        row["via"] = parent["url"]
        row["note"] = "Ссылка из описания на " + parent["source"] + ". Заголовок относится к источнику. Проверьте Reel."
        rows.append(row)
    return rows


def youtube(channel):
    if not re.fullmatch('UC[\\w-]{22}', channel):
        return []
    raw = get('https://www.youtube.com/feeds/videos.xml', dict(channel_id=channel))
    if b'<!DOCTYPE' in raw.upper():
        raise ValueError('xml')
    root = ET.fromstring(raw)
    out = []
    for e in root.findall('{*}entry'):
        vid = e.findtext('{*}videoId') or ''
        if not re.fullmatch('[\\w-]{11}', vid):
            continue
        stat = e.find('.//{*}statistics')
        out.append(item('YouTube', 'https://www.youtube.com/watch?v=' + vid, e.findtext('{*}title'), e.findtext('{*}author/{*}name'), e.findtext('{*}published'), stat.get('views') if stat is not None else None))
        out.extend(related_reels(e.findtext('.//{*}description'), out[-1]))
    return out

def daily(query):
    kw = dict(search=query, limit=25, sort='relevance', fields='id,title,owner.screenname,created_time,views_total,duration', family_filter='true')
    try:
        data = get('https://api.dailymotion.com/videos', kw)
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        kw['fields'] = 'id,title,created_time,owner.screenname'
        data = get('https://api.dailymotion.com/videos', kw)
    return [item('Dailymotion', 'https://www.dailymotion.com/video/' + v['id'], v.get('title'), v.get('owner.screenname'), v.get('created_time'), v.get('views_total')) for v in data['list'] if re.fullmatch('[A-Za-z0-9]+', v.get('id', ''))]

def peer(query):
    try:
        data = get('https://sepiasearch.org/api/v1/search/videos', dict(search=query, count=20, nsfw='false'))
    except Exception:
        data = get('https://peertube.tv/api/v1/search/videos', dict(search=query, count=20, nsfw='false'))
    out = []
    for v in data['data']:
        if v.get('nsfw') or v.get('isLive'):
            continue
        url = v.get('url') or ''
        if not object_url(url):
            continue
        out.append(item('PeerTube', url, v.get('name'), (v.get('channel') or {}).get('displayName'), v.get('publishedAt') or v.get('originallyPublishedAt'), v.get('views'), v.get('likes'), v.get('comments')))
        out.extend(related_reels(v.get("description"), out[-1]))
    return out

def instagram_links(query):
    data = get('https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts', dict(q=query, domain='instagram.com', limit=35, sort='latest'))
    out = []
    for post in data['posts']:
        record = post.get('record') or {}
        links = [((post.get('embed') or {}).get('external') or {}).get('uri', '')]
        links += [f.get('uri', '') for a in record.get('facets', []) for f in a.get('features', [])]
        links += [record.get('text', '')]
        seen = set()
        for link in links:
            m = re.search('https?://(?:www\\.)?instagram\\.com/(?:[A-Za-z0-9_.]+/)?reel/([\\w-]{7,20})', link or '')
            if not m or m[1] in seen:
                continue
            seen.add(m[1])
            title = re.sub('https?://\\S+', '', record.get('text', '')).strip()
            result = item('Instagram', 'https://www.instagram.com/reel/' + m[1] + '/', title or query, 'Ссылка из Bluesky', None)
            result['note'] = 'Заголовок из публикации со ссылкой. Содержимое Reel и его статистика не подтверждены.'
            out.append(result)
    return out

def translate(q):
    if not re.search('[А-Яа-яЁё]', q):
        return q
    a = get('https://api.mymemory.translated.net/get', dict(q=q, langpair='ru|en'))
    v = clean(a['responseData']['translatedText'], 90)
    return v if str(a.get('responseStatus')) == '200' and v else q

def instagram_url(url):
    if not object_url(url):
        raise ValueError("Проверьте адрес Instagram.")
    parts = u.urlsplit(url)
    match = re.fullmatch(r"/(?:[\w.]+/)?(reel|p|tv)/([\w-]{4,32})/?", parts.path, re.ASCII)
    if parts.hostname not in ("www.instagram.com", "instagram.com", "m.instagram.com") or not match:
        raise ValueError("Укажите ссылку на публикацию Instagram.")
    return f"https://www.instagram.com/{match[1]}/{match[2]}/"


class Instagram:
    """Один последовательный поток и общая пауза для всех проектов."""
    def __init__(self, token, account, version, transport=stage0.request):
        if not token or not token.isascii() or re.search(r"[\s\x00-\x1f]", token):
            raise ValueError("Проверьте META_ACCESS_TOKEN.")
        if not re.fullmatch(r"[0-9]{5,30}", account):
            raise ValueError("Задайте IG_USER_ID своего профиля.")
        if not re.fullmatch(r"v\d{1,3}\.\d{1,2}", version):
            raise ValueError("Проверьте версию Graph API.")
        self.token, self.account, self.version = token, account, version
        self.transport = transport
        self.pause_until = 0
        self.lock = threading.Lock()

    def collect(self, project):
        data, log = [], []
        with self.lock:
            if time.monotonic() < self.pause_until:
                return [], [["Instagram", "Пауза после ошибки или ограничения API"]]
            graph = stage0.Graph(self.token, self.version, self.transport, cap=90)
            for handle in project.get("handles", [])[:20]:
                label = "Instagram · @" + handle
                count = len(data)

                def add(raw):
                    try:
                        url = instagram_url(raw.get("permalink") or "")
                    except ValueError:
                        return
                    video = item("Instagram", url, "Reel · @" + handle,
                                 handle, raw.get("timestamp"), raw.get("view_count"),
                                 raw.get("like_count"), raw.get("comments_count"))
                    video["provider"] = "graph"
                    video["note"] = "Источник передал метаданные. Содержание ролика не проверено."
                    data.append(video)

                report = stage0.scan(graph, self.account, project["topic"], handle,
                                     dt.datetime.now(utc), 2, on_reel=add)
                if report["pages"]:
                    log.append([label, len(data) - count])
                if report["error"]:
                    log.append([label + " · доступ", report["error"][:220]])
                if graph.stop:
                    self.pause_until = time.monotonic() + 6 * 3600
                    log.append(["Instagram · пауза 6 ч", graph.stop])
                    break
            log.append(["Instagram · запросы", str(graph.calls) + " из 90 за обход проекта"])
        return data, log


def search(project, instagram=None):
    results, logs = [], []
    query = project["query"]
    if project.get("translate") and re.search("[а-яё]", query, re.I):
        try:
            query = translate(query)
        except Exception:
            logs.append(["Перевод", "Использована исходная фраза"])
    jobs = [("Instagram · ссылки", instagram_links, query),
            ("PeerTube", peer, query), ("Dailymotion", daily, query)]
    jobs.extend(("YouTube · " + channel[-6:], youtube, channel)
                for channel in project.get("feeds", [])[:8])
    with cf.ThreadPoolExecutor(max_workers=5) as pool:
        tasks = {pool.submit(fn, arg): name for name, fn, arg in jobs}
        for future in cf.as_completed(tasks):
            name = tasks[future]
            try:
                rows = [x for x in future.result() if x]
                results.extend(rows)
                logs.append([name, len(rows)])
            except urllib.error.HTTPError as exc:
                logs.append([name, "HTTP " + str(exc.code)])
            except Exception:
                logs.append([name, "Не удалось прочитать ответ"])
    if instagram and project.get("handles"):
        try:
            extra, extra_log = instagram.collect(project)
            results.extend(extra)
            logs.extend(extra_log)
        except Exception:
            logs.append(["Instagram", "Не удалось прочитать ответ"])
    return results, sorted(logs), query
