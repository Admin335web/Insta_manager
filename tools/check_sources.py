"""Проба открытых источников на стандартном каталоге. Пользовательские данные не читаются."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import sys

from projects import initial
from sources import search


def check(project):
    rows, logs, _ = search(project)
    unique = {r["url"]: r for r in rows}
    counts = Counter(r["source"] for r in unique.values())
    views = sum(r.get("views") is not None for r in unique.values())
    print(project["name"], "· уникальных", len(unique), "· со счётчиком", views, dict(counts))
    for source, result in logs:
        print(" ", source, "·", result)
    return bool(unique)


def main():
    with ThreadPoolExecutor(max_workers=2) as pool:
        ok = list(pool.map(check, initial()["projects"]))
    print("Есть результаты в проектах", sum(ok), "из", len(ok))
    return 0 if all(ok) else 1


if __name__ == "__main__":
    sys.exit(main())
