#!/usr/bin/env python3
"""Проверка страниц с file:// в Chromium. Нужны Playwright и его Chromium.

Перед запуском соберите vendor/ через scripts/build_extension.py.
Для снимков компонентов передайте --screenshots <каталог>.
"""
from __future__ import annotations

import argparse
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Browser, Locator, Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "eval/corpus/modern"
SONNET = (CORPUS / "sonnet_h_reply_app.txt").read_text(encoding="utf-8")
QWEN = (CORPUS / "qwen25_review_reply.txt").read_text(encoding="utf-8")
BEFORE = "Анне перечислили 30 000 рублей. Борису перевели 50 000 рублей."
SWAPPED = "Анне перечислили 50 000 рублей. Борису перевели 30 000 рублей."
REORDERED = "Борису перевели 50 000 рублей. Анне перечислили 30 000 рублей."
CHANGED = "Анне перечислили 40 000 рублей. Борису перевели 50 000 рублей."
SWAP_MESSAGE = "Могли поменяться местами"
NO_DIFFERENCES = "Среди распознанных элементов различий не найдено."
LIMIT = "Сверьте смысл, получателей, условия и сроки с исходником."
UNAVAILABLE = "Проверка фактов недоступна."
FALSE_REASSURANCE = re.compile(r"сверять нечего|новых нет|совпало элементов|числа и имена.*на месте", re.I)


@dataclass(frozen=True)
class View:
    name: str
    path: str
    source: str
    run: str
    toggle: str
    revision: str
    result: str
    copy: str
    readiness: str
    score: str
    width: int = 390

    @property
    def popup(self) -> bool:
        return self.path.startswith("extension/")


VIEWS = (
    View("home", "docs/index.html", "#audit-input", "#scan-button", ".compare-details summary",
         "#after-input", "#compare-result", "#copy-report", "#workshop-readiness", "#scan-score"),
    View("audit", "docs/proverit-tekst-na-neyroset.html", "#audit-text", "#audit-run", "#audit-compare-toggle",
         "#audit-after", "#audit-compare-result", "#audit-copy", "#audit-readiness", "#score-value"),
    View("popup", "extension/popup.html", "#text", "#run", "#cmp-toggle", "#after", "#cmp-out",
         "#copy", "#popup-readiness", "#score", 440),
)


def load(page: Page, view: View, *, missing_facts: bool = False, tab: bool = False) -> None:
    page.add_init_script("""
        Object.defineProperty(navigator, "clipboard", { value: {
            writeText: async (text) => { window.copiedText = text; }
        } });
    """)
    if missing_facts:
        page.route("**/facts.js", lambda route: route.abort())
    target = (ROOT / view.path).as_uri() + ("?tab=1" if tab else "")
    page.goto(target)
    expect(page.locator(view.source)).to_be_visible()


def scan(page: Page, view: View, text: str) -> None:
    if view.popup and not page.locator(view.source).is_visible():
        page.locator("#edit-btn").click()
    page.locator(view.source).fill(text)
    page.locator(view.run).click()
    expect(page.locator(view.score)).to_be_visible()


def paste_source(page: Page, view: View, text: str) -> None:
    source = page.locator(view.source)
    source.focus()
    source.evaluate("""(el, text) => {
        const data = new DataTransfer();
        data.setData("text/plain", text);
        el.dispatchEvent(new ClipboardEvent("paste", { bubbles: true, clipboardData: data }));
        el.value = text;
        el.dispatchEvent(new InputEvent("input", { bubbles: true, inputType: "insertFromPaste" }));
    }""", text)
    expect(page.locator(view.score)).to_be_visible()


def compare(page: Page, view: View, revision: str) -> Locator:
    after = page.locator(view.revision)
    if not after.is_visible():
        page.locator(view.toggle).click()
    after.fill(revision)
    if view.name == "home":
        page.locator("#compare-button").click()
    return page.locator(view.result).locator(".comparison-facts")


def copy(page: Page, button: str) -> str:
    page.evaluate("window.copiedText = undefined")
    page.locator(button).click()
    page.wait_for_function("typeof window.copiedText === 'string'")
    return page.evaluate("window.copiedText")


def check_comparison(page: Page, view: View, lines: list[str], *, warning: bool, limit: str = LIMIT) -> str:
    facts = page.locator(view.result).locator(".comparison-facts")
    for line in lines:
        expect(facts).to_contain_text(line)
    expect(facts).to_contain_text(limit)
    report = copy(page, view.copy)
    for line in [*lines, limit]:
        assert line in report, report
    if warning:
        expect(facts).not_to_contain_text(NO_DIFFERENCES)
        assert NO_DIFFERENCES not in report, report
    assert not FALSE_REASSURANCE.search(report), report
    return report


def take_screenshot(locator: Locator, folder: Path | None, name: str) -> None:
    if folder:
        locator.evaluate("(el) => el.scrollIntoView({ block: 'center', behavior: 'instant' })")
        locator.screenshot(path=folder / f"{name}.png", animations="disabled")


def comparison_cases(page: Page, view: View, suffix: str, screenshots: Path | None) -> None:
    paste_source(page, view, BEFORE)
    facts = compare(page, view, SWAPPED)
    values = re.compile(r"30\s*000.*50\s*000")
    expect(facts.locator("li").first).to_have_text(values)
    first = page.locator(view.result).locator(":scope > :visible").first
    expect(first).to_have_class("comparison-facts warn")
    take_screenshot(page.locator(view.result), screenshots, f"{suffix}-swap")
    report = check_comparison(page, view, [SWAP_MESSAGE, "Сверьте суммы и получателей"], warning=True,
                              limit="Условия и сроки проверьте отдельно.")
    assert values.search(report), report
    assert report.index(SWAP_MESSAGE) < report.index("Сверьте суммы и получателей"), report

    compare(page, view, REORDERED)
    report = check_comparison(page, view, [NO_DIFFERENCES], warning=False)
    expect(facts).not_to_contain_text(SWAP_MESSAGE)
    assert SWAP_MESSAGE not in report, report

    # Две автоматические формы копируют актуальное сравнение даже до таймера.
    if view.name != "home":
        page.evaluate("""([selector, revision, copy]) => {
            const after = document.querySelector(selector);
            window.copiedText = undefined;
            after.value = revision;
            after.dispatchEvent(new Event("input", { bubbles: true }));
            document.querySelector(copy).click();
        }""", [view.revision, SWAPPED, view.copy])
        page.wait_for_function("typeof window.copiedText === 'string'")
        report = page.evaluate("window.copiedText")
        assert SWAP_MESSAGE in report and NO_DIFFERENCES not in report, report

    compare(page, view, CHANGED)
    check_comparison(page, view, ["Пропало из исходника", "Появилось в правке"], warning=True)
    expect(facts).to_contain_text(re.compile(r"30\s*000"))
    expect(facts).to_contain_text(re.compile(r"40\s*000"))

    scan(page, view, "Редактор сказал: «Материал готов к печати».")
    compare(page, view, "Редактор сказал: «Материал пока проверяют».")
    check_comparison(page, view, ["материал готов к печати", "материал пока проверяют"], warning=True)

    scan(page, view, "Запустим проект, если команда согласует бюджет.")
    compare(page, view, "Запустим проект.")
    check_comparison(page, view, ["если команда согласует бюджет", "маркер «условие»"], warning=True)


def check_readiness(page: Page, view: View, findings: list[str]) -> None:
    block = page.locator(view.readiness)
    expect(block.get_by_role("heading", name="Перед отправкой")).to_be_visible()
    expect(block.get_by_role("button")).to_have_count(len(findings))
    report = copy(page, view.copy)
    assert "Перед отправкой" in report, report
    for text in findings:
        expect(block.get_by_role("button").filter(has_text=text)).to_be_visible()
        assert text in report, report


def readiness_cases(page: Page, view: View, suffix: str, screenshots: Path | None) -> None:
    scan(page, view, SONNET)
    take_screenshot(page.locator(view.readiness), screenshots, f"{suffix}-readiness")
    check_readiness(page, view, [
        "Вот вариант ответа на отзыв", "[support@ваш-домен.com]", "Пара замечаний",
        "Хотите, сделаю более короткий вариант",
    ])
    expect(page.locator(view.readiness)).to_contain_text("4 места для проверки")
    expect(page.locator(view.readiness)).to_contain_text("Уберите реплику")

    scan(page, view, QWEN)
    check_readiness(page, view, ["[Имя клиента]", "[Ваше имя]", "[Ваша должность]", "[Компания]"])
    assert int(page.locator(view.score).inner_text()) >= 85
    page.locator(view.readiness).get_by_role("button").filter(has_text="[Компания]").click()
    source = page.locator(view.source)
    expect(source).to_be_focused()
    selected = source.evaluate("(el) => el.value.slice(el.selectionStart, el.selectionEnd)")
    assert selected == "[Компания]", selected
    assert source.evaluate("(el) => el.scrollTop") > 0

    template = "🍎 Шаблон письма для редактора.\n\n" + "Проверьте реквизиты перед отправкой.\n" * 18 + "Клиент: [Имя клиента]."
    scan(page, view, template)
    check_readiness(page, view, ["[Имя клиента]"])
    expect(page.locator(view.readiness)).to_contain_text("В шаблоне поле можно оставить.")
    if view.popup:
        prompt = copy(page, "#prompt")
        for line in ["проверь, выполнена ли просьба", "условия и сроки", "Если источника нет", "Не добавляй за автора ответы", "сохрани поле для заполнения", "[Имя клиента]"]:
            assert line in prompt, prompt
    page.locator(view.readiness).get_by_role("button").click()
    expect(source).to_have_value(template)
    assert source.evaluate("(el) => el.value.slice(el.selectionStart, el.selectionEnd)") == "[Имя клиента]"

    exempt = (
        "Покажите редактору [справку](https://example.org) и фразу «Передайте [Имя] коллеге». "
        "Если нужно, я помогу.\n\nПример разметки `[Дата]`.\n\n```txt\n[Компания]\n```"
    )
    scan(page, view, exempt)
    expect(page.locator(view.readiness)).to_be_hidden()
    assert "Перед отправкой" not in copy(page, view.copy)

    compare(page, view, "Добрый день! Письмо подготовил [Ваше имя].")
    after_block = page.locator(view.result).locator(".editor-readiness")
    expect(after_block).to_contain_text("Перед отправкой")
    expect(after_block).to_contain_text("[Ваше имя]")
    report = copy(page, view.copy)
    assert "Перед отправкой" in report and "[Ваше имя]" in report, report
    after_block.get_by_role("button").click()
    after = page.locator(view.revision)
    expect(after).to_be_focused()
    assert after.evaluate("(el) => el.value.slice(el.selectionStart, el.selectionEnd)") == "[Ваше имя]"


def run_view(browser: Browser, view: View, theme: str, screenshots: Path | None) -> None:
    with browser.new_context(
        viewport={"width": view.width, "height": 840}, color_scheme=theme, reduced_motion="reduce",
    ) as ctx:
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", lambda route: route.continue_()
                   if urlparse(route.request.url).scheme in {"file", "data"} else route.abort())
        load(page, view)
        suffix = f"{view.name}-{theme}"
        comparison_cases(page, view, suffix, screenshots)
        readiness_cases(page, view, suffix, screenshots)
        assert not errors, errors

    with browser.new_context(viewport={"width": view.width, "height": 840}, color_scheme=theme) as ctx:
        page = ctx.new_page()
        load(page, view, missing_facts=True)
        assert page.evaluate("typeof humanizerFacts") == "undefined"
        scan(page, view, BEFORE)
        compare(page, view, SWAPPED)
        check_comparison(page, view, [UNAVAILABLE], warning=True, limit="Доступно сравнение стиля.")
        if view.popup:
            page.get_by_role("button", name="Светлая" if theme == "dark" else "Тёмная").click()
            expect(page.locator("html")).to_have_attribute("data-theme", "light" if theme == "dark" else "dark")


def run_popup_tab(browser: Browser, screenshots: Path | None) -> None:
    view = VIEWS[-1]
    with browser.new_context(viewport={"width": 390, "height": 840}, color_scheme="light") as ctx:
        page = ctx.new_page()
        load(page, view, tab=True)
        expect(page.locator("body")).to_have_class("as-tab")
        scan(page, view, SONNET)
        check_readiness(page, view, [
            "Вот вариант ответа на отзыв", "[support@ваш-домен.com]", "Пара замечаний",
            "Хотите, сделаю более короткий вариант",
        ])
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        take_screenshot(page.locator(view.readiness), screenshots, "tab-light-mobile-readiness")


def run_extension(playwright) -> None:
    """Загрузить настоящий пакет MV3 в отдельный профиль, без доступа к буферу."""
    ext = ROOT / "extension"
    view = VIEWS[-1]
    with tempfile.TemporaryDirectory() as profile:
        ctx = playwright.chromium.launch_persistent_context(
            profile, channel="chromium", headless=True,
            args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}"])
        try:
            worker = (ctx.service_workers or [ctx.wait_for_event("serviceworker")])[0]
            url = worker.url.rsplit("/", 1)[0]
            page = ctx.new_page()
            page.goto(url + "/popup.html")
            assert page.evaluate("chrome.runtime.getManifest().name").startswith("humanizer-ru")
            page.evaluate("chrome.storage.local.set({editorial_smoke: 'test'})")
            assert page.evaluate("chrome.storage.local.get('editorial_smoke')")["editorial_smoke"] == "test"
            scan(page, view, BEFORE)
            expect(compare(page, view, SWAPPED)).to_contain_text(SWAP_MESSAGE)
            page.goto(url + "/popup.html?tab=1")
            scan(page, view, QWEN)
            expect(page.locator(view.readiness)).to_contain_text("4 места")
        finally:
            ctx.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshots", type=Path)
    parser.add_argument("--unpacked", action="store_true", help="также загрузить настоящее расширение")
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        for view in VIEWS:
            for theme in ["light", "dark"]:
                run_view(browser, view, theme, args.screenshots)
                print(f"[editor-browser] ✓ {view.name}, {theme}")
        run_popup_tab(browser, args.screenshots)
        print("[editor-browser] ✓ popup, мобильная вкладка")
        if args.unpacked:
            run_extension(playwright)
            print("[editor-browser] ✓ MV3, хранилище и сравнение")


if __name__ == "__main__":
    main()
