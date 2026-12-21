"""Cross-runtime regression checks for review and pre-send findings."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/humanizer-ru/scripts"
sys.path.insert(0, str(SCRIPTS))
from humanizer_metrics import diff_facts, scan_report
from humanizer_metrics.mcp_server import TOOLS, call_tool


def browser(expression, items):
    source = """
      for (const file of ["scan-rules","scan","facts","hints"]) require("./docs/"+file);
      const items = JSON.parse(require("fs").readFileSync(0,"utf8"));
      console.log(JSON.stringify(items.map(item => """ + expression + ")));"
    return json.loads(subprocess.check_output(
        ["node", "-e", source], input=json.dumps(items), cwd=ROOT, encoding="utf-8"))


class EditorialTests(unittest.TestCase):
    def test_not_only_hint_preserves_both_actions_and_emphasis(self):
        # В первом обороте про смену до «но и» 40 символов, во втором 41.
        # Проверяем совет и для запрета, и для отдельного маркера.
        texts = [
            "Команда не только сверила записи в журнале ночной смены, но и оповестила 18 сотрудников.",
            "Команда не только сверила записи в журнале дневной смены, но и оповестила 18 сотрудников.",
            "Доставка доступна не только в Москве.",
        ]
        results = self.browser_hints(texts)
        self.assertEqual(set(results[0]), set(results[1]))
        for text, hints in zip(texts, results, strict=True):
            with self.subTest(text=text):
                self.assertTrue(hints)
                for hint in hints:
                    self.assertIn("оба действия или факта", hint)
                    self.assertIn("акцент на второй", hint)
                    self.assertNotRegex(hint, "оставьте одну|Оставьте Y")

    @staticmethod
    def browser_hints(texts):
        return browser("""((r) => [
            ...r.effective_bans.map(b => humanizerHints.hintFor('ban', '', b.name, r.genre)),
            ...r.muted_markers.map(m => humanizerHints.hintFor('mk', m.category, m.name, r.genre))
        ])(humanizerScan(item))""", texts)

    def test_hints_preserve_meaning(self):
        # Ищем подсказку по результату сканирования, без подстановки имени правила.
        cases = [
            ("Команда не просто сверила журнал, а исправила 18 ошибок.", "оба действия"),
            ("Это не предоплата, это залог в 500 рублей.", "отрицание"),
            ("Новый тариф может повлиять на стоимость 18 заказов.", "степень уверенности"),
            ("Система обеспечивает хранение 18 копий.", "уже назван"),
            ("Без абонентской платы. Без комиссии. Только 500 рублей за подключение.", "оба отрицания"),
            ("В то время как мы проверяли 18 заявок, курьер забрал документы.", "одновременность"),
            ("Я рад помочь вам со сборкой шкафа в субботу. Выезд стоит 900 рублей.", "предложение помощи"),
            ("Клиенты всё чаще выбирают доставку за 300 рублей.", "частоту"),
            ("С учётом доставки заказ стоит 900 рублей.", "что входит в цену"),
            ("Ты имеешь право перенести встречу на 2 дня.", "право выбора"),
            ("Тариф стоит 900 рублей. Могу предложить бесплатную доставку.", "предложение клиенту"),
            ("Статус заказа №18\n✅ Оплата получена\n❌ Товар отправлен", "статус"),
            ("Нажмите ⚡, чтобы зарядить фонарь.", "кнопку"),
            ("Скидка действует 3 дня. Доставка является бесплатной. Упаковка является платной.", "изменение"),
            ("Курьер привезёт заказ в пятницу. Стоит отметить на карте 2 входа.", "действие"),
            ("Для возврата денег важно отметить в форме 2 пункта.", "действие"),
            ("Курьер едет от склада до магазина 18 минут.", "маршрут"),
            ("В условиях темноты камера работает 6 часов.", "условие"),
            ("Без воды насос работает 2 минуты.", "буквальный смысл"),
            ("Данное вчера обещание я выполнил к 18 часам.", "обещание"),
            ("Здравствуйте, [Имя]! Заказ готов.", "шаблоне"),
            ("Скачайте отчёт по ссылке https://example.org/?utm_source=chatgpt.com", "ссылки"),
            ("**Заявки принимаем до пятницы**\nМест осталось мало.", "заголовок"),
            ("Вариант 1. Для афиши", "назначение"),
        ]
        results = self.browser_hints([t for t, _ in cases])
        for (text, expected), hints in zip(cases, results, strict=True):
            with self.subTest(text=text):
                self.assertTrue(hints)
                # При пересечении на одном месте первым показывают запрет.
                self.assertIn(expected, hints[0].lower())
                for hint in hints:
                    self.assertNotRegex(hint, r"Оставьте вторую часть|Оставьте Y|Удалите целиком|Решите, так это или нет")

    def test_hints_require_sources_for_specifics(self):
        texts = [
            "Мы предлагаем индивидуальный подход к обучению.",
            "Курс поможет расширить границы.",
            "Сканер открывает новые возможности.",
            "Мы предлагаем комплексное решение.",
            "Этот курс поможет раскрыть потенциал.",
            "Сервис поможет вывести на новый уровень работу отдела.",
        ]
        for text, hints in zip(texts, self.browser_hints(texts), strict=True):
            with self.subTest(text=text):
                self.assertTrue(hints)
                for hint in hints:
                    self.assertIn("исходник", hint.lower())

    def test_hints_do_not_infer_authorship(self):
        hints, = browser("""[
            ...Object.values(humanizerHints.HINTS),
            ...humanizerHints.BAN_HINTS.map(([, hint]) => hint),
            humanizerHints.GENERIC_BAN, humanizerHints.GENERIC_MK,
            ...humanizerScan(item).muted_markers.map(m => humanizerHints.hintFor('mk', m.category, m.name))
        ]""", ["Датчик напоминает о замене фильтра и демонстрирует остаток заряда."])
        for hint in hints:
            self.assertNotRegex(hint, r"выда[еёю]т генерацию|нейросеть узнают|[Аа]ртефакт генерации")

    def test_review_matrix(self):
        path = ROOT / "eval/review-2026-12-12/cases.json"
        cases = json.loads(path.read_text(encoding="utf-8"))["pairs"]
        pairs = [[c["before"], c["after"]] for c in cases]
        observed = browser("humanizerFacts.factsDiff(...item)", pairs)
        for case, (a,b), js in zip(cases, pairs, observed, strict=True):
            key = case["id"]
            with self.subTest(case=key):
                py = diff_facts(a,b).as_dict()
                self.assertFalse(py['semantic_verified'])
                self.assertEqual(py['review'], js['review'])
                if case["meaning_changed"]:
                    self.assertEqual(py['status'], 'review_required')
                    if key != "name":
                        self.assertTrue(any(js[k] for k in ("review", "lost", "added", "claimsAdded", "swapped")))
                else:
                    self.assertEqual(py["status"], "no_detected_changes")
                    self.assertFalse(any(js[k] for k in ("review", "lost", "added", "claimsAdded", "swapped")))
                if key == "repeat_modal":
                    self.assertIn("Возврат", py["review"][0])
                if key == "cause":
                    self.assertIn("Поэтому",js["review"][0])
                for item in py["review_spans"]:
                    self.assertEqual(case[item["side"]][item["start"]:item["end"]], item["text"])

    def test_context_changes(self):
        # В каждой паре все жёсткие факты сохранены. Нужна отдельная просьба сверить смысл.
        rows = [
            ("Без абонентской платы. Без комиссии. Только 500 рублей за подключение.",
             "Только 500 рублей за подключение.", ["условия оплаты", "условия оплаты"]),
            ("Без абонентской платы. Без комиссии. Только 500 рублей за подключение.",
             "Без комиссии. Только 500 рублей за подключение.", ["условия оплаты"]),
            ("Без предоплаты. Приём стоит 1500 рублей.", "Приём стоит 1500 рублей.", ["условия оплаты"]),
            ("С учётом доставки заказ стоит 900 рублей.", "Заказ стоит 900 рублей.", ["состав цены"]),
            ("Билет с учетом комиссии стоит 800 рублей.", "Билет стоит 800 рублей.", ["состав цены"]),
            ("Тариф стоит 900 рублей. Могу предложить бесплатную доставку.",
             "Тариф стоит 900 рублей.", ["бесплатная услуга"]),
            ("Можем предложить бесплатную установку. Шкаф стоит 8000 рублей.",
             "Шкаф стоит 8000 рублей.", ["бесплатная услуга"]),
            ("Заказ стоит 1200 рублей. Доставка бесплатная.", "Заказ стоит 1200 рублей.", ["бесплатная услуга"]),
            ("Статус заказа №18\n✅ Оплата получена\n❌ Товар отправлен",
             "Статус заказа №18\nОплата получена\nТовар отправлен", ["статус"]),
            ("✅ Заявка принята\n❌ Возврат выполнен", "✅ Возврат выполнен\n✅ Заявка принята", ["статус"]),
            ("Скидка действует 3 дня. Доставка является бесплатной. Упаковка является платной.",
             "Скидка действует 3 дня. Доставка стала бесплатной. Упаковка стала платной.",
             ["изменение состояния", "изменение состояния"]),
            ("Подписка является платной.", "Подписка стала платной.", ["изменение состояния"]),
            ("Ты имеешь право перенести встречу на 2 дня.", "Перенеси встречу на 2 дня.", ["право выбора"]),
            ("Вы вправе отменить бронь за 2 дня.", "За 2 дня отмените бронь.", ["право выбора"]),
            ("Вы имеете право отказаться от заказа.", "Откажитесь от заказа.", ["право выбора"]),
            ("Клиенты всё чаще выбирают доставку за 300 рублей.",
             "Клиенты выбирают доставку за 300 рублей.", ["частота"]),
            ("Водители все реже пользуются трассой.", "Водители пользуются трассой.", ["частота"]),
            ("Клиенты всё чаще заказывают доставку. Курьеры всё чаще опаздывают.",
             "Клиенты заказывают доставку. Курьеры всё чаще опаздывают.", ["частота"]),
        ]
        answers = browser("humanizerFacts.factsDiff(...item)",
                          [[a, b] for a, b, _ in rows])
        for (a, b, kinds), js in zip(rows, answers, strict=True):
            with self.subTest(before=a, after=b):
                py = diff_facts(a, b).as_dict()
                self.assertEqual([s["kind"] for s in py["review_spans"]], kinds)
                self.assertEqual(js["review_spans"], py["review_spans"])
                self.assertEqual(js["review"], py["review"])
                self.assertEqual(py["status"], "review_required")
                self.assertTrue(py["ok"])
                self.assertFalse(py["semantic_verified"])
                self.assertEqual(py["kept"], js["kept"])
                self.assertEqual(js["kept"], js["total"])
                for result in (py, js):
                    self.assertFalse(result["lost"] or result["added"])
                for span, message in zip(py["review_spans"], py["review"], strict=True):
                    text = a if span["side"] == "before" else b
                    self.assertEqual(text[span["start"]:span["end"]], span["text"])
                    self.assertIn(span["text"], message)

    def test_context_paraphrases(self):
        rows = [
            ("Без абонентской платы. Без комиссии. Только 500 рублей за подключение.",
             "Абонентской платы и комиссии нет. Только 500 рублей за подключение."),
            ("Без комиссии. Билет стоит 250 рублей.", "Билет стоит 250 рублей. Комиссию не берём."),
            ("Без абонентской платы. Без комиссии. Подключение стоит 500 рублей.",
             "Абонентскую плату не берём. Не взимаем комиссию. Подключение стоит 500 рублей."),
            ("Без комиссии. Билет стоит 250 рублей.", "Билет стоит 250 рублей, сборов нет."),
            ("Без лишних слов. Билет стоит 250 рублей.", "Билет стоит 250 рублей."),
            ("С учётом доставки заказ стоит 900 рублей.", "Заказ с доставкой стоит 900 рублей."),
            ("С учётом доставки заказ стоит 900 рублей.", "Заказ стоит 900 рублей. Доставка включена в цену."),
            ("С учётом доставки заказ стоит 900 рублей. Доставка в цене.",
             "Заказ стоит 900 рублей. Доставка в цене."),
            ("Тариф стоит 900 рублей. Могу предложить бесплатную доставку.",
             "Тариф стоит 900 рублей. Могу доставить бесплатно."),
            ("Могу предложить бесплатную доставку. Тариф стоит 900 рублей. Могу доставить за наш счёт.",
             "Тариф стоит 900 рублей. Могу доставить за наш счёт."),
            ("Тариф стоит 900 рублей. Могу предложить бесплатную доставку. Привезём за наш счёт.",
             "Тариф стоит 900 рублей. Привезём за наш счёт."),
            ("Статус заказа №18\n✅ Оплата получена\n❌ Товар отправлен",
             "Статус заказа №18\nОплата получена\nТовар не отправлен"),
            ("✅ Оплата получена\n❌ Товар отправлен", "❌ Товар отправлен\n✅ Оплата получена"),
            ("✅ Оплата получена\r\n❌ Товар отправлен", "Оплата получена\r\nТовар пока не отправлен"),
            ("✅ Заявка получена\n❌ Оплата отклонена", "Заявка получена\nОплата отклонена"),
            ("✅ Заявка принята\n❌ Товар ещё не отправлен", "Заявка принята\nТовар ещё не отправлен"),
            ("Доставка является бесплатной. Упаковка является платной.", "Упаковка платная. Доставка бесплатная."),
            ("С прошлого месяца доставка является бесплатной.", "С прошлого месяца доставка стала бесплатной."),
            ("Раньше за доставку платили. Доставка является бесплатной.",
             "Раньше за доставку платили. Доставка стала бесплатной."),
            ("Ты имеешь право перенести встречу на 2 дня.", "Ты вправе перенести встречу на 2 дня."),
            ("Ты имеешь право перенести встречу на 2 дня.", "Можешь перенести встречу на 2 дня."),
            ("Вы вправе отменить бронь за 2 дня.", "За 2 дня можно отменить бронь."),
            ("Клиенты всё чаще выбирают доставку за 300 рублей.", "Клиенты стали чаще выбирать доставку за 300 рублей."),
            ("Клиенты всё чаще выбирают доставку.", "Клиенты всё чаще и чаще выбирают доставку."),
            ("Водители всё реже пользуются трассой.", "Частота поездок водителей по трассе снижается."),
        ]
        for (a, b), js in zip(rows, browser("humanizerFacts.factsDiff(...item)", rows), strict=True):
            with self.subTest(before=a, after=b):
                py = diff_facts(a, b)
                self.assertFalse(py.requires_review, py)
                self.assertFalse(any(js[k] for k in ("review", "lost", "added", "claimsAdded", "swapped")), js)

    def test_context_boundaries(self):
        # Воздерживаемся при неоднозначном сопоставлении, а также в цитатах и коде.
        rows = [
            ("Тариф без комиссии стоит 900 рублей. Другой стоит 900 рублей.",
             "Тариф стоит 900 рублей. Другой стоит 900 рублей.", []),
            ("✅ Оплата получена\n❌ Товар отправлен\n✅ Товар отправлен",
             "Оплата получена\nТовар отправлен", []),
            ("«Доставка является бесплатной».", "«Доставка стала бесплатной».", []),
            ("`С учётом доставки` заказ стоит 900 рублей.", "Заказ стоит 900 рублей.", []),
            ("Доставка является бесплатной.", "Упаковка стала бесплатной.", []),
            ("Ты вправе перенести встречу.", "Перенеси заказ.", []),
            ("Клиенты всё чаще выбирают доставку.", "Клиенты выбирают самовывоз.", []),
            # Расшифровка знака не должна скрывать потерю другого отрицания.
            ("Без комиссии. Заказ не оплачен.", "Комиссию не берём. Заказ оплачен.", ["отрицание"]),
            ("✅ Оплата получена\n❌ Товар отправлен\nВозврат не оформлен.",
             "Оплата получена\nТовар не отправлен\nВозврат оформлен.", ["отрицание"]),
        ]
        answers = browser("humanizerFacts.factsDiff(...item)", [[a, b] for a, b, _ in rows])
        for (a, b, kinds), js in zip(rows, answers, strict=True):
            with self.subTest(before=a, after=b):
                py = diff_facts(a, b)
                self.assertEqual(py.review_spans, js["review_spans"])
                self.assertEqual([h["kind"] for h in py.review_spans], kinds)
                if kinds:
                    self.assertEqual(py.review_spans[0]["side"], "before")

    def test_conditions_and_units(self):
        rows = [
            ("Работа займёт 5 дн.", "Работа займёт 5 дней.", False),
            ("Ждать 6 ч.", "Ждать 6 часов.", False),
            ("Пауза 7 мин.", "Пауза 7 минут.", False),
            ("В течение 2 рабочих дней.", "В течение 2 календарных дней.", True),
            ("Работа займёт 5 дней.", "Работа займёт 5 часов.", True),
            ("Доставка 5 дней. Ремонт 3 часа.", "Ремонт 3 часа. Доставка 5 дней.", False),
            ("К 5 минутам.", "К 5 мин.", False),
            ("Срок, вероятно, изменится.", "Возможно, срок изменится.", False),
            ("Срок до 8 мая.", "Срок после 8 мая.", True),
            ("Если заказ готов, заберите его.", "Только если заказ готов, заберите его.", True),
            ("Срок может измениться.", "Возможно, срок изменится.", False),
            ("Мы не только проверим, но и исправим.", "Мы проверим и исправим.", False),
            ("Вернём деньги, если товар неисправен.", "Если товар неисправен, вернём деньги.", False),
            ("Доставка может занять сутки. Ремонт может занять неделю.",
             "Ремонт может занять неделю. Доставка займёт сутки.", True),
            ("Он сказал «не уходи».", "Он сказал «останься».", False),
            ("Укажите `если`.", "Укажите `только`.", True),
        ]
        js = browser("humanizerFacts.factsDiff(item[0], item[1])",rows)
        for (a,b,warn), j in zip(rows,js,strict=True):
            with self.subTest(before=a,after=b):
                f = diff_facts(a,b).as_dict()
                self.assertEqual(f['status']=="review_required",warn,f)
                self.assertEqual(any(j[k] for k in ("lost","added","review","claimsAdded","swapped")),warn,j)
                self.assertEqual(j['review'], f['review'])

    def test_intent_changes(self):
        rows = [
            ("Мы планируем открыть офис в мае.", "Мы откроем офис в мае.", "before"),
            ("Мы откроем офис в мае.", "Открытие запланировано на май.", "after"),
            ("Открытие планируется в мае.", "Открытие в мае.", "before"),
            ("Мы планировали переезд.", "Мы переехали.", "before"),
            ("Мы запланировали переезд.", "Мы переехали.", "before"),
            ("Мы планируем переезд.", "Мы запланировали переезд.", None),
            ("Я намерена вернуть деньги.", "Я верну деньги.", "before"),
            ("Мы планируем открыть офис.", "Мы намерены открыть офис.", None),
            ("Планируем открыть офис.", "Офис планируем открыть.", None),
            ("Мы намеренно изменили планировку.", "Мы изменили планировку.", None),
            ("Планирование завершено.", "Работа завершена.", None),
            ("Код `планируем`.", "Код `готово`.", None),
            ("Планируем открыть офис. Планируем нанять водителя.",
             "Планируем открыть офис. Наймём водителя.", "before"),
        ]
        results = browser("humanizerFacts.factsDiff(item[0], item[1])", rows)
        for (before, after, side), js in zip(rows, results, strict=True):
            with self.subTest(before=before, after=after):
                py = diff_facts(before, after).as_dict()
                self.assertEqual(js["review_spans"], py["review_spans"])
                self.assertEqual(js["review"], py["review"])
                hits = py["review_spans"]
                if side is None:
                    self.assertFalse(hits)
                    continue
                self.assertEqual(py["status"], "review_required")
                self.assertEqual([(h["kind"], h["side"]) for h in hits], [("намерение", side)])
                source = before if side == "before" else after
                self.assertEqual(hits[0]["text"], source.split(". ")[-1].rstrip("."))
                self.assertIn(hits[0]["text"], py["review"][0])

    def test_duration_positions(self):
        prefix = "См. https://example.org и `3 часа`. Срок к "
        changes = [
            ("5 дней", "5 часов"), ("5\u00a0дней", "5\u00a0часов"),
            ("5\u202fдней", "5\u202fминут"), ("5 дням", "5 часам"),
            ("5 часам", "5 минутам"), ("5 рабочим дням", "5 календарным дням"),
            ("5\u00a0рабочими\u202fднями", "5 календарными днями"),
        ]
        pairs = [[prefix+a, prefix+b] for a,b in changes]
        for (a,b), (old,new), js in zip(pairs, changes, browser("humanizerFacts.factsDiff(...item)", pairs), strict=True):
            with self.subTest(old=old, new=new):
                py = diff_facts(a,b).as_dict()
                self.assertFalse(py["ok"])
                self.assertEqual(py["review_spans"], js["review_spans"])
                self.assertEqual((js["lost"],js["added"]), ([old],[new]))
                for result in (py,js):
                    self.assertFalse(result["review"], "lost and added already describe the duration")
                    self.assertEqual([(h["side"], h["text"]) for h in result["review_spans"]],
                                     [("before", old), ("after", new)])
                    for h in result["review_spans"]:
                        text = a if h["side"] == "before" else b
                        self.assertEqual(text[h["start"]:h["end"]], h["text"])
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"before"
            path.write_text(pairs[1][0],encoding="utf-8")
            result = subprocess.run([sys.executable,str(SCRIPTS/"scan.py"),"-","--before",str(path),
                                     "--strict","--json"],input=pairs[1][1],capture_output=True,encoding="utf-8")
            self.assertEqual(result.returncode,2,result.stderr)
            self.assertEqual(json.loads(result.stdout)["facts"]["status"], "review_required")

    def test_duration_between_code_spans(self):
        before = "Ссылка `https://example.org`, работа займёт 5 дней. Код `x`."
        after = before.replace("дней", "часов")
        js, = browser("humanizerFacts.factsDiff(...item)", [[before, after]])
        py = diff_facts(before, after).as_dict()
        for runtime, result in [("js", js), ("py", py)]:
            with self.subTest(runtime=runtime):
                self.assertTrue(result["lost"])
                self.assertTrue(result["added"])
                self.assertEqual([(h["side"], h["text"]) for h in result["review_spans"]],
                                 [("before", "5 дней"), ("after", "5 часов")])
                for h in result["review_spans"]:
                    text = before if h["side"] == "before" else after
                    self.assertEqual(text[h["start"]:h["end"]], h["text"])

    def test_probability_positions(self):
        cues = ["вероятно", "скорее всего", "предположительно"]
        pairs = [[f"Задержка, {cue}, составит 5 дней.", "Задержка составит 5 дней."] for cue in cues]
        for (a,b), js in zip(pairs, browser("humanizerFacts.factsDiff(...item)", pairs), strict=True):
            with self.subTest(before=a):
                py = diff_facts(a,b).as_dict()
                self.assertTrue(py["ok"])
                self.assertEqual(py["review_spans"], js["review_spans"])
                self.assertEqual(len(py["review_spans"]), 1)
                hit = py["review_spans"][0]
                self.assertEqual((hit["side"], hit["text"]), ("before", a[:-1]))
                self.assertEqual(a[hit["start"]:hit["end"]], hit["text"])
                self.assertEqual(py["review"], js["review"])
                self.assertEqual(len(js["review"]), 1)
                report = call_tool("compare_texts", {"before":a, "after":b})["content"][0]["text"]
                self.assertNotIn("потеряно: оговорка:", report)

    def test_report_guidance(self):
        cli = [sys.executable, str(SCRIPTS/"scan.py")]
        help_text = subprocess.check_output(cli + ["--help"], encoding="utf-8")
        description = next(t["description"] for t in TOOLS if t["name"] == "compare_texts")
        for text in (help_text, description):
            self.assertIn("facts.ok=true", text)
            self.assertIn("facts.status=review_required", text)
        for text, action in [("Вот вариант ответа:", "Уберите реплику"),
                             ("Примечание для редактора:", "Выполните указание")]:
            self.assertIn(action, subprocess.check_output(cli+["-"], input=text, encoding="utf-8"))
            self.assertIn(action, call_tool("scan_text", {"text":text})["content"][0]["text"])

    def test_strict_compatibility(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"before"
            path.write_text("Мы не продаём адреса.",encoding="utf-8")
            for flags, text, code in [([], "Мы продаём адреса.",0), (["--strict"],"Мы продаём адреса.",2),
                                       (["--strict"],"Мы не продаём адреса.",0)]:
                run = subprocess.run([sys.executable,str(SCRIPTS/"scan.py"),"-","--before",str(path),"--json",*flags],
                                     input=text,capture_output=True,encoding="utf-8")
                self.assertEqual(run.returncode,code,run.stderr)
                self.assertTrue(json.loads(run.stdout)["facts"]["ok"])

    def test_invoice_fields(self):
        invoice = (ROOT / "eval/corpus/modern/sonnet_h_email_invoice.txt").read_text(encoding="utf-8")
        self.assertEqual(scan_report(invoice).score.score, 75)
        texts = [invoice, "📮 " + invoice.replace("\n", "\r\n")]
        for text, js in zip(texts, browser("humanizerScan(item).readiness", texts), strict=True):
            with self.subTest(crlf="\r\n" in text):
                fields = list(re.finditer(r"\[[^\[\]\r\n]+\]", text))
                self.assertEqual(len(fields), 19)
                py = scan_report(text).readiness
                for runtime, report in [("py", py), ("js", js)]:
                    with self.subTest(runtime=runtime):
                        # JS считает кодовые единицы UTF-16, Python считает символы.
                        def offset(pos):
                            return pos if runtime == "py" else len(text[:pos].encode("utf-16-le")) // 2
                        self.assertEqual(report, [
                            {"kind": "placeholder", "text": m[0], "start": offset(m.start()), "end": offset(m.end())}
                            for m in fields
                        ])

    def test_fields_outside_crlf_fences(self):
        texts = []
        for fence in ("~~~", "```"):
            texts.extend([f"{fence}\r\n[СУММА]\r\n{fence}",
                          f"{fence}\r\n[СУММА]: /url\r\n{fence}\r\n\r\nЦена [СУММА]"])
        for text, js in zip(texts, browser("humanizerScan(item).readiness", texts), strict=True):
            with self.subTest(text=text):
                expected = [{"kind": "placeholder", "text": "[СУММА]", "start": 32, "end": 39}] if "Цена" in text else []
                self.assertEqual(scan_report(text).readiness, expected)
                self.assertEqual(js, expected)

    def test_readiness(self):
        path = ROOT / "eval/corpus/modern"
        cases = [
            ((path / "qwen25_review_reply.txt").read_text(encoding="utf-8"), ["placeholder"] * 4),
            ((path / "sonnet_h_reply_app.txt").read_text(encoding="utf-8"),
             ["wrapper", "placeholder", "note", "wrapper"]),
            ("Добрый день, [Имя] [Фамилия]!", ["placeholder", "placeholder"]),
            ("[Новая дата] [Контактная информация] [часы работы] [время] [контакт] [Email] [Площадь]",
             ["placeholder"] * 7),
            ("За [N] календарных дней или за [X дней / до указанной даты]. "
             "В [поставках / услугах] придётся [ограничить доступ / приостановить поставки].",
             ["placeholder"] * 4),
            ("[7 мая], [6 ноября], [1], [N], a[N] дней, x = [N] + 2, [N] процентов.", []),
            ("Задача. Срок = [N] дней + 2 дня. Ответ 3 × [N] дней.", []),
            ("Срок =  [N] дней + 2 дня.\nСрок =\t \u00a0\u202f  [N] дней.", []),
            ("Срок = ([N] дней + 2 дня) / 3.\nРасчёт 2 × ( ( [N] дней + 1 день) / 3).", []),
            ("Доставка ([N] дней)\n   - ([N] дней) на возврат", ["placeholder"] * 2),
            ("   - [N] дней на доставку\n  +   [N] дней на возврат", ["placeholder"] * 2),
            ("- [N] дней на доставку\n* [N] дней на возврат", ["placeholder"] * 2),
            ("Погасите долг за [N]\u00a0рабочих\u00a0дней.", ["placeholder"]),
            ("[слева/справа] [время летит] [первый / второй] [сумма квадратов] [Номер один]", []),
            ("[приостановить  / передать  ] [услуги/почитать]", []),
            ("[Сумма](url) [Email][id] [описание][контакт] [Срок][]\n\n[контакт]: https://example.org", []),
            (" [Имя]: /name\n  [СУММА]: #sum\n   [Email]: contacts.html", []),
            ("[Сумма]:\n  https://example.org", []),
            ("Подробнее в [Сумма].\n\n[Сумма]: /prices", []),
            ('[Имя]: /people "Наши контакты"\n[Сумма]:\n  <https://example.org/a b> (Счёт)\n'
             "[Контакт]: contacts.html 'Связаться с нами'  \n\n[Имя] [Сумма] [Контакт]", []),
            ("[Имя]: добрый день!\n\nС уважением, [Имя]: менеджер по продажам.", ["placeholder"] * 2),
            ("Шаблон письма клиенту\n[Имя]: [Телефон]\nУважаемый [Имя]!", ["placeholder"] * 3),
            ("[Имя]: ../contacts/phone.html\n\nНайдите в [Имя].", []),
            ('[Имя]: /people "Наши контакты" и примечание.\n\n[Имя]', ["placeholder"] * 2),
            ("[НОВАЯ ДАТА].\r\n\r\n  [новая   дата]:\r\n  /date", []),
            ("[Сумма]\n\n~~~\n[Сумма]: /prices\n~~~", ["placeholder"]),
            ("Здравствуйте, [Имя]: мы получили ваше письмо. Стоимость [СУММА]: оплатите до пятницы.",
             ["placeholder"] * 2),
            ("«[Номер]» [N] дневников\n\n> [Сумма]\n[Email]\n\n~~~\n[Контакты]\n~~~", []),
            ((path / "gemma3_product_headphones.txt").read_text(encoding="utf-8"), ["placeholder"] * 6),
            ("[Укажите тип товара] [Добавьте условия доставки]", ["placeholder"] * 2),
            ("[Укажите адрес](url) [Добавьте описание][id]", []),
            ("[Имя][id] и [Имя](url)", []),
            ("🍎 Заполните [Имя] и [Дата].", ["placeholder", "placeholder"]),
            ("[Имя](https://example.org) и «[Дата]». Если нужно, я помогу.", []),
            ("В документации ниже пример.\n\n> [Имя]\n\nКод `[Дата]`.\n~~~\n[Имя]\n~~~", []),
            ("Уберите заметку перед отправкой? Ответ редактору в пятницу.", []),
        ]
        results = browser("humanizerScan(item).readiness.map(x => [x.kind, x.text, item.slice(x.start,x.end)])",
                          [t for t, _ in cases])
        for (text, expected), js in zip(cases, results, strict=True):
            with self.subTest(text=text[:60]):
                sr = scan_report(text).as_dict()
                hits = sr["readiness"]
                self.assertEqual([h["kind"] for h in hits], expected)
                self.assertEqual([[h["kind"], h["text"], text[h["start"]:h["end"]]] for h in hits], js)
                self.assertTrue(all(v == fragment for _, v, fragment in js))
        self.assertEqual(scan_report(cases[0][0]).score.score, 90)
        self.assertIn("Перед отправкой", call_tool("scan_text", {"text":cases[0][0]})["content"][0]["text"])
        self.assertIn("Перед отправкой", subprocess.check_output(
            [sys.executable, str(SCRIPTS/"scan.py"), "-"], encoding="utf-8", input="Привет, [Имя]!"))


if __name__ == "__main__":
    unittest.main()
