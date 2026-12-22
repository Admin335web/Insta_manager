"""Check topic results, evidence boundaries, feedback and script retention in a local browser."""
from pathlib import Path
import tempfile
import threading
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect

from studio import make_server
from tests.test_topics import clip, hit, scenario, URL, YT
from video_search import parse_script


def make_plan(title, hook, link=''):
    plan=parse_script(scenario(title,hook=hook))
    plan['shots'][0]='Камера у земли. Колесо тачки упирается в перекладину у входа.'
    return dict(plan, url=link, format='Проверка на месте', audience='Те, кто выбирает размер теплицы',
                why='Человек, который возит грунт, захочет проверить свой проход до покупки.',
                payoff='Покажите на рулетке, сколько места осталось для рук.')


def run(output=None):
    with tempfile.TemporaryDirectory() as tmp, patch('workbench.key',return_value='test-only'), \
            patch('previews.find_photo',return_value=None), make_server(0,tmp) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel='chrome',headless=True)
                page=browser.new_page(viewport=dict(width=1280,height=810))
                page.route('https://**/*',lambda route:route.abort())
                page.set_default_timeout(9000)
                errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                def view(name):
                    for w in [1280,850,620,390,320]:
                        page.set_viewport_size(dict(width=w,height=845))
                        if output and w in (1280,390):
                            page.screenshot(path=str(Path(output)/f'{name}-{w}.png'))
                        assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth'),(name,w)
                    page.set_viewport_size(dict(width=1280,height=810))
                def click(name):
                    page.get_by_role('button',name=name,exact=True).click()
                page.goto('http://'+server.addr+'/')
                expect(page.locator('#subject')).to_be_empty()
                view('start')
                page.locator('#subject').fill('Теплицы')
                relevant=clip(proof=hit())
                caption=clip(url=YT,source='YouTube',provider='youtube',likes=None,author='Test author',
                             title='Сборка теплицы из поликарбоната',proof=hit(match='caption',kind='caption',visual='',
                             quote='Собираем теплицу',subject='Как собрать теплицу'))
                relevant['proof']['kind']='cover'
                relevant['proof']['visual']='В прозрачной крыше теплицы видна открытая форточка'
                first=make_plan('Поместится ли тачка в новой теплице?', 'А руки пройдут?')
                second=make_plan('Дверь открывается наружу', 'Кто тут застрял?',URL)
                third=make_plan('Проверка прохода', 'Вдвоём разойдёмся?')
                with patch('workbench.discover',return_value=dict(profiles=[],provider='api',checked=3)), \
                        patch('workbench.research',side_effect=[([relevant,caption],[first,second],''),([],[third],''),([],[],'')]) as searches:
                    click('Собрать подборку')
                    expect(page.locator('.spotlight')).to_contain_text(first['hook'])
                    view('results')
                    click('Открыть сценарий')
                    expect(page.locator('#shot0')).to_have_value(first['shots'][0])
                    page.keyboard.press('Escape')
                    click('Ролики')
                    expect(page.locator('.clip-row')).to_have_count(1)
                    expect(page.locator('.clip-row .video-info')).to_have_attribute('href',URL)
                    view('clips')
                    click('Только текст 1')
                    expect(page.locator('.clip-row .video-info')).to_have_attribute('href',YT)
                    expect(page.locator('.chart-group')).to_have_count(0)
                    click('Идеи')
                    expect(page.locator('.pitch-plan')).to_have_count(2)
                    view('ideas')
                    click('Ещё сценарии')
                    expect(page.locator('.pitch-plan')).to_have_count(3)
                    assert searches.call_args.args[0]['_task']=='ideas'
                    click('Ролики')
                    click('Не по теме')
                    expect(page.locator('.clip-row')).to_have_count(0)
                    click('Идеи')
                    expect(page.locator('.pitch-plan')).to_have_count(2)
                    click('Найти ещё ролики')
                    expect(page.locator('.evidence-selector')).to_be_visible()
                    expect(page.locator('.lookup-busy')).to_have_count(0)
                    assert searches.call_args.args[0]['_task']=='more'
                    assert not errors, errors
                browser.close()
        finally:
            server.shutdown()
            server.app.close()
    print('Topic workspace, mobile widths, sources, hiding and continued search passed.')


if __name__=='__main__':
    run()
