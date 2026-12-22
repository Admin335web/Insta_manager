import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from projects import initial, merge, observe, HOUR
from sources import Instagram, item, now, search, related_reels
from studio import Studio, make_server, store


def video(k, **extra):
    return dict(url=f"https://www.instagram.com/reel/Series{k:04d}/", **extra)


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        server = make_server(0, self.tmp.name, offline=True)
        self.addCleanup(server.server_close)
        self.addCleanup(server.app.close)
        self.addCleanup(server.shutdown)
        self.server = server
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    def request(self, route, payload=None, *, status=200, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            c.request("GET" if payload is None else "POST", "/" + route,
                      None if payload is None else json.dumps(payload),
                      {"X-Local": "studio", "Origin": "http://" + self.server.addr, **headers})
            reply = c.getresponse()
            raw = reply.read()
            self.assertEqual(reply.status, status, raw[:180])
            if "application/json" in reply.getheader("Content-Type"):
                return json.loads(raw)
            return raw.decode()
        finally:
            c.close()

    def test_serves_only_application_assets(self):
        html = self.request("")
        self.assertIn('data-mode="server"', html)
        import re
        for resource in re.findall(r'(?:href|src)=\"(web/[^"]+)\"', html):
            self.assertGreater(len(self.request(resource)), 100)
        for private in ("studio.py", "data.json", "web/../projects.py", "diagnostics/accounts.csv"):
            self.request(private, status=404)
        self.request("data", status=403, Host="example.org")
        self.request("create", {"topic": "a"}, status=403, Origin="https://example.org")
        self.request("create", {"topic": "b"}, status=403, **{"X-Local": ""})

    def test_save_restart_and_isolation(self):
        self.assertEqual(len(self.request("data")["projects"]), 3)
        self.request("create", {"topic": " "}, status=400)
        project = self.request("create", {"topic": "Мастерская"})["projects"][-1]
        pid = project["id"]
        self.request("update", dict(id=pid, interval=12, minViews=5000, minRatio=2.5,
                                    handles="@demo,Demo", feeds="", filming="Покажите фактуру"))
        self.request("update", dict(id=pid, interval=1), status=400)
        self.request("refresh", dict(id=pid), status=400)
        url = video(1)["url"]
        self.request("add", dict(id=pid, url=url + "?tracking=a", likes="0"))
        self.request("add", dict(id=pid, url=url), status=400)
        self.request("hide", dict(id=pid, url=url, reason="Уже снимали"))
        self.request("restore", dict(id=pid))
        script = dict(title="Наш сюжет", hook="Начало", shots=["Кадр"] * 4)
        self.request("save", dict(id="coffee", url=url, script=script), status=400)
        self.request("save", dict(id=pid, url=url, script=script))
        self.request("select", {"id": "hall"})
        other = Studio(self.tmp.name, offline=True)
        self.addCleanup(other.close)
        self.assertEqual(other.state["selected"], "hall")
        stored = other.state["projects"][-1]
        self.assertEqual(stored["saved"][url]["shots"], script["shots"])
        self.assertFalse(stored["hidden"])
        self.assertEqual(stored["videos"][0]["likes"], 0)
        self.assertIsNone(stored["videos"][0]["comments"])
        self.assertEqual(stored["handles"], ["demo"])
        self.assertEqual(stored["interval"], 12)
        self.assertTrue(other.file.with_suffix(".json.bak").exists())

    def test_import_rollback(self):
        req = dict(id="deck", records=[video(2), video(3), video(3)])
        for bad in ({"url": "javascript:alert(1)"}, {"url": "https://instagram.com.e.test/reel/aaaa/"},
                    video(4, views=-1), video(4, date="2024-02-31"), video(4, date="3000-01-01")):
            self.request("import", dict(id="deck", records=[video(1), bad]), status=400)
        original = initial()["projects"][0]["videos"]
        self.assertEqual(self.request("data")["projects"][0]["videos"], original)
        result = self.request("import", req)
        self.assertEqual(len(result["projects"][0]["videos"]), len(original) + 2)
        self.assertEqual(self.request("import", req)["projects"], result["projects"])

    def test_disk_failure_does_not_commit(self):
        with patch("studio.store", side_effect=OSError):
            self.request("create", {"topic": "Не записано"}, status=500)
        self.assertEqual(self.request("data")["projects"], initial()["projects"])


class SearchTests(unittest.TestCase):
    def test_reel_links_do_not_inherit_parent_metrics(self):
        source = item("YouTube", "https://example.org/story", "Title", "Somebody", now(), 10000)
        link = video(10)["url"]
        reels = related_reels(link + " " + link, source)
        self.assertEqual(len(reels), 1)
        self.assertEqual(reels[0]["via"], source["url"])
        self.assertIsNone(reels[0]["views"])
        self.assertIsNone(reels[0]["date"])
        self.assertEqual(reels[0]["url"], link)

    def test_growing_series_and_reset(self):
        row = {}
        for elapsed in (0, 0.5, 6):
            observe(row, int(100 * elapsed), 1 + HOUR * elapsed)
        self.assertEqual(len(row["samples"]), 2)
        observe(row, 2, 1 + HOUR * 12)
        self.assertEqual(len(row["samples"]), 1)

    def test_live_write_during_network_search(self):
        ready, resume = threading.Event(), threading.Event()

        def fake(*args):
            ready.set()
            resume.wait(3)
            return [], [["Источники", "Недоступны"]], "query"

        with tempfile.TemporaryDirectory() as tmp, patch("studio.search", side_effect=fake) as lookup:
            store(Path(tmp) / 'projects.json', initial())
            app = Studio(tmp)
            for p in app.state["projects"][1:]:
                p["auto"] = False
            app.tick()
            self.assertTrue(ready.wait(3))
            app.tick()
            self.assertTrue(app.pending)
            app.perform("add", dict(id="deck", **video(80)))
            resume.set()
            app.pool.shutdown(wait=True)
            self.assertEqual(lookup.call_count, 1)
            self.assertFalse(app.pending)
            self.assertEqual(app.state["projects"][0]["videos"][0]["url"], video(80)["url"])
            app.close()

    def test_sources_and_deduplication(self):
        def response(url, params):
            if "bsky" in url:
                return {"posts": [{"record": {"text": "Story " + video(12)["url"]}}]}
            if "daily" in url:
                return {"list": [{"id": "xx", "title": "Result", "views_total": 198}]}
            if url.endswith(".xml"):
                return b"""<feed xmlns="urn:atom" xmlns:yt="urn:youtube" xmlns:m="urn:video">
                 <entry><yt:videoId>Abcd1234567</yt:videoId><title>clip</title>
                 <author><name>A</name></author><m:statistics views="781"/></entry></feed>"""
            return {"data": [{"name": "OK", "url": "https://example.org/test", "likes": 0},
                             {"name": "Skip", "isLive": True, "url": "https://example.org/live"}]}

        p = initial()["projects"][0]
        size = len(p["videos"])
        with patch("sources.get", side_effect=response):
            merge(p, search(p))
            self.assertEqual(len(p["videos"]), size + 4)
            merge(p, search(p))
            self.assertEqual(p["added"], 0)
        with patch("sources.get", side_effect=TimeoutError):
            merge(p, search(p))
        self.assertEqual(len(p["videos"]), size + 4)
        self.assertTrue(all(isinstance(v, str) for _, v in p["log"]))

    def test_instagram_never_exposes_secret_or_media_url(self):
        def fake(host, path, query, token):
            self.assertNotIn("media_url", query["fields"])
            return 200, {"business_discovery": {"id": "123", "media": {"data": [
                dict(id="9", media_product_type="REELS", permalink=video(90)["url"],
                     like_count=0, view_count=8001, media_url="https://ignored.test/private"),
                dict(id="8", media_product_type="FEED", permalink=video(91)["url"])
            ]}}}, {}, ""

        ig = Instagram("sample-test-only", "1234567", "v27.0", fake)
        p = dict(topic="testing", handles=["example"])
        rows, log = ig.collect(p)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["likes"], 0)
        self.assertIsNone(rows[0]["comments"])
        self.assertNotIn("ignored.test", json.dumps([rows, log]))
        self.assertNotIn("sample-test-only", json.dumps([rows, log]))

    def test_expired_counter_becomes_unknown(self):
        p = initial()["projects"][0]
        for value in (1000, None):
            row = item("Instagram", video(14)["url"], "Title", "A", now(), value)
            row["provider"] = "graph"
            merge(p, ([row], [], "query"))
        self.assertIsNone(p["videos"][-1]["views"])
