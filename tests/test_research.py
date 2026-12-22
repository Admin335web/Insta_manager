"""End-to-end orchestration without credentials, external requests or files from a user."""
import base64
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from discovery import SearchError
from projects import merge
from storyboards import Storyboards
from studio import Studio
import video_search as video

URL = 'https://www.instagram.com/reel/Test1234abC/'
YT = 'https://www.youtube.com/watch?v=abcdEF123_4'


def reel():
    return video.reel_video(URL, '''
    <meta property="og:url" content="https://www.instagram.com/mud_studio/reel/Test1234abC/">
    <meta property="og:title" content="Studio on Instagram: &quot;Making mugs&quot;">
    <meta property="og:description" content="1.2K likes, 34 comments - mud_studio on May 24, 2026: Mugs">''')


def story():
    return dict(ref=1,title='Кружка',hook='Что изменится?',why='Проверить ракурс',
                shots=[dict(action='Действие '+str(i),camera='Сверху',voice='Реплика',overlay='Текст')
                       for i in range(4)],caption='Гончарное дело')


class VideoChecks(unittest.TestCase):
    def test_match_exact_reel_owner_and_rounded_counter(self):
        v=reel()
        self.assertEqual((v['views'],v['likes'],v['comments']),(None,1200,34))
        self.assertEqual(v['approximate'], ['likes'])
        self.assertEqual(v['date'],'2026-05-24')
        self.assertEqual(v['author'],'mud_studio')
        self.assertIsNone(video.reel_video(URL,'<meta property="og:url" content="https://instagram.com/reel/WrongID1234/">'))
        for bad in ['https://host.test/reel/Test1234abC/', 'https://www.instagram.com/p/Test1234abC/',
                    'http://www.youtube.com/watch?v=abcdEF123_4',YT.replace('.com','.com.bad.test')]:
            self.assertFalse(video.permalink(bad))

    def test_short_metadata_must_belong_to_same_video(self):
        body = '''<meta property="og:url" content="https://www.youtube.com/shorts/abcdEF123_4">
        <meta itemprop="uploadDate" content="2026-02-17">
        <script>{"videoDetails":{"videoId":"abcdEF123_4","title":"Example","author":"Sam"},
        "playerMicroformatRenderer":{"canonicalUrl":"https://www.youtube.com/shorts/abcdEF123_4",
        "externalVideoId":"abcdEF123_4","viewCount":"419","likeCount":"0"}}</script>'''
        row=video.short_video(YT,body)
        self.assertEqual((row['views'],row['likes']),(419,0))
        self.assertIsNone(video.short_video(YT,body.replace('"externalVideoId":"abcdEF','"externalVideoId":"xyzabc'))['views'])
        self.assertIsNone(video.short_video(YT,body.replace('shorts/','watch?v=')))
        self.assertIsNone(video.short_video(YT,body.replace('"videoId":"abcdEF','"videoId":"xyzabc')))

    def test_search_suggestions_cannot_create_metrics_or_fake_clips(self):
        response=dict(output=[
            dict(type='web_search_call',status='completed',action=dict(sources=[dict(url=YT)])),
            dict(type='message',content=[dict(type='output_text',text=json.dumps(dict(results=[
                dict(url=URL,views=888999),dict(url='https://invalid.example/',likes=1000)])))])])
        with patch('video_search.public_video',return_value=''), patch('video_search.youtube_preview'), patch('video_search.fetch') as fetch:
            self.assertEqual(video.gather(response, [], lambda *a:None),[])
            fetch.assert_not_called()
        def result(values):
            return dict(output=[dict(type='message', content=[dict(type='output_text', text=json.dumps(values))])])
        hit = dict(ref=1, title='Делаем кружку', subject='Мастер лепит кружку',
                   match='cover', visual='Глиняная кружка на круге', term='mugs', quote='Making mugs', views=1)
        scenario = dict(story(), format='Опыт', audience='Гончары', payoff='Получилась кружка')
        with patch('video_search.respond',side_effect=[
                result(dict(clips=[hit,dict(hit,ref=200)])),
                result(dict(ideas=[scenario,dict(scenario,ref=999),dict(scenario,shots=[])]))]):
            rows=video.evaluate('Кружка','',[(reel(),'fake-image')],'test-only')
            plans=video.write_ideas('Кружка','','test-only',rows)
        self.assertEqual(len(rows),1)
        self.assertIsNone(rows[0]['views'])
        self.assertEqual(len(plans),1)
        self.assertEqual(plans[0]['url'],URL)
        self.assertEqual(len(plans[0]['directions']),4)

    def test_merge_protects_manual_and_graph_data(self):
        p=dict(videos=[],saved={})
        merge(p,([reel()],[],''))
        merge(p,([dict(reel(),likes=3000)],[],''))
        self.assertEqual(p['videos'][0]['likes'],3000)
        p['videos'][0].update(provider='graph',views=100)
        merge(p,([reel()],[],''))
        self.assertEqual(p['videos'][0]['views'],100)
        p['videos'][0].update(origin='manual',title='Не менять')
        merge(p,([reel()],[],''))
        self.assertEqual(p['videos'][0]['title'],'Не менять')


class FlowChecks(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        tokens=patch('workbench.key',return_value='test-only')
        tokens.start()
        self.addCleanup(tokens.stop)
        self.app=Studio(tmp.name)
        self.addCleanup(self.app.close)

    def finish(self):
        end=time.monotonic()+4
        while self.app.snapshot()['searchJob'] and time.monotonic()<end:
            time.sleep(.01)
        self.assertFalse(self.app.snapshot()['searchJob'])
        return self.app.snapshot()['projects'][0]

    def test_explicit_search_cached_and_recoverable(self):
        plan=dict(video.parse_script(story()),url=URL)
        with patch('workbench.discover',return_value=dict(profiles=[],checked=3,provider='api')) as sites, \
                patch('workbench.research',return_value=([dict(reel(),proof=dict(kind='cover'))],[plan],'')) as run:
            body=dict(topic='Кружки',videos=True)
            self.app.perform('discover',body)
            p=self.finish()
            self.assertEqual(p['handles'],['mud_studio'])
            self.assertEqual(p['research']['ideas'][0]['title'],'Кружка')
            self.app.perform('discover',body)
            self.finish()
            self.app.tick()
            self.assertEqual((sites.call_count,run.call_count),(1,1))
            save=dict(id=p['id'],url=URL,script=dict(plan,board='a'*64))
            self.app.perform('save',save)
            run.side_effect=SearchError('Недоступно')
            with patch('workbench.now',return_value=int(time.time()*1000)+20000):
                self.app.perform('research',dict(id=p['id'],force=True))
                after=self.finish()
            self.assertEqual(after['research']['error'],'Недоступно')
            self.assertEqual(after['saved'][URL]['board'],'a'*64)
            self.assertEqual(after['saved'][URL]['directions'][0]['camera'],'Сверху')
            self.assertEqual(after['videos'][0]['url'],URL)
            self.assertNotIn('test-only',self.app.file.read_text('utf8'))

    def test_no_unrequested_ai_when_searching_profiles(self):
        with patch('workbench.discover',return_value=dict(profiles=[],checked=0,provider='public')), \
                patch('workbench.research') as run:
            self.app.perform('discover',dict(topic='Кружки',videos=True,public=True))
            self.finish()
            run.assert_not_called()

    def test_storyboard_cache_and_validation(self):
        boards=Storyboards(self.root,False)
        body=dict(title='Тест',frames=story()['shots'],generate=True)
        picture=b'\xff\xd8\xffdemo\xff\xd9'
        reply=dict(output=[dict(type='image_generation_call',
                                 result=base64.b64encode(picture).decode())])
        with patch('storyboards.key',return_value='test-only'),patch('storyboards.respond',return_value=reply) as send:
            first=boards.request('storyboard',body)
            self.assertFalse(first['cached'])
            self.assertTrue(boards.request('storyboard',body)['cached'])
            self.assertEqual(send.call_count,1)
            self.assertEqual(boards.read(first['board']),picture)
            self.assertIsNone(boards.read('../projects.json'))
            self.assertRaises(ValueError,boards.request,'storyboard',dict(body,frames=[]))
            self.assertRaises(ValueError,boards.request,'storyboard',dict(body,generate=False))
            self.assertRaises(ValueError,boards.request,'storyboard',dict(body,title='https://example.com/'))
            self.assertRaises(ValueError,Storyboards(self.root,True).request,'storyboard',body)
            self.assertNotIn('Реплика',send.call_args.args[0]['input'])
            self.assertEqual(send.call_args.args[0]['max_tool_calls'],1)
