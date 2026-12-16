"""Synthetic fixtures only. No network or credentials needed."""
import datetime as dt
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from diagnostics import stage0 as s

NOW = dt.datetime(2026,12,13,12,tzinfo=dt.timezone.utc)
KEY = "FAKE_SECRET_FOR_TESTS_ONLY"
ID = "1234567890"

def reel(i,days=9,**extra):
    item=dict(id=str(i),timestamp=(NOW-dt.timedelta(days=days)).isoformat(),
              media_product_type="REELS",media_type="VIDEO",view_count=100,like_count=0,
              comments_count=7,media_url="https://invalid.test/private")
    item.update(extra)
    return item

def ok(data,headers=None):
    return 200,data,headers or {},""

def fail(code=100):
    return 400,{"error":{"code":code,"message":KEY}},{},""

def page(data,after=None):
    media={"data":data}
    if after:
        media["paging"]={"cursors":{"after":after}}
    return ok({"business_discovery":{"id":"3","media":media}})

def graph(*seq):
    it=iter(seq)
    return s.Graph(KEY,"v27.0",lambda *a: next(it))

def get(g,pages=4):
    return s.scan(g,ID,"Тема","example",NOW,pages)

def args(live=True):
    return SimpleNamespace(accounts=s.ROOT/"accounts.csv",version="v27.0",level="standard",
        live=live,interactive=False,offline=False,hashtag=None,cap=150,pages=4)

class Tests(unittest.TestCase):
    def test_list(self):
        rows=s.load_accounts(s.ROOT/"accounts.csv")
        self.assertEqual((len(rows),len(set(k for k,_ in rows))),(20,3))

    def test_duplicate_and_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"input.csv"
            for value in ("Foo","@foo","x{a}","x?token=1","_bad..name",""):
                f.write_text("topic;username\nTest;foo\nTest;"+value,encoding="utf-8")
                with self.assertRaises(ValueError):
                    s.load_accounts(f)

    def test_boundaries(self):
        v=s.summarize([reel(i,d) for i,d in enumerate([6,7,8,120,121])]+[reel(8,timestamp=None)],NOW)
        self.assertEqual((v["older"],v["usable"],v["unknown_age"]),(3,3,1))

    def test_hidden_is_not_zero(self):
        v=s.summarize([reel(1,like_count=None,media_url=None),reel(2,view_count=0)],NOW)
        self.assertEqual((v["like_count"],v["view_count"],v["media_url"],v["together"]),(1,2,1,1))

    def test_reels_only(self):
        items=[reel(1,media_product_type="FEED"),reel(2,media_product_type=None),
               reel(3,media_product_type=None,permalink="https://www.instagram.com/reel/abcd/")]
        v=s.summarize(items,NOW)
        self.assertEqual((v["reels"],v["unidentified_video"]),(1,1))

    def test_pagination_without_next(self):
        g=graph(page([reel(1)],"abc="),page([reel(1),reel(2)]))
        result=get(g)
        self.assertEqual((result["counts"]["reels"],result["pages"]),(2,2))

    def test_loop(self):
        result=get(graph(page([reel(1)],"abc"),page([reel(1)],"abc")))
        self.assertIn("курсор",result["error"])
        self.assertEqual(result["coverage"],"часть")

    def test_partial(self):
        result=get(graph(page([reel(1)],"next")),1)
        self.assertEqual(result["coverage"],"часть")

    def test_expired(self):
        g=graph(fail(190))
        a,b=get(g),get(g)
        self.assertEqual((a["requests"],b["requests"],b["bd"]),(1,0,None))
        self.assertNotIn(KEY,json.dumps([g.log,a,b]))

    def test_rate_limit(self):
        u={"x-business-use-case-usage":json.dumps({"secretAccount":[{"call_count":85,"total_time":15}]})}
        g=graph(ok({"business_discovery":{"media":{"data":[]}}},u))
        self.assertEqual(get(g)["peak"],85)
        self.assertTrue(g.stop)
        self.assertNotIn("secretAccount",json.dumps(g.log))

    def test_errors(self):
        g=graph((0,None,{},"DNS"),(0,None,{},"DNS"))
        self.assertIsNone(get(g)["counts"])
        get(g)
        self.assertTrue(g.stop)

    def test_field_fallback(self):
        def fake(host,path,params,key):
            fields=params["fields"]
            if "view_count" in fields:
                return fail(100)
            if "media." not in fields:
                return ok({"business_discovery":{"id":"42"}})
            item=reel(1)
            item.pop("view_count")
            return page([item])
        result=get(s.Graph(KEY,"v27.0",fake))
        self.assertTrue(result["bd"])
        self.assertIn("view_count",result["error"])
        self.assertEqual(result["counts"]["view_count"],0)
        self.assertEqual(result["counts"]["like_count"],1)

    def test_hashtag_off_and_limit(self):
        g=graph(ok({"data":[{"id":i+1} for i in range(30)]}))
        s.check_tag(g,ID,"")
        self.assertEqual(g.calls,0)
        self.assertIn("пропущен",s.check_tag(g,ID,"coffee"))
        self.assertEqual(g.calls,1)

    def test_hashtag_empty_is_success(self):
        v=s.check_tag(graph(ok({"data":[]}),ok({"data":[{"id":"555"}]}),ok({"data":[]}),ok({"data":[{"id":"555"}]})),ID,"coffee")
        self.assertIn("Постов в ответе: 0",v)
        self.assertIn("30 / 29",v)

    def test_multi(self):
        g=graph(ok({"data":[{"instagram_business_account":{"id":x}} for x in ("11111","22222")]}))
        self.assertEqual(s.find_account(g)[0],"")

    @patch.dict(os.environ, {"META_ACCESS_TOKEN":KEY}, clear=True)
    def test_default_no_secrets(self):
        def mock(host,path,params,key):
            self.assertEqual(key,"")
            return fail()
        r=s.run(args(False),mock,NOW)
        self.assertEqual(r["log"],[])
        self.assertTrue(all(x["bd"] is None for x in r["accounts"]))

    @patch.dict(os.environ,{"META_ACCESS_TOKEN":KEY},clear=True)
    def test_full_fixture_and_privacy(self):
        def mock(host,path,params,key):
            if not key:
                return fail()
            self.assertEqual(host,s.HOST)
            self.assertNotIn(key,str(params)+path)
            if path.endswith("permissions"):
                return ok({"data":[{"permission":"instagram_basic","status":"granted"}]})
            if path.endswith("accounts"):
                return ok({"data":[{"instagram_business_account":{"id":ID}}]})
            self.assertIn("business_discovery.username(",params["fields"])
            return page([reel(i) for i in range(11)])
        r=s.run(args(),mock,NOW)
        self.assertEqual(len(r["log"]),22)
        self.assertTrue(all(a["counts"]["usable"]==11 for a in r["accounts"]))
        self.assertIn("официальный API",r["decision"])
        r["checks"]["test"]="<script>"
        h=s.make_html(r)
        self.assertNotIn("<script>",h)
        for text in [KEY,ID,"https://invalid.test/private"]:
            self.assertNotIn(text,h+json.dumps(r))

if __name__=="__main__":
    unittest.main(verbosity=2)
