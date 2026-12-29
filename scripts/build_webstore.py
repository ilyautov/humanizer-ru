"""Render Chrome Web Store listings from the real popup and the Russian README."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from playwright.sync_api import Browser, Page, Route, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://localhost/"
SCENES = (
    ("01-edit", "light", "Мария, добрый день!\n\nВ рамках акции доставим заказ бесплатно. "
     "Курьер приедет в пятницу с 14 до 18 часов.\n\nАнна, служба поддержки"),
    ("02-compare", "dark", "Мы можем вернуть деньги до пятницы."),
    ("03-fields", "light", "Здравствуйте, [Имя]!\n\nПодтвердите заказ на сумму [Сумма]. "
     "Курьер приедет в пятницу с 14 до 18 часов.\n\nАнна, служба поддержки"),
    ("04-chat", "dark", "Вот вариант ответа:\n\nМария, мы получили ваш заказ. "
     "Завтра курьер привезёт книги к 15 часам.\n\nХотите, я сделаю короткую версию (до 500 знаков)?"),
)


def serve_local(route: Route) -> None:
    """Keep the frame and the layout on one origin without a web server."""
    url = route.request.url
    path = (ROOT / urlsplit(url).path.lstrip("/")).resolve()
    if url.startswith(ORIGIN) and path.is_relative_to(ROOT) and path.is_file():
        route.fulfill(path=path)
    else:
        route.abort()


def prepare_popup(page: Page, number: int, text: str) -> None:
    popup = page.frame_locator("iframe")
    popup.locator("#text").fill(text)
    popup.locator("#run").click()
    expect(popup.locator("#score")).to_be_visible()
    if number == 1:
        expect(popup.locator("#marked ins")).to_have_text("По")
    elif number == 2:
        popup.locator("#more").click()
        popup.locator("#cmp-toggle").click()
        popup.locator("#after").fill("Мы вернём деньги до пятницы.")
        facts = popup.locator("#cmp-out .comparison-facts")
        expect(facts).to_contain_text("обещанием")
        expect(popup.locator("#cmp-out .cmp-score b")).to_have_text(["100", "100"])
        facts.scroll_into_view_if_needed()
    elif number == 3:
        expect(popup.locator("#apply")).to_have_text("Вписать имя")
    elif number == 4:
        popup.locator("#apply").click()
        expect(popup.locator("#rule")).to_contain_text("последний вопрос")
    page.mouse.move(1, 1)


def capture(browser: Browser, out: Path, name: str, view: str, width: int, height: int,
            theme: str = "light", text: str = "") -> Path:
    page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=theme,
                            locale="ru-RU", reduced_motion="reduce", offline=True)
    page.set_default_timeout(5000)
    page.route("**/*", serve_local)
    page.goto(f"{ORIGIN}assets/webstore/index.html#{view}")
    if text:
        prepare_popup(page, int(view), text)
    for frame in page.frames:
        frame.evaluate("document.fonts.ready")
    path = out / f"{name}.png"
    page.screenshot(path=path, animations="disabled", caret="hide")
    page.close()
    print(path)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium", help="Path to a local Chromium executable")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/webstore")
    args = parser.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    readme = (ROOT / "extension/README.md").read_text(encoding="utf-8")
    description = re.search(r"### Подробное описание\s+```text\n(.+?)\n```", readme, re.S)
    if not description or len(description.group(1)) > 16000:
        raise ValueError("Check the full store description in extension/README.md")
    listing = out / "description-ru.txt"
    listing.write_text(description.group(1) + "\n", encoding="utf-8")
    manifest = json.loads((ROOT / "extension/manifest.json").read_text(encoding="utf-8"))
    summary = out / "summary-ru.txt"
    summary.write_text(manifest["description"] + "\n", encoding="utf-8")
    with sync_playwright() as pw, pw.chromium.launch(executable_path=args.chromium) as browser:
        files = [listing, summary]
        for i, (name, theme, text) in enumerate(SCENES, start=1):
            files.append(capture(browser, out, name, str(i), 1280, 800, theme, text))
        files.append(capture(browser, out, "promo-440x280", "tile", 440, 280))
        files.append(capture(browser, out, "promo-1400x560", "marquee", 1400, 560))
    # Keep listing assets separate from the installable Chrome package.
    archive = out.parent / f"humanizer-ru-store-listing-{manifest['version']}.zip"
    with ZipFile(archive, "w", ZIP_DEFLATED) as z:
        for path in files:
            z.write(path, path.name)
    print(archive)


if __name__ == "__main__":
    main()
