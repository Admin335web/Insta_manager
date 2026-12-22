"""Создать автономную страницу и ZIP с файлом запуска в корне."""
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]


def portable():
    body = (ROOT / "index.html").read_text("utf-8")
    css = (ROOT / "web/studio.css").read_text("utf-8")
    # The one-file offline archive uses the original system face.
    css = re.sub(r'@font-face\s*\{[^}]*\}', '', css)
    body = body.replace('<link rel="stylesheet" href="web/studio.css">', f"<style>{css}</style>")
    scripts = []
    for rel in re.findall(r'<script defer src="(web/[^"]+)"></script>', body):
        source = (ROOT / rel).read_text("utf-8")
        if "</script" in source.lower():
            raise ValueError(f"Проверьте встроенный код {rel}.")
        scripts.append("<script>\n" + source + "\n</script>")
    if not scripts:
        raise ValueError("Не найдены скрипты.")
    body = re.sub(r'<script defer src="web/[^"]+"></script>', "", body)
    return body.replace("</body>", "\n".join(scripts) + "\n</body>")


def build(destination):
    destination.mkdir(exist_ok=True, parents=True)
    (destination / "Instagramolog.html").write_text(portable(), "utf-8")
    files = ["START.cmd", "CONNECT.cmd", "app_access.py", "workbench.py", "video_search.py", "storyboards.py", "discovery.py", "previews.py", "web/discover.js", "web/research.js", "web/storyboard.js", "index.html", "projects.py", "sources.py", "studio.py",
             "README.md", "ROADMAP.md", "diagnostics/__init__.py",
             "diagnostics/stage0.py", "diagnostics/accounts.csv",
             "web/app.js", "web/editor.js", "web/examples.js", "web/feed.js",
             "web/ideas.js", "web/import.js", "web/local.js", "web/metrics.js",
             "web/settings.js", "web/studio.css", "web/golos-latin.woff2",
             "web/golos-latin-ext.woff2", "web/golos-cyrillic.woff2", "web/Golos-OFL.txt", "docs/USER_GUIDE.md",
             "docs/INSTAGRAM.md", "docs/DEVELOPMENT.md"]
    archive = destination / "Instagramolog-Windows.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as zipfile:
        for rel in files:
            data = (ROOT / rel).read_bytes()
            if rel.endswith(".cmd"):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            zipfile.writestr(rel, data)
    with ZipFile(archive) as zipfile:
        if zipfile.testzip() is not None:
            raise OSError("Проверка ZIP не прошла.")
    print(destination)


if __name__ == "__main__":
    build(ROOT / "dist")
