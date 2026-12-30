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
MORTGAGE = (CORPUS / "haiku_explain_mortgage.txt").read_text(encoding="utf-8")
TWO_DASHES = "День <b>первый</b> — вторник. День второй — среда."
OFFER = ("Хотите, чтобы я развернул эту идею дальше, или изменил тон/акцент? "
         "Могу сделать более техническим, более саркастичным или более практичным.")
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


LETTER = (
    "Здравствуйте, [Имя]!\n\nМы собрали ваш заказ. Курьер привезёт его в пятницу с 14 до 18 часов."
    "\n\nСтоит отметить, что в рамках акции доставка бесплатная.\n\nАнна, служба поддержки"
)


def popup_menu(page: Page) -> None:
    if not page.locator("#tools").is_visible():
        page.locator("#more").click()
    elif not page.locator("#options").is_visible():
        page.locator("#back").click()


def close_tools(page: Page) -> None:
    if page.locator("#tools").is_visible():
        page.locator("#close-tools").click()


def show_details(page: Page, view: View) -> None:
    if view.popup:
        close_tools(page)
        page.locator("#why-toggle").click()


def check_layout(page: Page) -> None:
    assert page.evaluate("""() => {
        const paper = document.getElementById("marked");
        const panel = document.getElementById("desk").getBoundingClientRect();
        return document.documentElement.scrollWidth === innerWidth &&
            document.body.getBoundingClientRect().bottom <= innerHeight && scrollY === 0 &&
            paper.scrollWidth <= paper.clientWidth && panel.bottom <= innerHeight &&
            document.getElementById("original").getBoundingClientRect().bottom <= innerHeight;
    }""")


def assert_selection_visible(source: Locator, selected: str) -> None:
    """Сравниваем границы выбора с реальными смещениями видимых символов."""
    expect(source).to_be_focused()
    result = source.evaluate("""async el => {
        await new Promise(requestAnimationFrame);
        const box = el.getBoundingClientRect();
        const offset = y => document.caretPositionFromPoint(box.left + 30, y).offset;
        return {
            first: offset(box.top + 12), last: offset(box.bottom - 12),
            start: el.selectionStart, end: el.selectionEnd,
            text: el.value.slice(el.selectionStart, el.selectionEnd)
        };
    }""")
    assert result["text"] == selected, result
    assert result["first"] <= result["start"] < result["end"] <= result["last"], result


def middle_selection(page: Page, view: View) -> None:
    before = "Время уточним в пятницу.\n" * 75
    after = "Письмо отправлено.\n" * 75
    scan(page, view, before + "В рамках договора всё согласовано.\n" + after)
    page.locator("#marked mark").filter(has_text="В рамках").click()
    page.locator("#apply").click()
    assert_selection_visible(page.locator(view.source), "В рамках")
    template = before.replace("\n", " ") + "Клиент [Имя]. " + after.replace("\n", " ")
    scan(page, view, template)
    show_details(page, view)
    page.locator(view.readiness).get_by_role("button").filter(has_text="[Имя]").click()
    assert_selection_visible(page.locator(view.source), "[Имя]")
    scan(page, view, BEFORE)
    compare(page, view, template)
    page.locator(view.result).locator(".editor-readiness button").filter(has_text="[Имя]").click()
    assert_selection_visible(page.locator(view.revision), "[Имя]")


def language_after_accept(page: Page, view: View) -> None:
    for template in ("[Имя]", "Hi [Имя]!", "Привет, [Имя]!"):
        scan(page, view, template)
        page.locator("#apply").click()
        field = page.locator("#field")
        field.fill("Alex")
        field.press("Enter")
        revised = template.replace("[Имя]", "Alex")
        if template.startswith("Привет"):
            expect(page.locator("#score")).to_be_visible()
            assert copy(page, "#copy-text") == revised
            continue
        expect(page.locator("#score")).to_be_hidden()
        expect(page.locator("#run-hint")).to_contain_text("кириллицы")
        expect(page.locator(view.source)).to_have_value(revised)
        page.locator("#undo").click()
        expect(page.locator("#marked")).to_have_text(template)
        expect(page.locator("#score")).to_be_visible()
        page.locator("#redo").click()
        expect(page.locator("#score")).to_be_hidden()
        expect(page.locator(view.source)).to_have_value(revised)


def field_draft(page: Page, view: View) -> None:
    scan(page, view, LETTER)
    page.locator("#apply").click()
    page.locator("#field").fill("Светлана")
    expect(page.locator("#more")).to_be_disabled()
    expect(page.locator("#why-toggle")).to_be_disabled()
    assert copy(page, "#copy-text") == LETTER
    expect(page.locator("#field")).to_have_value("Светлана")
    page.locator("#keep").click()
    expect(page.locator("#more")).to_be_enabled()
    expect(page.locator("#why-toggle")).to_be_enabled()


def overlapping_report(page: Page, view: View) -> None:
    scan(page, view, "Вот вариант ответа на отзыв:\nСпасибо за комментарий.")
    expect(page.locator("#marked mark")).to_have_count(1)
    popup_menu(page)
    report = copy(page, view.copy)
    assert "шаблонных оборотов не найдено" not in report, report
    assert "маркеров 1" in report and "маркер / Обвязка чата: «Вот вариант:» / «Вариант 1»" in report, report
    scan(page, view, "Стоит отметить, что заказ готов. Стоит отметить, что он оплачен.")
    expect(page.locator("#marked mark")).to_have_count(2)
    popup_menu(page)
    report = copy(page, view.copy)
    assert "запретов 2, маркеров 2" in report, report
    assert "жёсткий запрет / Стоит отметить, что ×2" in report, report
    assert "маркер / Кальки: стоит отметить ×2" in report, report


def intro_preview(page: Page, view: View) -> None:
    for phrase in ("заказ готов.", "в рамках акции доставка бесплатна."):
        original = "Стоит отметить, что " + phrase
        scan(page, view, original)
        expected = phrase[0].upper() + phrase[1:]
        preview = page.locator("#marked").evaluate("""el => {
            const shown = el.cloneNode(true);
            shown.querySelector("del").remove();
            return shown.textContent;
        }""")
        assert preview == expected, repr(preview)
        assert copy(page, "#copy-text") == original
        if phrase.startswith("в рамках"):
            neighbor = page.locator("#marked mark").last
            expect(neighbor).to_have_text("В рамках")
            neighbor.click()
            expect(page.locator("#marked ins")).to_have_text("по")
            page.locator("#prev").click()
        page.locator("#apply").click()
        assert copy(page, "#copy-text") == preview


def grouped_review(page: Page, view: View, capture) -> None:
    def button(name):
        return page.get_by_role("button", name=name, exact=True)

    scan(page, view, MORTGAGE)
    places = button("Показать места")
    expect(places).to_be_visible()
    expect(page.locator("#rule")).to_have_text("Длинное тире · 11 мест")
    expect(page.locator("#findings")).to_have_text("7 замечаний")
    expect(page.locator("#counter")).to_have_text("1 из 7")
    marks = page.locator("#marked mark")
    expect(marks).to_have_count(28)
    dashes = marks.filter(has_text="—")
    expect(dashes).to_have_count(11)
    score = page.locator(view.score).inner_text()
    check_layout(page)
    capture("group")
    page.keyboard.press("ArrowRight")
    expect(page.locator("#counter")).to_have_text("2 из 7")
    expect(places).to_be_hidden()
    page.locator("#prev").click()
    popup_menu(page)
    report = copy(page, view.copy)
    assert "Длинное тире ×11" in report, report
    close_tools(page)

    places.press("Enter")
    dialog = page.get_by_role("dialog")
    rows = dialog.get_by_role("listitem").get_by_role("button")
    expect(rows).to_have_count(11)
    expect(rows.first).to_be_focused()
    expect(rows.last).to_contain_text("Главное")
    assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth")
    capture("places")
    page.keyboard.press("Escape")
    expect(places).to_be_focused()
    page.keyboard.press("Enter")
    page.keyboard.press("End")
    expect(rows.last).to_be_focused()
    page.keyboard.press("Enter")
    expect(dialog).to_be_hidden()
    expect(dashes.last).to_have_attribute("aria-pressed", "true")
    expect(dashes.last).to_be_in_viewport()
    expect(button("Исправить вручную")).to_be_focused()
    check_layout(page)
    capture("place")
    button("Исправить вручную").click()
    assert page.locator(view.source).evaluate("el => el.selectionStart === el.value.lastIndexOf('—')")
    assert_selection_visible(page.locator(view.source), "—")
    page.locator("#cancel-edit").click()
    button("Оставить").click()
    expect(dashes).to_have_count(10)
    expect(dashes.last).to_have_attribute("aria-pressed", "true")
    expect(button("К группе")).to_be_visible()
    dashes.last.press("Space")
    expect(dashes.last).to_be_focused()
    button("К группе").click()
    expect(page.locator("#rule")).to_have_text("Длинное тире · 10 мест")
    expect(places).to_be_focused()
    button("Оставить все").click()
    expect(dashes).to_have_count(0)
    expect(marks).to_have_count(17)
    expect(page.locator("#counter")).to_have_text("1 из 6")
    expect(page.locator(view.score)).to_have_text(score)
    assert copy(page, "#copy-text") == MORTGAGE
    popup_menu(page)
    assert copy(page, view.copy) == report
    close_tools(page)
    page.locator("#undo").click()
    expect(dashes).to_have_count(10)
    expect(dashes.last).to_have_attribute("aria-pressed", "true")
    places.click()
    expect(rows.last).to_be_focused()
    page.keyboard.press("Escape")
    page.locator("#redo").click()
    expect(dashes).to_have_count(0)
    page.locator("#next-f").click()
    expect(page.locator("#rule")).to_contain_text("5 мест")
    button("Оставить все").click()
    expect(page.locator("#rule")).to_contain_text("8 мест")
    expect(marks).to_have_count(12)

    scan(page, view, TWO_DASHES)
    expect(page.locator("#counter")).to_have_text("1 из 1")
    expect(page.locator("#next-f")).to_be_disabled()
    places.click()
    expect(rows.first).to_contain_text("<b>первый</b>")
    expect(rows.locator("b")).to_have_count(0)
    rows.last.click()
    page.keyboard.press("Escape")
    expect(places).to_be_focused()
    button("Оставить все").click()
    expect(page.locator("#rule")).to_have_text("Исправлено 0, оставлено 2")
    expect(page.locator("#undo")).to_be_enabled()
    page.locator("#undo").click()
    expect(dashes.last).to_have_attribute("aria-pressed", "true")
    dashes.last.click()
    button("Оставить").click()
    expect(button("Оставить все")).to_be_hidden()
    expect(button("Оставить")).to_be_visible()
    expect(dashes).to_have_count(1)
    check_layout(page)

    for text, selected in [
        ("Товар\n✅Год\n✅ Оплата\n✅\uFE0FПеревод", "✅\uFE0F"),
        ("Товар\n👉🏾Оплата\n👉🏽Доставка", "👉🏽"),
        ("Фото\n## 👉🏾Оплата\n## 👉🏽Доставка", "## 👉🏽"),
        ("Санкт-Петербург—Москва—Сочи", "—"),
        ("Фото\n## Как проверить статус\nОкно\n## Условия договора", "## Условия"),
        ("Товар\n**Кратко о товаре**\nПродажи\n**Продолжение**\n", "**Продолжение**"),
    ]:
        scan(page, view, text)
        places.click()
        expect(rows.last.locator("strong")).to_have_text(selected)
        rows.last.click()
        expect(button("К группе")).to_be_visible()
        button("Исправить вручную").click()
        assert_selection_visible(page.locator(view.source), selected)

    for action in ["Оставить", "Убрать вводную"]:
        scan(page, view, "Заказ отправлен. — День. Стоит отметить, что заказ готов. "
             "Встреча — завтра. В рамках акции доставка бесплатна.")
        page.locator("#next-f").click()
        expect(page.locator("#counter")).to_have_text("2 из 3")
        button(action).click()
        expect(page.locator("#counter")).to_have_text("2 из 2")
        expect(page.locator("#marked ins")).to_have_text("По")
        page.locator("#undo").click()
        expect(button("Убрать вводную")).to_be_visible()
        page.locator("#redo").click()
        expect(page.locator("#counter")).to_have_text("2 из 2")
        expect(page.locator("#marked ins")).to_have_text("По")
        popup_menu(page)
        page.locator("#new-btn").click()


def new_proposals(page: Page, view: View, capture) -> None:
    scan(page, view, "На данный момент заказ отправлен не был.")
    expect(page.locator("#marked ins")).to_have_count(0)
    expect(page.get_by_role("button", name="Исправить вручную")).to_be_visible()

    for source, before, after in [
        ("На данный момент заказ готов.", "На данный момент", "Сейчас"),
        ("В данный момент заказ готов.", "В данный момент", "Сейчас"),
        ("Данный подход нам подходит.", "Данный", "Этот"),
    ]:
        scan(page, view, source)
        expect(page.locator("#marked del")).to_have_text(before)
        expect(page.locator("#marked ins")).to_have_text(after)
        assert copy(page, "#copy-text") == source
        check_layout(page)
        capture("plain" if after == "Этот" else "now")
        page.get_by_role("button", name="Принять", exact=True).click()
        assert copy(page, "#copy-text") == source.replace(before, after)
        page.locator("#undo").click()
        assert copy(page, "#copy-text") == source

    scan(page, view, "Важно отметить, что заказ готов.")
    expect(page.locator("#todo")).to_contain_text("Важно отметить, что")
    expect(page.locator("#marked")).to_contain_text("Заказ готов.")
    page.locator("#apply").click()
    assert copy(page, "#copy-text") == "Заказ готов."

    body = "Письмо отправлено."
    source = body + "\n\n" + OFFER + "\n\n"
    popup_menu(page)
    page.locator("#new-btn").click()
    scan(page, view, source)
    expect(page.locator("#marked del")).to_have_text(OFFER)
    expect(page.locator("#marked ins")).to_have_count(0)
    assert copy(page, "#copy-text") == source
    check_layout(page)
    capture("offer")
    page.get_by_role("button", name="Убрать приписку").click()
    assert copy(page, "#copy-text") == body
    page.locator("#original").click()
    assert copy(page, "#copy-text") == source
    page.locator("#apply").click()
    page.locator("#undo").click()
    assert copy(page, "#copy-text") == source
    expect(page.locator("#marked del")).to_have_text(OFFER)

    scan(page, view, "Добрый день! Хотите, чтобы я помог вам заполнить заявку?")
    expect(page.locator("#marked del")).to_have_count(0)
    page.get_by_role("button", name="Исправить вручную").click()
    expect(page.locator(view.source)).to_be_focused()


def wrapper_proposals(page: Page, view: View, capture) -> None:
    page.locator("#clear").click()
    first, rest = SONNET.split("\n\n", 1)
    body, last = rest.rstrip().rsplit("\n\n", 1)
    scan(page, view, SONNET)
    accept = page.get_by_role("button", name="Принять", exact=True)
    for line, before, after, stage in [(first, SONNET, rest, "opening"), (last, rest, body, "closing")]:
        page.locator("#marked mark").filter(has_text=line).click()
        expect(page.locator("#marked del")).to_have_text(line)
        expect(page.locator("#marked ins")).to_have_count(0)
        expect(accept).to_be_visible()
        assert copy(page, "#copy-text") == before
        check_layout(page)
        capture(stage)
        page.locator("#keep").click()
        assert copy(page, "#copy-text") == before
        page.locator("#undo").click()
        expect(page.locator("#marked del")).to_have_text(line)
        accept.click()
        assert copy(page, "#copy-text") == after
        page.locator("#undo").click()
        assert copy(page, "#copy-text") == before
        page.locator("#redo").click()
        assert copy(page, "#copy-text") == after
    expect(page.locator("#marked mark.note")).to_have_text("Пара замечаний:")
    page.locator("#original").click()
    assert copy(page, "#copy-text") == SONNET
    page.locator("#apply").click()

    for file in ["qwen25_product_app", "gemma3_review_reply_pos"]:
        text = (CORPUS / (file + ".txt")).read_text(encoding="utf-8")
        line, body = text.split("\n\n", 1)
        scan(page, view, text)
        page.locator("#marked mark").filter(has_text=line.split()[0]).first.click()
        expect(page.locator("#marked del")).to_have_text(line)
        assert copy(page, "#copy-text") == text
        check_layout(page)
        capture(file)
        accept.click()
        assert copy(page, "#copy-text") == body
    scan(page, view, "Заказ готов.\n\nХотите, я сделаю короткий вариант договора?")
    expect(page.locator("#marked del")).to_have_count(0)
    expect(page.locator("#apply")).to_have_text("Исправить вручную")


def long_invoice_field(page: Page, view: View, capture) -> None:
    invoice = (CORPUS / "sonnet_h_email_invoice.txt").read_text(encoding="utf-8")
    name = "[приостановить оказание услуг / передать вопрос в юридический отдел / начислить пени согласно договору п. X]"
    scan(page, view, invoice)
    page.locator("#marked mark.field").filter(has_text="приостановить").click()
    for stage in ["invoice", "typing"]:
        assert page.locator("#desk").text_content().count(name) == 1
        expect(page.locator("#rule")).to_contain_text(name)
        expect(page.locator("#todo")).to_have_text("В шаблоне поле можно оставить.")
        check_layout(page)
        assert page.locator("#desk").evaluate("""desk => desk.scrollHeight <= desk.clientHeight &&
            [...desk.querySelectorAll(".buttons button:not([hidden])")].every(button => {
                const b = button.getBoundingClientRect();
                return b.left >= 0 && b.right <= innerWidth && b.bottom <= innerHeight;
            })""")
        capture(stage)
        if stage == "invoice":
            page.locator("#apply").click()
            expect(page.locator("#field")).to_have_accessible_name(name)
            page.locator("#field").fill("приостановить поставки")
            assert page.locator("#field").evaluate("el => el.scrollWidth <= el.clientWidth")
    assert copy(page, "#copy-text") == invoice
    page.locator("#apply").click()
    assert copy(page, "#copy-text") == invoice.replace(name, "приостановить поставки")
    popup_menu(page)
    page.locator("#edit-btn").click()


def run_inline(browser: Browser, theme: str, screenshots: Path | None, width: int = 440) -> None:
    view = VIEWS[-1]
    with browser.new_context(viewport={"width": width, "height": 600},
                             color_scheme=theme, reduced_motion="reduce") as ctx:
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        load(page, view, tab=width != 440)

        def button(name):
            return page.get_by_role("button", name=name, exact=True)

        def capture(stage):
            if screenshots:
                page.screenshot(path=screenshots / f"editor-{width}-{theme}-{stage}.png")

        grouped_review(page, view, capture)
        new_proposals(page, view, capture)
        if width == 440:
            page.set_viewport_size({"width": 440, "height": 498})
            def compact(stage):
                capture("compact-" + stage)

            grouped_review(page, view, compact)
            new_proposals(page, view, compact)
            wrapper_proposals(page, view, compact)
            long_invoice_field(page, view, compact)
            page.set_viewport_size({"width": 440, "height": 600})
        page.locator("#clear").click()
        scan(page, view, LETTER)
        expect(button("Вписать имя")).to_be_visible()
        expect(page.locator("#counter")).to_have_text("1 из 3")
        expect(page.locator("#popup-readiness")).to_be_hidden()
        expect(page.locator("#marked")).to_have_text(LETTER)
        expect(page.locator("#score")).to_have_text(str(page.evaluate("t => humanizerScan(t).score", LETTER)))
        check_layout(page)
        capture("field")
        canvas = "rgb(30, 35, 33)" if theme == "dark" else "rgb(251, 250, 246)"
        expect(page.locator("html")).to_have_css("background-color", canvas)
        expect(page.locator("#marked")).to_have_css("font-size", "20px")
        expect(page.locator("#copy-text")).to_have_accessible_name("Копировать")
        if width == 440:
            page.set_viewport_size({"width": 440, "height": 498})
            check_layout(page)
            capture("compact")
            page.set_viewport_size({"width": 440, "height": 600})
        promo = page.locator("#marked mark").filter(has_text="в рамках")
        promo.press("Enter")
        expect(promo).to_be_focused()
        page.locator("#prev").click()
        promo.click()
        expect(page.locator("#counter")).to_have_text("3 из 3")
        expect(page.locator("#marked ins")).to_have_text("по")
        expect(page.locator("#marked del")).to_have_text("в рамках")
        expect(page.locator("#status")).to_contain_text("3 из 3")
        check_layout(page)
        expect(page.locator("#marked ins")).to_have_css("animation-name", "none")
        capture("promo")
        assert copy(page, "#copy-text") == LETTER
        page.keyboard.press("ArrowRight")
        button("Оставить").click()
        button("Убрать вводную").click()
        without_intro = LETTER.replace("Стоит отметить, что в", "В")
        expect(page.locator("#marked ins")).to_have_text("По")
        assert copy(page, "#copy-text") == without_intro
        button("Принять").click()
        edited = without_intro.replace("В рамках", "По")
        assert copy(page, "#copy-text") == edited
        expect(page.locator("#desk")).to_contain_text("Исправлено 2")
        expect(page.locator("#desk")).to_contain_text("оставлено 1")
        capture("finish")
        page.locator("#original").click()
        assert copy(page, "#copy-text") == LETTER
        expect(page.locator("#marked")).to_have_text(LETTER)
        expect(page.locator("#desk")).to_contain_text("→")
        capture("original")
        button("Вернуться к правкам").click()
        page.locator("#undo").click()
        assert copy(page, "#copy-text") == without_intro
        page.locator("#redo").click()
        page.locator("#desk").get_by_role("button", name="[Имя]").click()
        button("Оставить").click()
        expect(page.locator("#keep")).to_be_hidden()
        page.locator("#desk").get_by_role("button", name="[Имя]").click()
        button("Вписать имя").click()
        entry = page.locator("#marked input")
        expect(entry).to_be_focused()
        entry.press("Escape")
        expect(button("Вписать имя")).to_be_focused()
        button("Вписать имя").click()
        entry.fill("Мария")
        assert copy(page, "#copy-text") == edited
        entry.press("Enter")
        assert copy(page, "#copy-text") == edited.replace("[Имя]", "Мария")
        expect(page.locator("#desk")).to_contain_text("Исправлено 3")

        long_text = "🍎 Заказ " + "о" * 200 + ".\n\n" + "Курьер приедет в пятницу.\n" * 50 + "В рамках договора мы работаем вместе."
        scan(page, view, long_text)
        mark = page.locator("#marked mark").filter(has_text="В рамках")
        mark.click()
        expect(page.locator("#todo")).not_to_contain_text("Отглагольное существительное")
        expect(mark).to_be_in_viewport()
        assert page.locator("#marked").evaluate("el => el.scrollTop") > 0
        check_layout(page)
        capture("long")
        button("Исправить вручную").click()
        source = page.locator("#text")
        expect(source).to_be_focused()
        assert source.evaluate("el => el.value.slice(el.selectionStart, el.selectionEnd)") == "В рамках"
        page.keyboard.insert_text("По условиям")
        source.press("Control+Enter")
        assert copy(page, "#copy-text") == long_text.replace("В рамках", "По условиям")
        popup_menu(page)
        page.locator("#new-btn").click()
        capture("input")
        page.locator("#run").click()
        expect(page.locator("#run-hint")).to_be_visible()
        source.fill("Hello, world!")
        page.locator("#run").click()
        expect(page.locator("#run-hint")).to_contain_text("кириллицы")
        expect(page.locator("#score")).to_be_hidden()
        capture("error")
        page.locator("#clear").click()
        page.locator("#example").click()
        check_layout(page)
        capture("example")
        if width == 440:
            overlapping_report(page, view)
            intro_preview(page, view)
            middle_selection(page, view)
            language_after_accept(page, view)
            field_draft(page, view)
        popup_menu(page)
        page.locator("#genre").select_option("news")
        close_tools(page)
        show_details(page, view)
        expect(page.locator("#genre-note")).to_contain_text("Новости")
        capture("why")
        close_tools(page)
        scan(page, view, "Отправим заказ 15 мая 2026 года.")
        compare(page, view, "Отправим заказ 19 мая 2026 года.")
        check_comparison(page, view, ["Пропало из исходника", "Появилось в правке"], warning=True)
        capture("compare")
        # Изменённую версию нельзя применять по старому сравнению до пересчёта.
        assert page.evaluate("""() => {
            const after = document.getElementById("after");
            after.value = "Отправим заказ 20 мая 2026 года.";
            after.dispatchEvent(new Event("input", {bubbles: true}));
            const adopt = document.getElementById("adopt");
            return !adopt || adopt.disabled;
        }""")
        close_tools(page)
        scan(page, view, "  Рукопись готова к печати.\n\n")
        capture("clean")
        expect(page.locator("#marked mark")).to_have_count(0)
        page.evaluate("() => { navigator.clipboard.writeText = async () => { throw Error('denied'); }; }")
        page.locator("#copy-text").click()
        expect(page.locator("#fallback")).to_contain_text("Не удалось скопировать")
        expect(page.locator("#plain")).to_have_value("  Рукопись готова к печати.\n\n")
        capture("clipboard")
        assert not errors, errors


def scan(page: Page, view: View, text: str) -> None:
    if view.popup and not page.locator(view.source).is_visible():
        popup_menu(page)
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
        if view.popup:
            popup_menu(page)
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


def not_only_case(page: Page, view: View) -> None:
    before = "Команда не только сверила 18 записей, но и оповестила дежурного."
    scan(page, view, before)
    expect(page.locator(view.score)).to_have_text("84")
    if view.popup:
        hint = page.locator("#todo")
    else:
        page.get_by_role("button", name="Не только X, но и Y").click()
        hint = page.locator("#mark-hint, #audit-hint")
    expect(hint).to_be_visible()
    expect(hint).to_contain_text("Сохраните оба действия или факта")
    expect(hint).to_contain_text("акцент на второй части, оставьте оборот")
    expect(hint).not_to_contain_text("оставьте одну")

    # В обеих правках сохранилось число 18. Во второй пропало действие.
    scores = "84 → 100/100" if view.name == "home" else "было 84, стало 100"
    for after in ("Команда сверила 18 записей и оповестила дежурного.", "Команда сверила 18 записей."):
        compare(page, view, after)
        report = check_comparison(page, view, [NO_DIFFERENCES], warning=False)
        assert scores in report, report
        diff = page.evaluate("([a, b]) => humanizerFacts.factsDiff(a, b)", [before, after])
        assert (diff["kept"], diff["total"]) == (1, 1), diff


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

    scan(page, view, "Мы планируем открыть офис в мае.")
    compare(page, view, "Мы открыли офис в мае.")
    check_comparison(page, view, ["Мы планируем открыть офис в мае", "намерение"], warning=True)

    scan(page, view, "С учётом доставки заказ стоит 900 рублей.")
    compare(page, view, "Заказ стоит 900 рублей.")
    check_comparison(page, view, ["Сверьте, что входит в цену", "«С учётом доставки»"], warning=True)
    compare(page, view, "Заказ с доставкой стоит 900 рублей.")
    check_comparison(page, view, [NO_DIFFERENCES], warning=False)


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
    show_details(page, view)
    take_screenshot(page.locator(view.readiness), screenshots, f"{suffix}-readiness")
    check_readiness(page, view, [
        "Вот вариант ответа на отзыв", "[support@ваш-домен.com]", "Пара замечаний",
        "Хотите, сделаю более короткий вариант",
    ])
    expect(page.locator(view.readiness)).to_contain_text("4 места для проверки")
    expect(page.locator(view.readiness)).to_contain_text("Уберите реплику")

    scan(page, view, QWEN)
    show_details(page, view)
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
    show_details(page, view)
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
    show_details(page, view)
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


def hint_cases(page: Page, view: View) -> None:
    for text, expected in [
        ("Команда не только сверила записи в журнале ночной смены, но и оповестила 18 сотрудников.", "оба действия или факта"),
        ("Команда не только сверила записи в журнале дневной смены, но и оповестила 18 сотрудников.", "оба действия или факта"),
        ("Команда не просто сверила журнал, а исправила 18 ошибок.", "оба действия"),
        ("Статус заказа №18\n✅ Оплата получена\n❌ Товар отправлен", "статус"),
        ("Тариф стоит 900 рублей. Могу предложить бесплатную доставку.", "предложение клиенту"),
    ]:
        scan(page, view, text)
        if view.popup:
            hint = page.locator("#todo")
            expect(page.locator("#marked del")).to_have_count(0)
        else:
            page.locator("#highlighted-text mark, #audit-text-marked mark").last.click()
            hint = page.locator("#mark-hint, #audit-hint")
        expect(hint).to_be_visible()
        expect(hint).to_contain_text(expected)
        if view.popup:
            popup_menu(page)
            assert expected in copy(page, "#prompt")
            close_tools(page)

    scan(page, view, "Билет стоит 500 рублей.\nПримечание для редактора:\nДобавьте гарантию на весь срок службы.")
    if view.popup:
        expect(page.locator("#todo")).to_contain_text("Сверьте пометку с автором")
        show_details(page, view)
    expect(page.locator(view.readiness)).to_contain_text("Сверьте пометку с автором")
    assert "Сверьте пометку с автором" in copy(page, view.copy)

    if view.popup:
        popup_menu(page)
    page.locator("#audit-genre" if view.name == "audit" else "#genre").select_option("legal")
    scan(page, view, "Поставщик не просто принимает заявку, а подтверждает её в течение 2 часов.")
    if view.popup:
        expect(page.locator("#todo")).to_contain_text("только факты")
        popup_menu(page)
        assert "только факты" in copy(page, "#prompt")
    else:
        page.locator("#highlighted-text mark, #audit-text-marked mark").click()
        expect(page.locator("#mark-hint, #audit-hint")).to_contain_text("только факты")


def web_review_cases(browser: Browser, view: View) -> None:
    """Новые решения автора затрагивают только выбранную фразу и только её версию."""
    with browser.new_context(viewport={"width": 390, "height": 840}, reduced_motion="reduce") as ctx:
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(6000)
        load(page, view)
        source = page.locator(view.source)
        hint = page.locator("#mark-hint, #audit-hint")
        action = lambda name: hint.get_by_role("button", name=name, exact=True)
        text = "Стоит отметить, что данный инструмент работает."
        scan(page, view, text)
        action("Принять").click()
        expect(source).to_have_value("Данный инструмент работает.")
        action("Оставить").click()
        expect(hint).to_be_hidden()
        page.locator("#undo-edit").click()
        action("Принять").click()
        expect(source).to_have_value("Этот инструмент работает.")
        page.locator("#undo-edit").click()
        page.locator("#redo-edit").click()
        assert copy(page, "#copy-edited") == "Этот инструмент работает."
        scan(page, view, "В рамках акции доставка бесплатная.")
        action("Свой вариант").click()
        hint.locator("textarea").fill("По условиям")
        action("Применить").click()
        expect(source).to_have_value("По условиям акции доставка бесплатная.")

        page.locator("#author-profile summary").click()
        page.locator("#profile-voice").fill("На вы. Короткие фразы.")
        page.locator("#profile-dictionary").fill("сумма без стрелки")
        page.locator("#save-profile").click()
        expect(page.locator("#profile-status")).to_contain_text("одна пара")
        page.locator("#profile-dictionary").fill("можем вернуть → вернём\nписьмо → <b>записка</b>")
        page.locator("#profile-exceptions").fill("данный")
        page.locator("#save-profile").click()
        scan(page, view, "Мы можем вернуть деньги.")
        action("Принять").click()
        expect(page.locator("#edit-check")).to_contain_text("обещанием")
        assert "обещанием" in copy(page, view.copy)
        page.locator("#undo-edit").click()
        expect(page.locator("#edit-check")).to_be_empty()
        assert "После правок на сайте" not in copy(page, view.copy)
        action("В исключения").click()
        expect(hint).to_be_hidden()
        expect(compare(page, view, "Мы вернём деньги.")).to_contain_text("обещанием")
        with page.expect_download() as download:
            page.locator("#export-profile").click()
        file = download.value
        assert file.suggested_filename == "humanizer-profile.md"
        profile = file.path().read_text(encoding="utf-8")
        assert "На вы." in profile and "можем вернуть" in profile and "деньги" not in profile
        page.reload()
        page.locator("#author-profile summary").click()
        expect(page.locator("#profile-voice")).to_have_value("На вы. Короткие фразы.")
        expect(page.locator("#profile-exceptions")).to_have_value("данный\nможем вернуть")
        scan(page, view, "Данный документ и письмо.")
        expect(hint).to_contain_text("<b>записка</b>")
        assert not hint.locator("ins b").count()
        page.locator("#agent-brief summary").click()
        page.locator("#brief-format").fill("Короткое письмо в поддержку")
        brief = copy(page, "#copy-brief")
        assert "Короткое письмо в поддержку" in brief and "На вы." in brief
        assert brief.endswith("# Мои заметки\nДанный документ и письмо.")
        page.once("dialog", lambda d: d.accept())
        page.locator("#delete-profile").click()
        expect(page.locator("#profile-voice")).to_have_value("")
        page.locator("#profile-file").set_input_files(
            {"name": file.suggested_filename, "mimeType": "text/markdown", "buffer": profile.encode()})
        expect(page.locator("#profile-voice")).to_have_value("На вы. Короткие фразы.")
        expect(page.locator("#profile-badge")).to_have_text("Есть изменения")
        page.locator("#save-profile").click()
        expect(hint).to_contain_text("Мой словарь")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator("#clear-button, #audit-clear").click()
        expect(page.locator("#review-history")).to_be_hidden()
        expect(page.locator("#profile-voice")).to_have_value("На вы. Короткие фразы.")
        assert not errors, errors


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
        if view.name == "home":
            page.locator('[data-install="browser"]').click()
            store = page.locator("#install-external")
            expect(store).to_be_visible()
            expect(page.locator(".hero-actions a[href^='https://chromewebstore.google.com/']")).to_have_attribute(
                "href", store.get_attribute("href"))
            page.locator("#hero-skill").click()
            expect(page.locator('[data-install="skill"]')).to_have_attribute("aria-pressed", "true")
            expect(page.locator("#install-command")).to_be_visible()
            expect(store).to_be_hidden()
            page.locator(".hero-copy a[href='#audit']").click()
            expect(page.locator(view.source)).to_be_in_viewport()
        suffix = f"{view.name}-{theme}"
        comparison_cases(page, view, suffix, screenshots)
        not_only_case(page, view)
        readiness_cases(page, view, suffix, screenshots)
        hint_cases(page, view)
        assert not errors, errors

    with browser.new_context(viewport={"width": view.width, "height": 840}, color_scheme=theme) as ctx:
        page = ctx.new_page()
        load(page, view, missing_facts=True)
        assert page.evaluate("typeof humanizerFacts") == "undefined"
        scan(page, view, BEFORE)
        compare(page, view, SWAPPED)
        check_comparison(page, view, [UNAVAILABLE], warning=True, limit="Доступно сравнение стиля.")
        if view.popup:
            popup_menu(page)
            page.get_by_role("button", name="Светлая" if theme == "dark" else "Тёмная").click()
            expect(page.locator("html")).to_have_attribute("data-theme", "light" if theme == "dark" else "dark")


def run_popup_tab(browser: Browser, screenshots: Path | None) -> None:
    view = VIEWS[-1]
    with browser.new_context(viewport={"width": 390, "height": 840}, color_scheme="light") as ctx:
        page = ctx.new_page()
        load(page, view, tab=True)
        expect(page.locator("body")).to_have_class("as-tab")
        scan(page, view, SONNET)
        show_details(page, view)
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
            manifest = page.evaluate("chrome.runtime.getManifest()")
            assert manifest["short_name"] == "Humanizer RU"
            assert manifest["name"].startswith(manifest["short_name"] + " | ")
            expect(page).to_have_title(manifest["name"])
            expect(page.locator(".brand")).to_have_text(manifest["short_name"])
            page.evaluate("chrome.storage.local.set({editorial_smoke: 'test'})")
            assert page.evaluate("chrome.storage.local.get('editorial_smoke')")["editorial_smoke"] == "test"
            scan(page, view, TWO_DASHES)
            page.get_by_role("button", name="Оставить все").click()
            expect(page.locator("#rule")).to_contain_text("оставлено 2")
            assert page.evaluate("chrome.storage.local.get('last')")["last"] == {"text": TWO_DASHES, "after": ""}
            page.reload()
            expect(page.get_by_role("button", name="Показать места")).to_be_visible()
            expect(page.locator("#undo")).to_be_disabled()
            scan(page, view, BEFORE)
            assert page.locator("#apply").evaluate("el => getComputedStyle(el).fontSize") == "14px"
            assert "Onest" in page.locator("#apply").evaluate("el => getComputedStyle(el).fontFamily")
            expect(compare(page, view, SWAPPED)).to_contain_text(SWAP_MESSAGE)
            close_tools(page)
            page.reload()
            expect(page.locator("#marked")).to_have_text(BEFORE)
            popup_menu(page)
            page.locator("#cmp-toggle").click()
            expect(page.locator(view.revision)).to_have_value(SWAPPED)
            expect(page.locator(view.result)).to_contain_text(SWAP_MESSAGE)
            page.locator("#adopt").click()
            expect(page.locator("#marked")).to_have_text(SWAPPED)
            page.locator("#undo").click()
            expect(page.locator("#marked")).to_have_text(BEFORE)

            existing = ctx.new_page()
            existing.goto(url + "/popup.html?tab=1")
            scan(existing, view, QWEN)
            show_details(existing, view)
            expect(existing.locator(view.readiness)).to_contain_text("4 места")
            close_tools(existing)
            scan(page, view, LETTER)
            page.locator("#keep").click()
            page.locator("#apply").click()
            revised = LETTER.replace("Стоит отметить, что в", "В")
            compare(page, view, CHANGED)
            close_tools(page)
            page.locator("#original").click()
            page.get_by_role("button", name="Вернуться к правкам").click()
            popup_menu(page)
            page.locator("#cmp-toggle").click()
            expect(page.locator(view.revision)).to_have_value(CHANGED)
            popup_menu(page)
            # Изменение ещё не проверено. Чтение общей записи last дало бы другую версию.
            page.locator("#edit-btn").click()
            revised = revised.replace("пятницу", "субботу")
            page.locator(view.source).fill(revised)
            popup_menu(page)
            with ctx.expect_page() as opened:
                page.locator("#to-tab").click()
            tab = opened.value
            expect(tab.locator("#marked")).to_have_text(revised)
            expect(tab.locator("#undo")).to_be_disabled()
            expect(existing.locator("#marked")).to_have_text(QWEN)
            assert tab.url == url + "/popup.html?tab=1"
            assert tab.evaluate("chrome.storage.session.get(null)") == {}
            assert tab.evaluate("chrome.storage.local.get('last')")["last"] == {"text": revised, "after": CHANGED}
            popup_menu(tab)
            tab.locator("#cmp-toggle").click()
            expect(tab.locator(view.revision)).to_have_value(CHANGED)
            popup_menu(tab)
            tab.locator("#new-btn").click()
            expect(tab.locator("#text")).to_have_value("")
            tab.reload()
            expect(tab.locator("#text")).to_have_value("")
            assert tab.evaluate("chrome.storage.local.get('last')") == {}

            # Контекстное меню передаёт выделение только вновь открываемому окну.
            tab.evaluate("text => chrome.storage.session.set({pending: {text, at: Date.now()}})", LETTER)
            fresh = ctx.new_page()
            fresh.goto(url + "/popup.html")
            expect(fresh.locator("#marked")).to_have_text(LETTER)
            expect(existing.locator("#marked")).to_have_text(QWEN)
            assert fresh.evaluate("chrome.storage.session.get(null)") == {}
            popup_menu(fresh)
            fresh.evaluate("() => { chrome.tabs.create = async () => { throw Error('denied'); }; }")
            fresh.locator("#to-tab").click()
            expect(fresh.locator("#tools")).to_contain_text("Не удалось открыть вкладку")
            assert fresh.evaluate("chrome.storage.session.get(null)") == {}
            fresh.evaluate("""() => {
                window.removeLocal = chrome.storage.local.remove;
                chrome.storage.local.remove = async () => { throw Error("отказ"); };
            }""")
            fresh.locator("#new-btn").click()
            expect(fresh.locator("#notice")).to_contain_text("Не удалось удалить")
            expect(fresh.locator("#marked")).to_have_text(LETTER)
            fresh.locator("#edit-btn").click()
            fresh.locator("#clear").click()
            expect(fresh.locator("#run-hint")).to_contain_text("Не удалось удалить")
            expect(fresh.locator("#text")).to_have_value(LETTER)
            fresh.evaluate("() => { chrome.storage.local.remove = window.removeLocal; }")
            fresh.locator("#clear").click()
            fresh.reload()
            expect(fresh.locator("#text")).to_have_value("")
            assert fresh.evaluate("chrome.storage.local.get('last')") == {}

            scan(fresh, view, "[Имя]")
            fresh.locator("#apply").click()
            fresh.locator("#field").fill("Alex")
            fresh.locator("#field").press("Enter")
            expect(fresh.locator("#run-hint")).to_contain_text("кириллицы")
            fresh.reload()
            expect(fresh.locator("#text")).to_have_value("Alex")
            expect(fresh.locator("#run-hint")).to_contain_text("кириллицы")

            # Отказ удаления одноразового ключа при получении и при ошибке открытия.
            fresh.evaluate("""text => chrome.storage.session.set({
                "editor-transfer:sample": {text, after: "", at: Date.now()}
            })""", LETTER)
            fresh.add_init_script("""
                window.getSession = chrome.storage.session.get;
                if (location.search.includes("transfer=sample")) {
                    chrome.storage.session.get = async () => { throw Error("отказ чтения"); };
                }
                window.removeSession = chrome.storage.session.remove;
                chrome.storage.session.remove = async () => { throw Error("отказ"); };
            """)
            fresh.goto(url + "/popup.html?tab=1&transfer=sample")
            expect(fresh.locator("#cleanup")).to_contain_text("Не удалось прочитать")
            expect(fresh.locator("#marked")).to_be_hidden()
            fresh.evaluate("() => { chrome.storage.session.get = window.getSession; }")
            fresh.locator("#retry-transfer").click()
            expect(fresh.locator("#marked")).to_have_text(LETTER)
            expect(fresh.locator("#cleanup")).to_contain_text("Не удалось удалить")
            fresh.evaluate("() => { chrome.storage.session.remove = window.removeSession; }")
            fresh.locator("#retry-transfer").click()
            expect(fresh.locator("#cleanup")).to_be_hidden()
            assert fresh.evaluate("chrome.storage.session.get(null)") == {}
            fresh.goto(url + "/popup.html")
            expect(fresh.locator("#marked")).to_have_text(LETTER)
            popup_menu(fresh)
            fresh.evaluate("() => { chrome.tabs.create = async () => { throw Error('denied'); }; }")
            fresh.locator("#to-tab").click()
            expect(fresh.locator("#cleanup")).to_contain_text("Не удалось открыть вкладку")
            expect(fresh.locator("#cleanup")).to_contain_text("Не удалось удалить")
            expect(fresh.locator("#marked")).to_have_text(LETTER)
            fresh.evaluate("() => { chrome.storage.session.remove = window.removeSession; }")
            fresh.locator("#retry-transfer").click()
            expect(fresh.locator("#cleanup")).to_be_hidden()
            assert fresh.evaluate("chrome.storage.session.get(null)") == {}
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
        for theme in ["light", "dark"]:
            for width in [440, 390, 1100]:
                run_inline(browser, theme, args.screenshots, width)
                print(f"[editor-browser] ✓ редактор {width}, {theme}")
        for view in VIEWS:
            if not view.popup:
                web_review_cases(browser, view)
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
