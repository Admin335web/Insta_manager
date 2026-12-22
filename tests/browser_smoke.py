"""Сквозной тест с отдельной временной папкой и локальной картинкой."""
from pathlib import Path
import tempfile
import threading

from playwright.sync_api import sync_playwright, expect
from studio import make_server
from tools.pack import ROOT, portable


def check(page, root, tmp):
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.set_default_timeout(8000)
    page.goto(root)
    expect(page.locator(".card")).to_have_count(8)
    page.locator("#originFilter").select_option("network")
    expect(page.locator(".card")).to_have_count(0)
    page.locator("#originFilter").select_option("")
    page.get_by_role("button", name="Instagram", exact=True).click()
    expect(page.locator(".card")).to_have_count(2)
    page.get_by_role("button", name="План на неделю").click()
    expect(page.locator("dialog .listrow")).to_have_count(5)
    page.get_by_role("button", name="Закрыть", exact=True).click()
    page.locator(".card").first.get_by_role("button", name="Сценарий").click()
    page.locator("#sTitle").fill("Съёмка выходного дня")
    page.get_by_role("button", name="Взять в работу").click()
    expect(page.locator("dialog")).not_to_be_visible()
    page.reload()
    page.get_by_role("button", name="Идеи", exact=True).click()
    expect(page.get_by_text("Съёмка выходного дня")).to_be_visible()
    page.locator("#app").get_by_role("button", name="Монтаж", exact=True).click()
    picture = tmp / "scene.svg"
    picture.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="300" height="600">'
                       '<rect width="300" height="600" fill="#445566"/>'
                       '<circle cx="140" cy="290" r="80" fill="#bada55"/></svg>', "utf-8")
    page.locator("#files").set_input_files(str(picture))
    page.locator("#seconds0").fill("1")
    page.locator("#rights").check()
    with page.expect_download(timeout=20000) as response:
        page.get_by_role("button", name="Сохранить видео").click()
    download = response.value
    assert download.suggested_filename.endswith((".mp4", ".webm"))
    artifact = tmp / download.suggested_filename
    download.save_as(artifact)
    head = artifact.read_bytes()[:32]
    assert artifact.stat().st_size > 500 and (b"ftyp" in head or head[:4] == bytes.fromhex("1a45dfa3"))
    print("Видео", artifact.suffix, artifact.stat().st_size)
    page.locator("#files").set_input_files(str(artifact))
    expect(page.get_by_text(artifact.name, exact=True)).to_be_visible()
    assert page.evaluate("[assets[0].el.videoWidth, assets[0].el.videoHeight]") == [1080, 1920]

    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_role("button", name="Обзор", exact=True).click()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.get_by_role("button", name="Новый проект").click()
    page.locator("#newtopic").fill("Керамика")
    page.get_by_role("button", name="Создать и найти").click()
    expect(page.locator(".cap")).to_have_text("Керамика")
    page.get_by_role("button", name="Добавить ссылку").first.click()
    page.get_by_role("button", name="Импорт CSV").click()
    csv = tmp / "videos.csv"
    csv.write_text("url;author;views\nhttps://instagram.com/reel/abcd1234/;demo;5678\n", "utf-8")
    page.locator("#batch").set_input_files(str(csv))
    page.get_by_role("button", name="Импортировать").click()
    expect(page.locator(".card")).to_have_count(1)
    page.get_by_role("button", name="Идеи", exact=True).click()
    expect(page.get_by_text("Съёмка выходного дня")).to_have_count(0)
    page.locator(".tabs").get_by_role("button", name="Источники").click()
    page.locator("#minViews").fill("4500")
    page.get_by_role("button", name="Сохранить настройки").click()
    expect(page.locator(".card")).to_have_count(1)
    assert not errors, errors


def check_files(browser, tmp):
    standalone = tmp / "Instagramolog.html"
    standalone.write_text(portable(), "utf-8")
    for document in (ROOT / "index.html", standalone):
        page = browser.new_page()
        page.route("https://**/*", lambda route: route.abort())
        page.goto(document.as_uri())
        expect(page.locator(".card")).to_have_count(8)
        page.locator(".card").first.get_by_role("button", name="Сценарий").click()
        page.get_by_role("button", name="Взять в работу").click()
        expect(page.locator("dialog")).not_to_be_visible()
        page.reload()
        page.get_by_role("button", name="Идеи", exact=True).click()
        expect(page.locator("#app .listrow")).to_have_count(1)
        page.close()


def main():
    with tempfile.TemporaryDirectory() as temp, make_server(0, temp, offline=True) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(channel="chrome", headless=True,
                                             args=["--disable-accelerated-video-encode"])
                try:
                    check(browser.new_page(), "http://" + server.addr + "/", Path(temp))
                    check_files(browser, Path(temp))
                finally:
                    browser.close()
        finally:
            server.shutdown()
            server.app.close()
    print("Браузерная проверка пройдена")


if __name__ == "__main__":
    main()
