"""Сверка адресов и условий оплаты, одинаковые примеры для CLI и сайта."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/humanizer-ru/scripts"))

from humanizer_metrics.facts import diff_facts


def compare(pairs):
    script = """
    for (const name of ["scan-rules", "scan", "facts"]) require("./docs/" + name);
    const pairs = JSON.parse(require("fs").readFileSync(0, "utf8"));
    process.stdout.write(JSON.stringify(pairs.map(pair => humanizerFacts.factsDiff(...pair))));
    """
    web = json.loads(subprocess.check_output(["node", "-e", script], input=json.dumps(pairs),
                                             cwd=ROOT, encoding="utf-8"))
    for (before, after), js in zip(pairs, web, strict=True):
        yield before, after, diff_facts(before, after), js


class TermsTests(unittest.TestCase):
    def test_contacts(self):
        cases = [
            ("Напишите на sales@example.org.", "Напишите на sale@example.org.", "почта:", "sales@example.org"),
            ("Счёт для info+7@Company.ru.", "Счёт для info+8@company.ru.", "почта:", "info+7@company.ru"),
            ("Пишите Sales@shop.example.org", "Пишите sales@shop.example.org", "почта:", "Sales@shop.example.org"),
            ("Ссылка https://example.org/Buy.", "Ссылка https://example.org/buy.", "ссылка:", "example.org/Buy"),
            ("Адрес shop.dev/p?key=ABC", "Адрес shop.dev/p?key=Abc", "ссылка:", "shop.dev/p?key=ABC"),
            ("См. https://example.org/#Sale", "См. https://example.org/#sale", "ссылка:", "example.org/#Sale"),
        ]
        for (a, b, py, js), (_, _, prefix, expected) in zip(compare([c[:2] for c in cases]), cases, strict=True):
            with self.subTest(a=a, b=b):
                self.assertEqual(py.lost, [prefix + expected])
                self.assertEqual([s.lower() for s in js["lost"]], [expected.lower()])
                self.assertEqual(len(js["added"]), 1)
                self.assertEqual(len(py.added), 1)
                self.assertFalse(py.ok)

    def test_terms(self):
        cases = [
            ("Клиент получит 500 рублей. Магазин получит отзыв.",
             "Клиент получит отзыв. Магазин получит 500 рублей.", "назначение платежа"),
            ("Для семей 300 ₽. Для детей бесплатно.",
             "Для детей 300 ₽. Для семей бесплатно.", "назначение платежа"),
            ("Подписка стоит 500 рублей без комиссии. Настройка стоит 100 рублей.",
             "Подписка стоит 500 рублей. Настройка стоит 100 рублей.", "условие тарифа"),
            ("Курс стоит 10 евро без предоплаты. Запись стоит 5 евро.",
             "Курс стоит 10 евро. Запись стоит 5 евро.", "условие тарифа"),
            ("Подписка стоит 500 рублей без комиссии.", "Подписка стоит 500 рублей с комиссией.", "условие тарифа"),
            ("Без комиссии. Отправка стоит 500 ₽. Возврат 20 ₽.",
             "Отправка стоит 500 ₽. Возврат 20 ₽.", "условия оплаты"),
            ("Отправка 500 ₽ без комиссии. Платёж 500 ₽.",
             "Отправка 500 ₽. Платёж 500 ₽ без комиссии.", "условие тарифа"),
            ("Аренда стоит 800 рублей в час. Залог 800 рублей.",
             "Аренда стоит 800 рублей в час.", "число платежей"),
            ("Настройка 500 ₽.", "Настройка 500 ₽. Монтаж 500 ₽.", "число платежей"),
            ("Доставка до двери стоит 300 рублей, подъём на этаж стоит 300 рублей.",
             "Доставка до двери стоит 300 рублей, упаковка стоит 300 рублей.", "назначение платежа"),
            ("Абонемент стоит 900 рублей за месяц.", "Абонемент стоит 900 рублей за неделю.", "период оплаты"),
            ("Прокат 900 ₽/час.", "Прокат 900 ₽ в день.", "период оплаты"),
            ("Подписка $10 в месяц.", "Подписка $10 в год.", "период оплаты"),
            ("Платим 3 тыс. рублей ежемесячно.", "Платим 3 тыс. рублей ежегодно.", "период оплаты"),
            ("Прокат 100 ₽ в час. Шкаф 100 ₽ в день.",
             "Шкаф 100 ₽ в час. Прокат 100 ₽ в день.", "период оплаты"),
            ("Аренда 200 ₽ за 2 месяца.", "Аренда 200 ₽ за 2 недели.", "период оплаты"),
            ("Аренда 200 евро.", "Аренда 200 долларов.", "валюта"),
            ("Договор действует до 10 августа включительно.", "Договор действует до 10 августа.", "граница срока"),
            ("Среднее время ожидания составило 12 минут.", "Время ожидания составило 12 минут.", "средний срок"),
            ("Срок ремонта 2 дня.", "Средний срок ремонта 2 дня.", "средний срок"),
        ]
        for (a, b, py, js), (_, _, kind) in zip(compare([c[:2] for c in cases]), cases, strict=True):
            with self.subTest(a=a, b=b):
                self.assertIn(kind, [item["kind"] for item in py.review_spans])
                self.assertEqual(py.review, js["review"])
                self.assertEqual(py.review_spans, js["review_spans"])
                self.assertTrue(py.requires_review)
                for item in py.review_spans:
                    text = a if item["side"] == "before" else b
                    self.assertEqual(text[item["start"]:item["end"]], item["text"])

    def test_allowed_edits(self):
        cases = [
            ("Напишите на почту sales@example.org.", "Напишите на sales@EXAMPLE.ORG."),
            ("Напишите на адрес info+7@example.org.", "Напишите на info+7@Example.org."),
            ("Сайт https://WWW.Example.org/Buy.", "Сайт example.org/Buy"),
            ("Форма на example.org. Ответим на вопросы.", "Форма на https://example.org. Ответим на вопросы."),
            ("Сайт https://EXAMPLE.org/Buy?key=A#B.", "Сайт https://example.org/Buy?key=A#B"),
            ("См. https://пример.рф/Заказ.", "См. ПРИМЕР.РФ/Заказ."),
            ("Платёж 12 000 рублей.", "Платёж 12\u00a0000 рублей."),
            ("Доставка стоит 500 рублей.", "Доставка стоит 500 ₽."),
            ("Тариф 500 ₽ без комиссии.", "Тариф 500 ₽. Комиссия не взимается."),
            ("Настройка стоит 750 рублей. Доставка стоит 750 рублей.",
             "Доставка стоит 750 рублей. Настройка стоит 750 рублей."),
            ("Прокат 700 ₽ в день. Аренда 700 ₽ в месяц.",
             "Аренда 700 рублей ежемесячно. Прокат 700 рублей за сутки."),
            ("Прокат 500 ₽/час. Бронь 200 ₽ без комиссии.",
             "Бронь без комиссии стоит 200 рублей. Прокат 500 рублей в час."),
            ("Среднее время ожидания 15 минут.", "Время ожидания в среднем 15 минут."),
            ("Срок ремонта в среднем 7 дней.", "Средний срок ремонта 7 дней."),
            ("На среднем этаже цеха ждали 3 минуты.", "В цехе ждали 3 минуты."),
        ]
        for a, b, py, js in compare(cases):
            with self.subTest(a=a, b=b):
                self.assertFalse(py.requires_review, py)
                self.assertFalse(any(js[k] for k in ("lost", "added", "review_spans", "claimsAdded", "swapped")), js)


if __name__ == "__main__":
    unittest.main()
