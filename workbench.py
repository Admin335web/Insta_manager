"""One user-initiated discovery at a time. Never called by the background scheduler."""
from copy import deepcopy
import re

from app_access import key
from discovery import discover, SearchError
from projects import change, get_project, HOUR
from sources import now

MAX_PROFILES = 20


def blank():
    state = {"projects": []}
    p = change(state, "create", {"topic": "Новый поиск"})
    p.update(auto=False, blank=True)
    return state


def prompt(value, size, required=False):
    if not isinstance(value, str):
        raise ValueError("Нужен текст запроса.")
    text = ' '.join(value.split())
    if (required and len(text) < 2) or len(text) > size:
        raise ValueError("Введите тему от 2 до 90 знаков. Для места доступно 70 знаков.")
    if re.search(r'(?i)(sk-[a-z0-9_-]{14,}|https?://|[a-z0-9._-]+@[a-z0-9.-]+\.[a-z]{2,})', text):
        raise ValueError("Введите тему и место без ссылок, почты и секретов.")
    return text


def find_existing(state, topic, market):
    return next((p for p in state["projects"] if 'discovery' in p
                 and p["discovery"]["topic"].casefold() == topic.casefold()
                 and p["discovery"]["market"].casefold() == market.casefold()), None)


class Finder:
    def __init__(self, studio):
        self.studio = studio
        self.active = None
        self.connected = not studio.offline and bool(key())

    def begin(self, data):
        """Called under the Studio lock."""
        app = self.studio
        if app.offline:
            raise ValueError("Автономный режим. Запустите START.cmd без --offline.")
        if self.active:
            raise ValueError("Уже идёт поиск. Дождитесь его окончания.")
        topic = prompt(data.get("topic"), 90, True)
        market = prompt(data.get("market", ""), 70)
        method = data.get("mode", "search")
        if method not in ("search", "more", "retry"):
            raise ValueError("Недопустимый режим.")
        state = deepcopy(app.state)
        p = find_existing(state, topic, market)
        if not p:
            if method == "more":
                raise ValueError("Откройте поиск ещё раз.")
            empty = next((x for x in state['projects'] if x.get('blank')
                          and not x['videos'] and not x.get('handles') and not x.get('saved')), None)
            p = change(state, "create", dict(topic=topic, market=market or "За рубежом",
                                name=topic + (" · " + market if market else "")))
            p.update(auto=False, discovery=dict(topic=topic, market=market, profiles=[]))
            if empty:
                state["projects"].remove(empty)
        pid = p['id']
        if pid in app.pending:
            raise ValueError("Дождитесь обновления роликов.")
        state["selected"] = pid
        result = p['discovery']
        previous = result['profiles']
        if (method == "search" and previous and now() - result.get('time', 0) < 24*HOUR
                and not result.get("error")):
            app.commit(state)
            return
        if method == "more" and (not previous or len(previous) >= MAX_PROFILES):
            raise ValueError("В этой подборке доступно до 20 аккаунтов.")
        if method != 'more' and now() - result.get('started',0) < 4500:
            raise ValueError("Подождите несколько секунд перед повтором.")
        self.connected = bool(key())
        public = data.get("public") is True or not self.connected
        result.update(started=now(), error="")
        app.commit(state)
        self.active = dict(id=pid, label="Готовим запрос", done=0, total=0)
        app.pool.submit(self.run, pid, topic, market, deepcopy(previous), public, method)

    def progress(self, label, done, total):
        with self.studio.lock:
            self.active = {**self.active, "label": label, "done": done, "total": total}

    def run(self, pid, topic, market, previous, public, method):
        app = self.studio
        try:
            try:
                extra = discover(topic, market, previous if method == "more" else [],
                                 public, self.progress)
                failure = ""
            except SearchError as exc:
                extra, failure = {}, str(exc)
            except Exception:
                extra, failure = {}, "Не удалось обработать результаты. Попробуйте ещё раз."
            with app.lock:
                state = deepcopy(app.state)
                p = get_project(state, pid)
                result = p['discovery']
                if failure:
                    result.update(error=failure)
                else:
                    incoming = extra["profiles"]
                    old_names = {r["username"] for r in previous}
                    excluded = set(result.get('excluded', []))
                    combined = {r["username"]: r for r in (previous if method == 'more' else [])}
                    combined.update({r["username"]: r for r in incoming})
                    # Preserve earlier matches on a partial or empty refresh.
                    for row in previous:
                        combined.setdefault(row['username'], row)
                    profiles = list(combined.values())[:MAX_PROFILES]
                    manual = [h for h in p['handles'] if h not in old_names]
                    selected = [r["username"] for r in profiles if r["username"] not in excluded]
                    p['handles'] = list(dict.fromkeys(manual + selected))[:MAX_PROFILES]
                    result.update(profiles=profiles, checked=extra["checked"], provider=extra["provider"],
                                  time=now(), error="", count=len(incoming),
                                  added=sum(1 for r in profiles if r['username'] not in old_names))
                app.commit(state)
                if app.instagram and p.get('handles') and not failure:
                    app.schedule(p)
        except Exception:
            with app.lock:
                app.warning = "Не удалось сохранить результаты поиска. Проверьте папку данных."
        finally:
            with app.lock:
                self.active = None

    def toggle(self, data):
        app = self.studio
        state = deepcopy(app.state)
        p = get_project(state, data.get('id'))
        username = data.get('username')
        if not any(row['username'] == username for row in p.get('discovery',{}).get('profiles',[])):
            raise ValueError("Профиль не найден.")
        if data.get('include') is True:
            if username not in p['handles']:
                if len(p['handles']) >= MAX_PROFILES:
                    raise ValueError("В проекте уже 20 аккаунтов.")
                p['handles'].append(username)
        elif username in p['handles']:
            p['handles'].remove(username)
        sync_excluded(p)
        app.commit(state)


def sync_excluded(project):
    if 'discovery' in project:
        result = project['discovery']
        result['excluded'] = [r['username'] for r in result['profiles']
                              if r['username'] not in project.get('handles', [])]
