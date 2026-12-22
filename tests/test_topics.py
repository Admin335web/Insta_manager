"""No external services. Keep creator popularity and user drafts out of relevance checks."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import video_search as vs
from studio import Studio
from tests.test_research import reel, story, URL, YT
from discovery import SearchError


def result(**obj):
    return dict(output=[dict(type='message', content=[
        {'type':'output_text', 'text':json.dumps(obj, ensure_ascii=False)}])])


def clip(**kw):
    info = dict(reel(), title='Как открыть форточку теплицы', author='greenhouse',
                likes=9895702, _image='https://s.cdninstagram.com/cover.jpg', _text='')
    return dict(info, **kw)


def hit(**kw):
    mark = dict(ref=1, match='cover', quote='открыть форточку теплицы', title='Проветривание теплицы',
                subject='Автоматическая форточка в теплице', term='теплицы',
                visual='Форточка в прозрачной крыше теплицы')
    return dict(mark, **kw)


def scenario(title='Тачка', **kw):
    return dict(dict(story(), ref=0, title=title, hook='Поместится '+title+'?', format='Тест',
                     audience='Владельцы дач',payoff='Измеряем проход'), **kw)


def project():
    return dict(discovery=dict(topic='Теплицы', market='', profiles=[]), handles=[], hidden=[])


def quiet(*a):
    pass


class Relevance(unittest.TestCase):
    def test_popular_rant_and_profile_cannot_establish_topic(self):
        video=clip(title='Опять выхожу и ругаюсь #теплицы @greenhouse')
        with patch('video_search.respond', return_value=result(clips=[hit()])) as send:
            self.assertEqual(vs.evaluate('Теплицы','',[(video,'pic')],'test-only'), [])
            body=str(send.call_args.args[0]['input'])
            for forbidden in ('greenhouse','9895702','#теплицы','cdninstagram.com'):
                self.assertNotIn(forbidden,body)
            self.assertIn('выхожу и ругаюсь', body)

    def test_no_cover_imagined_no_mismatched_quote_no_contradictions(self):
        for picture, mark in [
            (None, hit()),('photo',hit(match='caption',visual='')), ('photo',hit(ref=8)),
            ('photo',hit(quote='Купить теплицу')),('photo',hit(visual='')),
            ('photo',hit(term='не тот текст')), (None,hit(match='caption',visual='Крыша теплицы'))]:
            with self.subTest(mark=mark), patch('video_search.respond',return_value=result(clips=[mark])):
                self.assertEqual(vs.evaluate('Теплицы','',[(clip(),picture)],'test-only'), [])

    def test_caption_separate_images_never_saved(self):
        with patch('video_search.respond', return_value=result(clips=[hit(match='caption',visual='')])):
            rows=vs.evaluate('Теплицы','',[(clip(),None)],'test-only')
        self.assertEqual(rows[0]['proof']['kind'],'caption')
        self.assertNotIn('cdninstagram',json.dumps(rows))
        self.assertNotIn('_text',rows[0])
        with patch('video_search.fetch',return_value=('image/jpeg',b'\xff\xd8\xff'+b'x'*700)) as download:
            self.assertIsNone(vs.preview_image(clip(_image='https://cdninstagram.com.example.com/a.jpg')))
            self.assertTrue(vs.preview_image(clip()).startswith('data:image/jpeg;base64,'))
            self.assertEqual(download.call_count,1)

    def test_title_excludes_display_name(self):
        p=vs.reel_video(URL, '''
        <meta property="og:url" content="https://www.instagram.com/name/reel/Test1234abC/">
        <meta property="og:title" content="Теплицы on Instagram: &quot;Что за день&quot;">
        <meta property="og:description" content="99K likes, 3 comments - name on May 1, 2025: Что за день #теплицы">''')
        self.assertEqual(vs.post_text(p),'Что за день')
        self.assertEqual(vs.permalink(URL.replace('/reel/','/reels/')),URL)

    def test_oembed_exact_identifier_without_short_badge_or_metrics(self):
        with patch('video_search.PinnedHTTPS') as conn:
            res=conn.return_value.getresponse.return_value
            res.status=200
            res.headers.get_content_type.return_value='application/json'
            def give(ident):
                res.read.return_value=json.dumps(dict(provider_name='YouTube',type='video',title='Как собрать теплицу',
                    author_name='Sam', thumbnail_url='https://i.ytimg.com/vi/'+ident+'/hqdefault.jpg')).encode()
            give(YT[-11:])
            actual=vs.youtube_preview(YT)
            self.assertEqual(actual['provider'],'youtube')
            self.assertIsNone(actual['views'])
            give('not-the-id')
            self.assertIsNone(vs.youtube_preview(YT))

    def test_48_unique_checks_and_skipping_previous_results(self):
        urls=[f'https://www.youtube.com/watch?v={i:011}' for i in range(30)]
        urls+=[f'https://www.instagram.com/reel/Double{i:05}/' for i in range(30)]
        bundle=dict(output=[dict(type='web_search_call', status='completed',
            action=dict(sources=[dict(url=url) for url in urls+urls]))])
        with patch('video_search.inspect_video', side_effect=lambda url:dict(url=url)):
            results=vs.gather(bundle,[],quiet,{urls[0],urls[-30]})
        self.assertEqual(len(results),48)
        self.assertEqual(len({row['url'] for row in results}),48)
        self.assertNotIn(urls[0], [row['url'] for row in results])

    def test_failed_review_keeps_original_scripts_and_no_raw_videos(self):
        with patch('video_search.search_web',return_value=dict(output=[])) as search, \
             patch('video_search.gather',return_value=[clip()]), \
             patch('video_search.preview_image',return_value=None), \
             patch('video_search.evaluate',side_effect=SearchError('Сбой')), \
             patch('video_search.respond',return_value=result(ideas=[scenario()])):
            rows,ideas,warning=vs.research(project(),'test-only',quiet)
        self.assertEqual(search.call_count,2)
        self.assertEqual(rows,[])
        self.assertEqual(ideas[0]['url'],'')
        self.assertIn('проверить',warning)

    def test_search_unavailable_and_ideas_only(self):
        with patch('video_search.search_web',side_effect=SearchError('Сбой')) as search, \
             patch('video_search.respond',return_value=result(ideas=[scenario()])):
            rows,ideas,warning=vs.research(project(),'test-only',quiet)
            self.assertIn('недоступен',warning)
            self.assertFalse(rows)
            self.assertTrue(ideas)
            search.reset_mock()
            vs.research(dict(project(),_task='ideas'),'test-only',quiet)
            search.assert_not_called()


class TopicsFlow(unittest.TestCase):
    def test_continue_search_without_losing_scripts_or_hidden_state(self):
        with tempfile.TemporaryDirectory() as temp, patch('workbench.key',return_value='test-only'), \
             patch('workbench.discover', side_effect=SearchError('Нет аккаунтов')), \
             patch('video_search.search_web',return_value={'output':[]}), \
             patch('video_search.gather',side_effect=[[clip()],[clip(url=YT,source='YouTube',provider='shorts')]]) as collect, \
             patch('video_search.preview_image', return_value='cover-data'):
            def answer(payload,token):
                kind=payload['text']['format']['name']
                if kind=='clip_review':
                    return result(clips=[hit()])
                data=json.loads(payload['input'])
                if data['clips']:
                    return result(ideas=[scenario('Вдохновение',ref=1)])
                return result(ideas=[scenario('Сетка' if data['avoid'] else 'Тачка')])
            app=Studio(temp)
            def wait():
                until=time.monotonic()+5
                while app.snapshot()['searchJob'] and time.monotonic() < until:
                    time.sleep(.02)
                self.assertFalse(app.snapshot()['searchJob'])
                return app.snapshot()['projects'][0]
            try:
                with patch('video_search.respond',side_effect=answer):
                    app.perform('discover', dict(topic='Теплицы', videos=True))
                    p=wait()
                    self.assertEqual(p['research']['urls'],[URL])
                    first=p['research']['ideas'][0]
                    self.assertEqual(first['url'],'')
                    key=first['key']
                    app.perform('save',dict(id=p['id'],url=f"idea:{p['id']}:{key}",script=first))
                    app.perform('hide',dict(id=p['id'],url=URL,reason='Не по теме'))
                    app.perform('research',dict(id=p['id'],mode='more',force=True))
                    more=wait()
                    self.assertIn(URL,collect.call_args.args[3])
                    self.assertIn(URL,more['hidden'])
                    self.assertEqual(more['research']['urls'],[YT,URL])
                    app.perform('research',dict(id=p['id'],mode='ideas',force=True))
                    final=wait()
                    self.assertEqual(collect.call_count,2)
                    self.assertIn(key,[s['key'] for s in final['research']['ideas']])
                    self.assertEqual(final['research']['ideas'][0]['title'],'Сетка')
                    self.assertEqual(len(final['saved']),1)
                    data=app.file.read_text('utf-8')
                    for value in ('cover-data','test-only','cdninstagram.com'):
                        self.assertNotIn(value,data)
            finally:
                app.close()

