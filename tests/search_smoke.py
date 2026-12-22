"""Check a clean live-mode page without touching any external API or credentials."""
from pathlib import Path
import tempfile
from datetime import date, timedelta
import threading
from unittest.mock import patch
from playwright.sync_api import sync_playwright, expect
from studio import make_server


def sample(subject, market, old, public, report):
    assert subject == 'Садовые центры' and market == 'Осло'
    report("Проверяем ссылки", 1, 2)
    label = 'second' if old else 'new_nursery'
    return dict(profiles=[dict(name="Example Garden", location="Осло", reason="Садовый центр",
                    source="https://nursery.example/", profile="https://www.instagram.com/"+label+"/",
                    username=label, evidence="site")], checked=1, provider="api")


def run():
    with tempfile.TemporaryDirectory() as tmp, patch('previews.find_photo',return_value=None), patch('workbench.key',return_value='test-only'), \
            patch('workbench.discover',side_effect=sample) as requests, make_server(0, tmp) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel='chrome',headless=True)
                page=browser.new_page(viewport={"width":1280,"height":810})
                errors=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.set_default_timeout(7800)
                page.goto("http://"+server.addr+"/")
                expect(page.locator("#subject")).to_be_empty()

                def fits(section):
                    for w in [1440, 1120, 1024, 940, 768, 720, 690, 390, 360, 320]:
                        page.set_viewport_size({"width":w,"height":844})
                        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), (section,w)
                    page.set_viewport_size({"width":1280,"height":810})

                def click(name):
                    page.get_by_role("button",name=name,exact=True).click()

                fits('start')
                expect(page.locator('#with-films')).to_be_checked()
                page.locator('#with-films').uncheck()
                page.locator('.suggestions button').first.click()
                expect(page.locator("#subject")).to_have_value('Студии керамики')
                expect(page.locator("#place")).to_have_value('Киото, Япония')
                assert requests.call_count==0
                assert page.evaluate("document.fonts.ready.then(()=>document.fonts.check('15px Golos Text','Поиск'))")
                expect(page.locator(".profile-line")).to_have_count(0)
                expect(page.locator("body")).not_to_contain_text("DeckWOOD")
                page.locator("#subject").fill('Садовые центры')
                page.locator("#place").fill('Осло')
                page.locator("#subject").press('Enter')
                expect(page.locator(".handle")).to_have_text("@new_nursery")
                page.get_by_role("button", name="Найти аккаунты").click()
                expect(page.get_by_text("Открыли сохранённые результаты",exact=False)).to_be_visible()
                assert requests.call_count==1
                page.get_by_role("button", name="Найти ещё").click()
                expect(page.locator(".profile-line")).to_have_count(2)
                fits('profiles')
                click('Подробнее о @new_nursery')
                expect(page.locator('#dialogTitle')).to_have_text('@new_nursery')
                page.keyboard.press('ArrowRight')
                expect(page.locator('#dialogTitle')).to_have_text('@second')
                fits('detail')
                page.keyboard.press('Escape')
                click('Список')
                expect(page.locator('.profile-lines.rows')).to_be_visible()
                fits('list')
                page.reload()
                expect(page.locator('.profile-lines.rows')).to_be_visible()
                click('Карточки')
                expect(page.locator('.profile-lines.tiles')).to_be_visible()
                page.locator('#city-select').select_option(label='Осло')
                expect(page.locator('.profile-line')).to_have_count(2)
                click('Сбросить')
                page.locator('[data-order="username"]').click()
                expect(page.locator('.handle').first).to_have_text('@new_nursery')
                page.locator('[data-order="username"]').click()
                expect(page.locator('.handle').first).to_have_text('@second')
                page.set_viewport_size({"width":759,"height":671})
                click('Фильтр по результатам')
                page.locator('#filter-text').fill('@new')
                expect(page.locator('.profile-line')).to_have_count(1)
                fits('filter')
                page.locator('#filter-text').fill('zzz')
                expect(page.locator('#csv-profiles')).to_be_disabled()
                page.locator('#filter-text').press('Escape')
                expect(page.locator('.profile-line')).to_have_count(2)
                page.get_by_role("button",name="Исключить @new_nursery").click()
                expect(page.get_by_role("button",name="В списке 1")).to_be_visible()
                page.reload()
                page.get_by_role("button",name="В списке 1").click()
                expect(page.locator(".profile-line")).to_have_count(1)
                with page.expect_download() as d:
                    page.get_by_role("button",name="Скачать CSV").click()
                f=Path(tmp)/"profiles.csv"
                d.value.save_as(f)
                csv=f.read_text("utf-8-sig")
                assert 'second' in csv and 'new_nursery' not in csv
                click('Ролики')
                expect(page.locator(".reel-account")).to_have_count(1)
                expect(page.locator(".reel-account")).to_have_attribute("href","https://www.instagram.com/second/reels/")
                fits('reels without data')
                click('Идеи')
                fits('ideas')
                click('Источники')
                expect(page.locator('#handles')).to_have_value('second')
                for section in page.locator('.settings-form summary').all():
                    section.click()
                fits('sources')
                # Build a local set with one high performer and one unknown view count.
                sample_date=(date.today()-timedelta(days=20)).isoformat()
                rows=[dict(title='Пример',author='example',date=sample_date,
                     url=f'https://www.instagram.com/reel/Sample{i:03d}/',
                     views=('8000' if i==11 else '1000') if i else '') for i in range(12)]
                server.app.perform('import',{'id':server.app.snapshot()['selected'],'records':rows})
                page.reload()
                click('Ролики')
                expect(page.locator('.clip-row')).to_have_count(12)
                expect(page.locator('.clip-row .outperform')).to_have_text('8× к норме')
                expect(page.locator('.clip-metrics').filter(has_text='—')).to_have_count(1)
                fits('reels with data')
                click('Выше нормы 1')
                expect(page.locator('.clip-row')).to_have_count(1)
                expect(page.locator('.clip-metrics .outperform')).to_have_text('8× к норме')
                click('Все ролики 12')
                expect(page.locator('.clip-row')).to_have_count(12)
                page.set_viewport_size({"width":360,"height":844})
                click('История поиска')
                page.locator('dialog .past-query').first.click()
                expect(page.locator('.profile-line')).to_have_count(2)
                page.get_by_role("button",name="Новый поиск").click()
                expect(page.locator("#subject")).to_be_empty()
                assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
                assert not errors and requests.call_count==2,errors
                # Use a new search and stub both paid actions. Verify the full path to a saved script.
                from tests.test_research import reel, story
                from video_search import parse_script
                first=reel()
                first['proof']=dict(kind='cover',quote='Making mugs',visual='Кружка на круге',subject='Лепка кружки')
                other=dict(first,url='https://www.instagram.com/reel/Second12345/',likes=120,approximate=[])
                plan=dict(parse_script(story()),url=first['url'])
                with patch('workbench.research',return_value=([first,other],[plan],'')) as videos, \
                        patch('workbench.discover',return_value=dict(profiles=[],checked=0,provider='api')), \
                        patch('storyboards.key',return_value='test-only'), \
                        patch('storyboards.write_script',return_value=parse_script(story())) as writer, \
                        patch('storyboards.illustrate',return_value=b'jpeg-test') as painter:
                    page.locator('#with-films').check()
                    page.locator('#subject').fill('Мастерские керамики')
                    click('Собрать подборку')
                    expect(page.locator('.film-strip')).to_be_visible(timeout=14000)
                    expect(page.locator('.profile-line')).to_have_count(1)
                    click('Ролики')
                    expect(page.locator('.chart-group h3')).to_contain_text('Лайки')
                    expect(page.locator('.chart-group li')).to_have_count(2)
                    fits('video ranking')
                    click('Идеи')
                    click('Открыть сценарий')
                    expect(page.locator('#shot1')).to_have_value('Действие 1')
                    click('Другой сценарий')
                    expect(page.locator('#story-editor fieldset')).to_be_enabled()
                    server.app.boards.last=0  # Mocked text response takes less than two seconds.
                    click('Нарисовать 4 кадра')
                    expect(page.locator('.frame-image')).to_have_count(4)
                    fits('illustrations')
                    page.locator('#voice0').fill('Первая реплика')
                    with page.expect_download() as download:
                        click('Скачать сценарий')
                    path=Path(tmp)/'script.html'
                    download.value.save_as(path)
                    exported=path.read_text('utf8')
                    assert 'Первая реплика' in exported and 'data:image/jpeg;base64' in exported
                    click('Взять в работу')
                    expect(page.locator('.saved-pitch')).to_have_count(1)
                    page.reload()
                    click('Идеи')
                    click('Изменить')
                    expect(page.locator('#voice0')).to_have_value('Первая реплика')
                    expect(page.locator('.frame-image')).to_have_count(4)
                    page.locator('#shot0').fill('Новое действие')
                    expect(page.locator('#picture-warning')).to_be_visible()
                    page.keyboard.press('Escape')
                    click('Новый сценарий')
                    expect(page.locator('#sTitle')).to_be_visible()
                    assert not errors and painter.call_count==writer.call_count==videos.call_count==1,errors
                browser.close()
        finally:
            server.shutdown()
            server.app.close()
    print("Discovery, list, cache, export, persistence and mobile layout passed.")


if __name__=='__main__':
    run()
