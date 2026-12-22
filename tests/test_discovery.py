"""Offline, deterministic tests for account search. No paid requests."""
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import discovery as d
from studio import Studio
from workbench import prompt


def match(username):
    return dict(username=username, source="https://test.example/", name="Name",
                reason="test", profile=f"https://www.instagram.com/{username}/",
                evidence="site", location="Test")


class ProfileTests(unittest.TestCase):
    def test_profile_only(self):
        self.assertEqual(d.handle("https://Instagram.com/Demo.Studio/reels/?lang=en"), "demo.studio")
        for bad in ["https://instagram.com/p/x", "https://instagram.com/reel/x/",
                    "https://www.instagram.com/accounts/", "https://instagram.com/..user",
                    "https://notinstagram.com/x/", "https://evil.com@instagram.com/x/",
                    "https://instagram.com/stories/", "https://instagram.com/help/"]:
            self.assertFalse(d.handle(bad), bad)

    def test_use_original_search_sources_only(self):
        url = "https://one.example/"
        body = dict(results=[dict(name="OK",url=url), dict(name="Fake",url="https://two.example/"),
                             dict(name="Fake IG",url="https://instagram.com/madeup/")])
        result = d.candidates(dict(output=[
            dict(type="web_search_call",status="completed",action={"sources":[{"url":url}]}),
            dict(type="message", content=[dict(type="output_text",text=json.dumps(body))])]))
        self.assertEqual([r["name"] for r in result], ["OK"])

    def test_markers(self):
        parser = d.Links()
        parser.feed('<a href="//instagram.com/first/">a</a><a href="//instagram.com/second/">b</a>')
        self.assertFalse(parser.best())
        parser.feed('<footer><a href="https://www.instagram.com/second">a</a></footer>')
        self.assertEqual(parser.best(), "second")

    def test_network_safety(self):
        for bad in ["http://site.net", "https://127.0.0.1/", "file:///tmp/a", "https://localhost/",
                    "https://u:pass@host.com/", "https://foo.internal/", "https://e.co:8443/"]:
            self.assertFalse(d.site(bad), bad)
        with patch("discovery.socket.getaddrinfo", return_value=[(0,0,0,0,("10.0.0.1",443))]):
            with self.assertRaises(OSError):
                d.public_ips("x.example")
        for val in ["  ", "https://website.com/", "sk-"+"x"*40]:
            self.assertRaises(ValueError, prompt, val, 90, True)

    def test_shared_service_no_root_and_duplicates(self):
        row = dict(name="Page",url="https://linktr.ee/shop",reason="",location="")
        with patch("discovery.fetch", side_effect=OSError) as req:
            self.assertEqual(d.verify([row]), [])
            self.assertEqual(req.call_count,1)
        link = "https://www.instagram.com/abc/"
        with patch("discovery.fetch",return_value=("https://brand.example/",f'<a href="{link}">IG</a>')):
            out = d.verify([{**row,"url":link},{**row,"url":"https://brand.example/"}])
            self.assertEqual(len(out),1)
            self.assertEqual(out[0]["evidence"],"site")
            self.assertEqual(d.verify([{**row,"url":link}],["abc"]),[])


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.credential = patch("workbench.key", return_value="fake-local-only")
        self.credential.start()
        self.addCleanup(self.credential.stop)
        self.app = Studio(self.temp.name)
        self.addCleanup(self.app.close)

    def search(self, **body):
        result = self.app.perform("discover",dict(topic="Мастерские",market="Порту", **body))
        end = time.monotonic()+3
        while self.app.snapshot()["searchJob"] and time.monotonic()<end:
            time.sleep(.01)
        self.assertIsNone(self.app.snapshot()["searchJob"])
        return next(p for p in self.app.snapshot()["projects"] if p['id']==result['selected'])

    def test_initially_empty_then_remember_filter_and_cache(self):
        self.assertFalse(self.app.snapshot()["projects"][0]["handles"])
        with patch("workbench.discover",return_value=dict(profiles=[match('potter'),match('other')],
                                                         checked=2,provider='api')) as fn:
            p=self.search()
            self.assertEqual(p['handles'],['potter','other'])
            self.app.perform('toggle_profile',dict(id=p['id'],username='other',include=False))
            p=self.search()
            self.assertEqual(fn.call_count,1)
            self.assertEqual(p['handles'],['potter'])
            self.app.tick()
            self.assertEqual(fn.call_count,1)
            self.assertNotIn("fake-local-only",json.dumps(self.app.snapshot()))
            self.assertNotIn("fake-local-only",Path(self.app.file).read_text('utf8'))
            reloaded=Studio(self.temp.name)
            self.addCleanup(reloaded.close)
            self.assertEqual(reloaded.snapshot()['projects'][0]['handles'],['potter'])

    def test_concurrency_and_disconnected_handling(self):
        go=threading.Event()
        def slow(*args):
            go.wait(2)
            raise d.SearchError("Нет данных")
        with patch("workbench.discover",side_effect=slow) as fn:
            self.app.perform("discover",dict(topic="Флористика"))
            self.assertRaises(ValueError,self.app.perform,"discover",dict(topic="Второй"))
            go.set()
            self.app.pool.shutdown()
            self.assertEqual(fn.call_count,1)
            self.assertIn('Нет данных',self.app.snapshot()['projects'][0]['discovery']['error'])

    def test_resume_on_more_and_no_user_data_loss(self):
        with patch("workbench.discover",side_effect=[
            dict(profiles=[match('a')],checked=1,provider='api'),
            dict(profiles=[match('b')],checked=1,provider='api'),
            d.SearchError('Повторите позже')]):
            p=self.search()
            self.app.perform('toggle_profile',dict(id=p['id'],username='a',include=False))
            with patch('workbench.now', return_value=int(time.time()*1000)+6000):
                p=self.search(mode='more')
            self.assertEqual(p['handles'],['b'])
            self.assertEqual(len(p['discovery']['profiles']),2)
            with patch('workbench.now', return_value=int(time.time()*1000)+12000):
                p=self.search(mode='more')
            self.assertEqual(p['handles'],['b'])
            self.assertIn('позже',p['discovery']['error'])

    def test_no_search_in_offline_mode(self):
        self.app.offline=True
        self.assertRaises(ValueError,self.app.perform,'discover',dict(topic="Авто"))
