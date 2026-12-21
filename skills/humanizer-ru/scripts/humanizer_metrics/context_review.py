"""Сопоставление коротких условий в fact-diff. Шаблоны и словари общие с docs/facts.js."""
from __future__ import annotations

import re

MESSAGES = {
    "условия оплаты": "Сверьте условия оплаты. В исходнике было «{text}».",
    "состав цены": "Сверьте, что входит в цену. В исходнике было «{text}».",
    "бесплатная услуга": "Проверьте, сохранилось ли предложение бесплатной услуги из исходника «{text}».",
    "статус": "Сверьте статус «{text}». В правке пропал знак ❌.",
    "изменение состояния": "Сверьте «{text}». Правка указывает на смену состояния.",
    "право выбора": "Сверьте «{text}». Право выбора могло превратиться в указание.",
    "частота": "Проверьте, сохранилось ли указание на изменение частоты в «{text}».",
}

# Явные пары вместо угадывания наклонения по окончаниям. В браузере нет морфологии.
COMMANDS = {verb: [form, form + "те"] for verb, form in {
    "перенести": "перенеси", "отменить": "отмени", "вернуть": "верни", "выбрать": "выбери",
    "изменить": "измени", "запросить": "запроси", "подать": "подай", "получить": "получи",
    "продлить": "продли", "забрать": "забери", "поменять": "поменяй", "расторгнуть": "расторгни",
}.items()}
COMMANDS.update({"отказаться": ["откажись", "откажитесь"], "обратиться": ["обратись", "обратитесь"]})

_FEE = r"(комиссию|абонентскую\s+плату|предоплату|доплату)"
_CHARGE = r"не\s+(?:бер[её]м|взимаем)"
_SERVICE = r"(доставк[ау]|установк[ау]|монтаж|упаковк[ау]|замен[ау]|ремонт)"
_PRICE_KINDS = ("условия оплаты", "состав цены", "бесплатная услуга")

PATTERNS = {
    "price": r"(?<!\w)([0-9]+(?:[ \u00a0\u202f][0-9]{3})*(?:[.,][0-9]+)?)\s*(?:руб(?:ль|ля|лей)?\b|₽)",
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
    return re.sub(r"\s", "", price[1]), sorted(w[:5] for w in words if w not in ("цена", "стоимость", "стоит"))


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

    price = _price_key(before)
    if price and price == _price_key(after):
        for kind in _PRICE_KINDS:
            if kind != "условия оплаты" and _RX["included"].search(after):
                continue
            for m in _RX[kind].finditer(before):
                if (m[1] or m[2]).lower()[:5] not in after.lower():
                    add(kind, 0, *m.span())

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
