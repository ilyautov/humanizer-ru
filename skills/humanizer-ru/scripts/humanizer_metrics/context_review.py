"""Сопоставление коротких условий в fact-diff. Шаблоны и словари общие с docs/facts.js."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass

from . import relations

MESSAGES = {
    "граница срока": "Сверьте границу срока в «{text}». Учтён ли последний день или час?",
    "средний срок": "Сверьте «{text}». Это среднее время или точный срок?",
    "валюта": "Сверьте валюту платежа в «{text}».",
    "число платежей": "Сверьте «{text}». Изменилось число упоминаний суммы.",
    "назначение платежа": "Проверьте, кому или за что назначена сумма в «{text}».",
    "период оплаты": "Сверьте период оплаты в «{text}».",
    "условие тарифа": "Сверьте комиссию и условия тарифа в «{text}».",
    "условия оплаты": "Сверьте условия оплаты. В исходнике было «{text}».",
    "состав цены": "Сверьте, что входит в цену. В исходнике было «{text}».",
    "бесплатная услуга": "Проверьте, сохранилось ли предложение бесплатной услуги из исходника «{text}».",
    "статус": "Сверьте статус «{text}». В правке пропал знак ❌.",
    "изменение состояния": "Сверьте «{text}». Правка указывает на смену состояния.",
    "право выбора": "Сверьте «{text}». Право выбора могло превратиться в указание.",
    "частота": "Проверьте, сохранилось ли указание на изменение частоты в «{text}».",
    **relations.MESSAGES,
}

# Явные пары вместо угадывания наклонения по окончаниям. В браузере нет морфологии.
COMMANDS = {verb: [form, form + "те"] for verb, form in {
    "перенести": "перенеси", "отменить": "отмени", "вернуть": "верни", "выбрать": "выбери",
    "изменить": "измени", "запросить": "запроси", "подать": "подай", "получить": "получи",
    "продлить": "продли", "забрать": "забери", "поменять": "поменяй", "расторгнуть": "расторгни",
}.items()}
COMMANDS.update({"отказаться": ["откажись", "откажитесь"], "обратиться": ["обратись", "обратитесь"]})

_FEE = r"(комисси[юя]|абонентскую\s+плату|предоплату|доплату)"
_CHARGE = r"не\s+(?:бер[её]м|взимаем|взимается)"
_SERVICE = r"(доставк[ау]|установк[ау]|монтаж|упаковк[ау]|замен[ау]|ремонт)"
_PRICE_KINDS = ("условия оплаты", "состав цены", "бесплатная услуга")
AVERAGE = r"\bсредн(?:ее\s+время|ий\s+срок|яя\s+продолжительность)\b"
_MONEY = r"([0-9]+(?:[ \u00a0\u202f][0-9]{3})*(?:[.,][0-9]+)?)"

# Общий шаблон адресов для извлечения фактов и маскирования цен в ссылках.
# Адрес почты распознаём до голого домена. Локальная часть может содержать
# точки, теги с плюсом и цифры, которые сами по себе не числовые факты.
_TAIL = r"""[^\s()<>\[\]«»"“”„\x60]+(?<![.,;:!?…])"""
_LABEL = r"[а-яёa-z0-9-]{1,63}\."
CONTACT = (
    rf"https?://{_TAIL}|"
    rf"(?<!\w)(?<![.+%-])([а-яёa-z0-9_.+%'~-]{{1,64}})@((?:{_LABEL})+[а-яёa-z]{{2,63}})(?!\w|-)|"
    rf"(?<!\w)(?<![@.-])(?:{_LABEL})+(?:ru|com|org|net|io|tech|dev|ai|su|рф)(?!\w|-)"
    rf"(?::[0-9]{{1,5}})?(?:[/?#](?:{_TAIL})?)?"
)

PATTERNS = {
    "contact": CONTACT,
    "price": (rf"(?<!\w){_MONEY}\s*(?:(тыс|млн|млрд)\.?\s*)?"
              rf"(руб(?:ль|ля|лей)?\b|евро\b|доллар(?:а|ов)?\b|[₽€$])|([₽€$])\s*{_MONEY}"),
    "priceBreak": (r"[,;](?![0-9])|[!?\r\n]|\b(?:и|а|но)\b|"
                   r"\.(?![0-9]|\s+(?:в\b|за\b|на\b|руб|евро|доллар|без\b|ежемесячно))"),
    # Парные группы задают один период для «в месяц», «за месяц» и «ежемесячно».
    "billing": (r"(?:\b(?:в|за|на)\s+|/\s*)(?:(?:од(?:ин|ну)|[0-9]+)\s+)?"
                r"(?:(минут[уы]?|мин)|(час(?:а|ов)?|ч)|(день|дня|дней|сутки|суток|сут)|(недел[юиь]|нед)"
                r"|(месяц(?:а|ев)?|мес)|(квартал(?:а|ов)?|кв)|(год[а]?|лет|г))\b"
                r"|\b(?:(поминутно)|(ежечасно)|(ежедневно|посуточно)|(еженедельно)|(ежемесячно)|(ежеквартально)|(ежегодно))\b"),
    "priceStop": (r"\b(?:цена|стоимость|стои[тм]|стоят|по|за|от|до|для|"
                  r"получ(?:ит|ат|ил[аи]?)|плат[ия]т|оплат[ия]т|рублей|тариф)\b"),
    "inclusive": r"\b(?:(?:до|по)\s+[^.!?;,\r\n]{1,50}\s+)?включительно\b",
    "average": (rf"(?:{AVERAGE}|\bв\s+среднем\b)[^.!?;\r\n]{{0,80}}?\b[0-9]+\s+"
                r"(?:день|дня|дней|час(?:а|ов)?|минут[аы]?|секунд[аы]?|недел[яиь]|месяц(?:а|ев)?)\b"),
    "audience": r"\bдля\s+([а-яё-]+)",
    "commission": r"\b(?:комиссии|сборов)\s+нет\b",
    "условия оплаты": r"\bбез\s+(абонентской\s+платы|комиссии|предоплаты|доплаты)\b",
    "состав цены": r"\bс\s+уч[её]том\s+(доставки|установки|монтажа|упаковки|комиссии|налога|ндс)\b",
    "бесплатная услуга": (rf"\b(?:(?:(?:могу|можем)\s+предложить\s+(?:вам\s+)?)?бесплатн(?:ую|ая|ый)\s+{_SERVICE}"
                          rf"|{_SERVICE}\s+бесплат(?:н(?:ая|а|ый|о)|ен))\b"),
    "noCharge": rf"\b(?:{_FEE}\s+{_CHARGE}|{_CHARGE}\s+{_FEE})\b",
    "included": r"\bза (?:наш|свой) сч[её]т\b",
    "status": (r"^[ \t]*(?:[-*][ \t]+)?(?:(✅|❌)\ufe0f?[ \t]*)?([а-яё-]+)[ \t]+(?:(?:(?:ещ[её]|пока)[ \t]+)?(не[ \t]+))?"
               r"((?:отправлен|оплачен|выполнен|подтвержд[её]н|принят|получен|одобрен)[аоы]?)[.!]?[ \t]*\r?$"),
    "sentence": r"[^.!?;\r\n]+",
    "state": r"^([а-яё-]+) является ([а-яё-]+)$",
    "became": r"^([а-яё-]+) стал[аои]? ([а-яё-]+)$",
    "right": r"^(?:(?:ты )?(?:имеешь право|вправе)|(?:вы )?(?:имеете право|вправе)) ([а-яё-]+) (.+)$",
    "frequency": r"\bвс[её] (?:чаще|реже)\b",
    "history": r"\b(?:раньше|прежде|до этого|теперь)\b",
    "trend": r"\b(?:частот[ауы]|дол[яюи])\b",
}

_RX = {k: re.compile(p, re.I | re.M) for k, p in PATTERNS.items()}


@dataclass
class _Charge:
    start: int
    end: int
    anchors: tuple[str, ...]
    period: int | None
    terms: tuple[str, ...]


def _charges(body: str) -> dict[str, list[_Charge]]:
    """Сохраняем все вхождения суммы. У общей строки с несколькими ценами
    не угадываем, какой из них принадлежит оговорка."""
    result = defaultdict(list)
    if not _RX["price"].search(body):
        return result
    start = 0
    for end, following in [m.span() for m in _RX["priceBreak"].finditer(body)] + [(len(body), len(body))]:
        part = body[start:end]
        chunk = part.strip()
        pos = start + len(part) - len(part.lstrip())
        start = following
        prices = list(_RX["price"].finditer(chunk))
        for price in prices:
            number = re.sub(r"\s", "", price[1] or price[5]).replace(",", ".")
            token = (price[3] or price[4]).lower()
            currency = "₽" if token.startswith("руб") else "€" if token == "евро" else "$" if token.startswith("доллар") else token
            key = number + (price[2] or "").lower() + "/" + currency
            if len(prices) > 1 or len(chunk) > 240:
                result[key].append(_Charge(pos + price.start(), pos + price.end(), (), None, ()))
                continue
            rest = chunk[:price.start()] + " " + chunk[price.end():]
            bill = _RX["billing"].search(rest)
            period = (bill.lastindex - 1) % 7 if bill else None
            rest = _RX["billing"].sub(" ", rest)
            terms = []
            for kind in (*_PRICE_KINDS, "noCharge", "commission"):
                for m in _RX[kind].finditer(rest):
                    term = "комис" if kind == "commission" else (m[1] or m[2]).lower()[:5]
                    terms.append(("" if kind in ("noCharge", "commission", "условия оплаты") else kind) + term)
                rest = _RX[kind].sub(" ", rest)
            audience = _RX["audience"].search(rest)
            words = [audience[1]] if audience else re.findall("[а-яёa-z]{3,}", _RX["priceStop"].sub(" ", rest), re.I)
            anchors = tuple(sorted(word.lower().replace("ё", "е")[:5] for word in words))
            result[key].append(_Charge(pos, pos + len(chunk), anchors, period, tuple(sorted(terms))))
    return result


def _price_changes(before: str, after: str, add, reported: bool):
    old, new = _charges(before), _charges(after)
    one = len(old) == len(new) == 1
    amounts = {key.split("/")[0] for key in new}
    for key, a in old.items():
        b = new.get(key, [])
        if not b:
            if key.split("/")[0] in amounts:
                add("валюта", 0, a[0].start, a[0].end)
            continue  # Саму потерю суммы уже показывает сравнение чисел.
        if len(a) != len(b):
            side = int(len(a) < len(b))
            longer, shorter = (b, a) if side else (a, b)
            kept = Counter(row.anchors for row in shorter)
            for row in longer:
                if kept[row.anchors]:
                    kept[row.anchors] -= 1
                else:
                    add("число платежей", side, row.start, row.end)
            continue
        # Отделяем смену периода или условия от перестановки строк в прайсе.
        same_anchors = Counter(x.anchors for x in a) == Counter(x.anchors for x in b)
        for field, kind in (("period", "период оплаты"), ("terms", "условие тарифа")):
            if field == "terms" and one and len(a) == 1:
                # При одной цене «доставка включена» и «комиссию не берём»
                # могут оказаться в отдельном предложении.
                if reported or (_RX["included"].search(after) and all(len(t) > 5 for t in a[0].terms + b[0].terms)):
                    continue
                if a[0].terms and not b[0].terms and all(
                    (len(t) > 5 and t[-5:] in after.lower()) or
                    (t == "комис" and _RX["commission"].search(after)) or
                    any((m[1] or m[2]).lower()[:5] == t for m in _RX["noCharge"].finditer(after))
                    for t in a[0].terms
                ):
                    continue
            def signature(row):
                return (row.anchors if same_anchors else (), getattr(row, field))

            kept = Counter(signature(x) for x in b)
            for row in a:
                identity = signature(row)
                if kept[identity]:
                    kept[identity] -= 1
                else:
                    add(kind, 0, row.start, row.end)
        if not same_anchors:
            # Перестановка слов внутри фразы допустима. Сверку предлагаем,
            # когда у суммы не осталось ни одной прежней опоры.
            surviving = {word for row in b for word in row.anchors}
            for row in a:
                if row.anchors and surviving and surviving.isdisjoint(row.anchors):
                    add("назначение платежа", 0, row.start, row.end)


def _price_key(body: str) -> tuple | None:
    # Один короткий оффер с одной суммой. Сверяем и остальной текст, чтобы
    # перефразированную услугу («за наш счёт») не принять за удалённую.
    if len(body) > 400:
        return None
    price = _RX["price"].search(body)
    if not price:
        return None
    rest = body[:price.start()] + " " + body[price.end():]
    if re.search(r"[0-9]", rest):
        return None
    for kind in _PRICE_KINDS:
        rest = _RX[kind].sub(" ", rest)
    words = re.findall("[а-яё-]+", rest.lower())
    return re.sub(r"\s", "", price[1] or price[5]), sorted(w[:5] for w in words if w not in ("цена", "стоимость", "стоит"))


def _sentences(body: str):
    for m in _RX["sentence"].finditer(body):
        if len(m[0]) > 180 or body[m.end():m.end() + 1] == "?":
            continue
        value = m[0].strip()
        if value:
            start = m.start() + len(m[0]) - len(m[0].lstrip())
            yield " ".join(value.lower().split()), start, start + len(value)


def _statuses(body: str) -> dict:
    rows = {}
    for m in _RX["status"].finditer(body):
        key = m[2].lower(), m[4].lower()
        rows[key] = None if key in rows else m
    return rows


def _fee_negations(before: str, after: str) -> set[int]:
    # Исключаем только «не», которое заменило «без» при той же плате.
    def fees(body, kind):
        for m in _RX[kind].finditer(body):
            yield (m[1] or m[2]).lower()[:5], m

    replaced = {k for k, _ in fees(before, "условия оплаты")}
    if not replaced:
        return set()
    replaced.difference_update(k for k, _ in fees(after, "условия оплаты"))
    replaced.difference_update(k for k, _ in fees(before, "noCharge"))
    offsets = set()
    for key, m in fees(after, "noCharge"):
        if key in replaced:
            offsets.add(m.start() + m[0].lower().index("не", len(m[1] or "")))
            replaced.remove(key)
    return offsets


def context_changes(texts: tuple[str, str], masked: tuple[str, str]) -> tuple[list[dict], set[int]]:
    """Вернуть точные фрагменты и позиции «не», заменивших равнозначный знак или оборот."""
    before, after = masked
    changes, equivalent = [], _fee_negations(before, after)

    def add(kind, side, start, end):
        changes.append({"kind": kind, "side": ("before", "after")[side], "start": start, "end": end,
                        "text": texts[side][start:end], "before": 1 - side, "after": side})

    before, after = (_RX["contact"].sub(lambda m: "·" * len(m[0]), s) for s in masked)
    for key, kind in (("inclusive", "граница срока"), ("average", "средний срок")):
        groups = [list(_RX[key].finditer(body)) for body in (before, after)]
        if len(groups[0]) != len(groups[1]):
            side = int(len(groups[1]) > len(groups[0]))
            survivors = {m[0].lower() for m in groups[1 - side]}
            match = next((m for m in groups[side] if m[0].lower() not in survivors), groups[side][0])
            add(kind, side, *match.span())

    price = _price_key(before)
    single = price is not None and price == _price_key(after)
    if single:
        for kind in _PRICE_KINDS:
            if kind != "условия оплаты" and _RX["included"].search(after):
                continue
            for m in _RX[kind].finditer(before):
                if (m[1] or m[2]).lower()[:5] not in after.lower():
                    add(kind, 0, *m.span())

    _price_changes(before, after, add, any(x["kind"] in _PRICE_KINDS for x in changes))
    # Условие может стоять отдельной строкой с несколькими тарифами.
    if _RX["price"].search(before) and not any(x["kind"] in ("условие тарифа", "условия оплаты") for x in changes):
        revised = after.lower()
        for m in _RX["условия оплаты"].finditer(before):
            term = m[1].lower()[:5]
            if term not in revised and not (term == "комис" and _RX["commission"].search(after)):
                add("условия оплаты", 0, *m.span())

    # Не исключаем «не» в других утверждениях, даже в той же строке.
    if "❌" in before and "✅" in before:
        targets = _statuses(after)
        for key, m in _statuses(before).items():
            target = targets.get(key)
            if not m or not target or m[1] != "❌" or m[3]:
                continue
            if target[3]:
                equivalent.add(target.start(3))
            elif target[1] != "❌":
                add("статус", 0, m.start(1), m.end(4))

    # Состояние сопоставляем по предмету и свойству. Для действия и частоты
    # допускаем перестановку слов, но требуем сохранения всех остальных слов.
    old, new = list(_sentences(before)), list(_sentences(after))
    changes.extend(relations.review_relations(texts, old, new))
    original = {s for s, _, _ in old}
    revised = {s for s, _, _ in new}
    transitions = {}
    history = _RX["history"].search(before)
    trend = _RX["trend"].search(after)
    for s, start, end in new:
        m = _RX["became"].match(s)
        if m and not history and s not in original:
            transitions[m.groups()] = (start, end)
    actions = {tuple(sorted(s.split())) for s, _, _ in new if s not in original}
    for s, start, end in old:
        if s in revised:
            continue
        state = _RX["state"].match(s)
        if state and state.groups() in transitions:
            add("изменение состояния", 1, *transitions.pop(state.groups()))
        right = _RX["right"].match(s)
        if right and right[1] in COMMANDS:
            if any(tuple(sorted([form, *right[2].split()])) in actions for form in COMMANDS[right[1]]):
                add("право выбора", 0, start, end)
        if _RX["frequency"].search(s) and not trend:
            rest = _RX["frequency"].sub("", s, count=1).split()
            if len(rest) >= 2 and tuple(sorted(rest)) in actions:
                add("частота", 0, start, end)
    return changes, equivalent
