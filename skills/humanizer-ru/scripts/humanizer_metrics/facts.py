"""Факт-замок как скрипт: что из фактов исходника дожило до результата.

Скилл обещает переносить числа, даты, имена, названия и ссылки без искажений и
не добавлять новых. Инструкция модели это одно, проверка другое: этот модуль
вынимает из двух текстов «факты» и сравнивает множества. Не семантика и не
фактчек: только сохранность того, что уже было, и появление того, чего не было.

Классы фактов:
- число: значение с сохранением знака, десятичного разделителя, диапазона и даты;
- величина: число вместе с распознанной единицей (проценты, рубли, масштабы);
- число словами: крупные числительные («сорок», «тысяча»), их не пересказывают;
- месяц: названия месяцев как замена дате;
- ссылка: URL и адреса вида domain.tld/path, почта: адрес целиком;
- код: содержимое инлайн-кода в бэктиках;
- имя: слово с заглавной не в начале предложения, а в начале предложения по
  тегам pymorphy3 Name/Surn/Geox/Orgn/Patr и незнакомые словарю слова, плюс
  любая латиница с заглавной («Excel», «GPT-4»).

Мелкие количества («два», «половина», «вдвое») факты мягкие: в русском они
идиоматичны («с одной стороны») и обычно пересказывают число исходника. Они
считаются, но не валят проверку.

Оговорки: «обычно», «примерно», «может», «от 5000». Снятая оговорка делает
из «обычно помогает» обещание «помогает»; она попадает в потери.

Утверждения: слова-кванторы, которые звучат как пафос, а несут факт:
«первый в России», «единственный», «впервые», «рекордный», «до сих пор».
Срезать «первый в России сервис» до «сервис» значит исказить исходник, а
не оживить его. Потерянный квантор попадает в список потерь, появившийся
выносится отдельным предупреждением: кванторы идиоматичны («первый шаг»,
«самое время»), поэтому валить проверку автоматически нельзя, но глазами
такое место обязано проверить.

Разметка: заголовки, пункты списков, строки таблиц и блочные HTML-теги. Правка
текста не должна съедать структуру документа: пропавший заголовок или пункт
попадает в потери. Снятое выделение (жирный, курсив, <strong>, <em>) только
предупреждение: шаблонный жирный сам бывает маркером, его снимают нарочно.

Цитаты от трёх слов в кавычках сверяются целиком: изменённая попадает в потери,
новая в появившиеся утверждения. Цифры не меняются, но «Анна 30, Борис 50» стало
«Анна 50, Борис 30»: такой обмен выносится отдельным предупреждением.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .context_review import AVERAGE, CONTACT
from .editorial import PROBABILITY, describe_review, review_spans
from .markdown import mask_foreign
from .morphology import get_morph

PROPER_TAGS = {"Name", "Surn", "Geox", "Orgn", "Patr"}

MONTH_RE = re.compile(
    r"\b(?:(январ|феврал|апрел|июн|июл|сентябр|октябр|ноябр|декабр)(?:ь|я|ю|ем|ём|е|и|ей|ям|ями|ях)|(март|август)(?:а|у|ом|е|ы|ов|ам|ами|ах)?|(ма)(?:й|я|ю|ем|е|и|ев|ям|ями|ях))\b",
    re.IGNORECASE,
)
CONTACT_RE = re.compile(CONTACT, re.IGNORECASE)
CODE_RE = re.compile(r"`([^`\n]+)`")
TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z\d\-]*|[А-Яа-яЁё][А-Яа-яЁё\-]*|\d[\d.,:/-]*")

# Keep numeric structure. Dates/ranges are deliberately not evaluated as arithmetic.
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])[-+−]?(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,:/-]\d+)*")
# Экспорт единиц в JS через export_web_rules.py.
TIME_UNITS = {
    "дн": r"(?:день|дня|дней|дню|днём|днем|дне|дням|днями|днях|дни|дн\.?)",
    "ч": r"(?:час(?:а|ов|у|ом|е|ы|ам|ами|ах)?|ч\.?)",
    "мин": r"(?:минут(?:а|ы|у|ой|ою|е|ам|ами|ах)?|мин\.?)",
}
DAY_KIND = {"раб": r"рабоч(?:их|ий|его|ие|им|ими|ему|ем)",
            "кал": r"календарн(?:ых|ый|ого|ые|ым|ыми|ому|ом)"}
TIME_SPACE = r"[ \t\u00a0\u202f]"
TIME_RE = re.compile(
    TIME_SPACE + r"*(?:(" + "|".join(DAY_KIND.values()) + ")" + TIME_SPACE + r"+)?(" +
    "|".join(TIME_UNITS.values()) + r")(?!\w)", re.I)
UNIT_RE = re.compile(r"\s*(%|процентн[а-яё]*\s+пункт[а-яё]*|процент(?:а|ов|у|ом|е|ы|ам|ами|ах)?|₽|руб(?:\.|л[а-яё]*)?|млн\.?|миллион[а-яё]*|млрд\.?|миллиард[а-яё]*|тыс\.?|тысяч[а-яё]*)(?![а-яёa-z])", re.I)


def numeric_facts(text: str, *, durations: dict[str, tuple[int, int]] | None = None) -> dict[str, str]:
    result = {}
    for match in NUMBER_RE.finditer(text):
        value = re.sub(r"[ \u00a0\u202f]", "", match.group()).replace(",", ".").replace("−", "-").lstrip("+")
        if re.fullmatch(r"-?\d+", value):
            value = str(int(value))
        result["число:" + value] = match.group()
        end = match.end()
        units = []
        # Scale + currency, e.g. "5 млн рублей". One scale and one unit at most.
        for _ in range(2):
            unit_match = UNIT_RE.match(text, end)
            if not unit_match:
                break
            raw = unit_match.group(1).lower()
            unit = ("п.п." if raw.startswith("процентн") else "%" if raw == "%" or raw.startswith("процент") else
                    "руб" if raw == "₽" or raw.startswith("руб") else
                    "млн" if raw.startswith(("млн", "миллион")) else
                    "млрд" if raw.startswith(("млрд", "миллиард")) else "тыс")
            units.append(unit)
            end = unit_match.end()
            if unit in ("%", "п.п.", "руб"):
                break
        duration = None if units else TIME_RE.match(text, end)
        if duration:
            prefix, raw = duration.groups()
            if prefix:
                units.append(next(label for label, rx in DAY_KIND.items() if re.fullmatch(rx, prefix, re.I)))
            units.append(next(label for label, rx in TIME_UNITS.items() if re.fullmatch(rx, raw, re.I)))
            end = duration.end()
        if units:
            key = "величина:" + value + " " + " ".join(units)
            result[key] = text[match.start():end]
            if duration and durations is not None:
                durations[key] = (match.start(), end)
    return result


SOFT_QUANTITIES = {
    "один", "два", "две", "три", "оба", "обе", "пара",
    "второй", "третий",
    "вдвое", "втрое", "дважды", "трижды",
    "половина", "треть", "четверть", "полтора",
}
HARD_NUMERALS = {
    "четыре", "пять", "шесть", "семь", "восемь", "девять", "десять",
    "одиннадцать", "двенадцать", "пятнадцать", "двадцать", "тридцать",
    "сорок", "пятьдесят", "шестьдесят", "семьдесят", "восемьдесят",
    "девяносто", "сто", "двести", "триста", "тысяча", "миллион", "миллиард",
    "десяток", "сотня", "дюжина",
}
# Кванторы-утверждения: громкие слова, за которыми стоит проверяемый факт.
CLAIM_WORDS = {
    "первый", "единственный", "впервые", "самый", "рекордный", "крупнейший",
    "старейший", "никогда", "никто", "навсегда", "беспрецедентный",
    "главный",
}
CLAIM_PHRASE_RE = re.compile(r"\bдо сих пор\b|\bв мире\b|\bв россии\b", re.IGNORECASE)
# Оговорки при факте: задают его точность («обычно», «примерно», «от 5000»).
# Скилл снимал их в 5 ответах из 25 (eval/MODERN-SKILL-CHECK.md), и строка в
# промпте не помогла, поэтому пропавшая оговорка попадает в список потерь.
# «Может показаться» это оговорка мнения, её снимать можно.
# «Риск», «один из», «только», «если», «по данным» тоже оговорки: без них
# «риск переделок» становится «переделками», условие обещанием, а чужая
# цифра своей (eval/NEW_CASES_CHECK.md).
PROBABILITY_HEDGE = re.compile("оговорка:" + PROBABILITY)
HEDGE_RE = re.compile(
    r"\b(?:" + PROBABILITY + r"|обычно|как\s+правило|часто|иногда|"
    r"примерно|приблизительно|около|почти|в\s+среднем|не\s+обязательно|не\s+всегда|"
    r"по\s+оценкам|ожида\w*|"
    r"риск\w*|(?:один|одн(?:им|ой|ого|ом|у|а|о|и|их))\s+из|(?<!\bне )только|лишь|если|по\s+данным|"
    r"(?:от|до|свыше|более|менее|больше|меньше)(?=\s+\d))\b",
    re.IGNORECASE)
# Одна сущность под разными именами не считается новым фактом.
ALIASES = {
    "ai": ("искусственный", "интеллект", "ии", "нейросеть", "модель"),
    "ии": ("искусственный", "интеллект", "ai", "нейросеть", "модель"),
    "llm": ("модель", "нейросеть", "ai", "ии"),
}


@dataclass
class Facts:
    hard: set[str] = field(default_factory=set)   # "число:13", "имя:стэнфорд", "ссылка:…"
    soft: set[str] = field(default_factory=set)   # "два", "половина"
    words: set[str] = field(default_factory=set)  # все слова в нормальной форме, для алиасов
    claims: set[str] = field(default_factory=set)  # "утверждение:первый", "утверждение:до сих пор"
    hedges: set[str] = field(default_factory=set)  # "оговорка:обычно", "оговорка:от"
    durations: dict[str, tuple[int, int]] = field(default_factory=dict)


@dataclass
class FactsDiff:
    lost: list[str]      # были в исходнике, пропали
    added: list[str]     # появились в результате, в исходнике не было
    kept: int            # жёстких фактов исходника дожило
    soft_added: list[str]
    claims_added: list[str] = field(default_factory=list)  # кванторы, которых в исходнике не было
    emphasis_lost: list[str] = field(default_factory=list)  # снятое выделение, только предупреждение
    swapped: list[str] = field(default_factory=list)  # числа обменялись опорами, только предупреждение

    review_spans: list[dict] = field(default_factory=list)

    @property
    def review(self) -> list[str]:
        # Длительности уже показаны в lost/added. Позиции нужны для перехода к тексту.
        return [describe_review(item) for item in self.review_spans if item["kind"] != "длительность"]

    @property
    def requires_review(self) -> bool:
        return any((self.lost, self.added, self.claims_added, self.swapped,
                    self.soft_added, self.emphasis_lost, self.review_spans))

    @property
    def ok(self) -> bool:
        return not self.added

    def as_dict(self) -> dict:
        return {"ok": self.ok, "lost": self.lost, "added": self.added,
                "kept": self.kept, "soft_added": self.soft_added,
                "claims_added": self.claims_added, "emphasis_lost": self.emphasis_lost,
                "swapped": self.swapped,
                "review": self.review, "review_spans": self.review_spans,
                "status": "review_required" if self.requires_review else "no_detected_changes",
                "semantic_verified": False,
                "scope": "Сопоставление извлечённых элементов; смысл и связь чисел с утверждениями не проверены."}


def _norm(word: str) -> str:
    low = word.lower().replace("ё", "е").strip("-")
    return get_morph().parse(low)[0].normal_form.replace("ё", "е")


# Начало строки и всё, что Markdown ставит перед первым словом: маркер списка
# («-», «*», «•», «1.», «2)»), цитата «>», решётки заголовка, «**» жирного,
# эмодзи-буллет. Без этого «- Говорить» или «**Тема**» давали «имя:говорить».
LINE_LEAD_RE = re.compile(r"^[ \t]*(?:(?:\d{1,3}[.)]|[^\w\s«\"'(\[])[ \t]*)*", re.MULTILINE)


def _sentence_starts(text: str) -> set[int]:
    starts = {0}
    # После двоеточия, тире, открывающей кавычки и скобки заглавная тоже бывает
    # у обычного слова («Совет: Не паникуйте», «(Например: …)»). Имя из словаря
    # (теги Name, Geox, Orgn) и незнакомое словарю слово ловятся и там.
    for m in re.finditer(r"[.!?…:;—–][*_]*\s+[*_«\"„“(]*|[«\"„“(]|\n", text):
        starts.add(m.end())
    for m in LINE_LEAD_RE.finditer(text):
        starts.add(m.end())
    return starts


def _is_proper(word: str, at_start: bool) -> bool:
    if not word[:1].isupper():
        return False
    if word.isascii():
        return True
    p = get_morph().parse(word.lower())[0]
    if PROPER_TAGS & set(p.tag.grammemes):
        return True
    if not p.is_known:
        return True
    return not at_start


def extract_facts(text: str) -> Facts:
    f = Facts()
    # Сначала код. Иначе URL захватит закрывающую кавычку и скроет текст
    # до следующей вставки кода. Длину маски сохраняем для позиций чисел.
    def blank(m: re.Match) -> str:
        return "·" * len(m.group())

    for m in CODE_RE.finditer(text):
        f.hard.add("код:" + m.group(1).strip())
    body = CODE_RE.sub(blank, text)
    for m in CONTACT_RE.finditer(body):
        if m[1]:
            f.hard.add("почта:" + m[1] + "@" + m[2].lower())
            continue
        # Путь, параметры и фрагмент могут зависеть от регистра. Схема и
        # www по-прежнему необязательны, как и слеш у корня сайта.
        url = re.sub(r"^(?:https?://)?(?:www\.)?", "", m[0].rstrip(".,;:!?"), flags=re.I)
        host, tail = re.match(r"([^/?#]*)(.*)", url).groups()
        f.hard.add("ссылка:" + host.lower() + ("" if tail == "/" else tail))
    body = CONTACT_RE.sub(blank, body)
    for m in MONTH_RE.finditer(body):
        f.hard.add("месяц:" + m.group(m.lastindex).lower())
    for m in HEDGE_RE.finditer(mask_foreign(body)):
        h = re.sub(r"\s+", " ", m.group(0).lower())
        h = ("может" if h in ("могут", "может", "возможно", "может быть") else "ожидается" if h.startswith("ожида") else
             "риск" if h.startswith("риск") else "один из" if h.endswith(" из") else h)
        f.hedges.add("оговорка:" + h)
    for m in CLAIM_PHRASE_RE.finditer(body):
        f.claims.add("утверждение:" + m.group(0).lower().replace("ё", "е"))
    f.hard.update(numeric_facts(body, durations=f.durations))
    # Начало предложения с допуском в символ: множество, а не перебор, иначе
    # на длинном тексте проверка квадратичная (100 КБ шли секунды).
    starts = {s + d for s in _sentence_starts(body) for d in (-1, 0, 1)}
    for m in TOKEN_RE.finditer(body):
        tok = m.group(0)
        if tok[0].isdigit():
            continue
        norm = _norm(tok)
        f.words.add(norm)
        if norm in SOFT_QUANTITIES:
            f.soft.add(norm)
        elif norm in CLAIM_WORDS:
            f.claims.add("утверждение:" + norm)
        elif norm in HARD_NUMERALS:
            f.hard.add("число словами:" + norm)
        elif _is_proper(tok, m.start() in starts):
            f.hard.add("имя:" + norm)
    return f


def _alias_covered(fact: str, before_words: set[str]) -> bool:
    if not fact.startswith("имя:"):
        return False
    name = fact[4:]
    return any(alias in before_words for alias in ALIASES.get(name, ()))


FENCE_RE = re.compile(r"^[ \t]{0,3}(?:`{3,}|~{3,}).*?^[ \t]{0,3}(?:`{3,}|~{3,})[ \t]*$", re.MULTILINE | re.DOTALL)
STRUCTURE_RE = {
    "заголовок": re.compile(r"^[ \t]{0,3}#{1,6}[ \t]+\S|<h[1-6][\s>]", re.MULTILINE | re.IGNORECASE),
    "пункт списка": re.compile(r"^[ \t]*(?:[-*+•]|\d{1,3}[.)])[ \t]+\S|<li[\s>]", re.MULTILINE | re.IGNORECASE),
    "строка таблицы": re.compile(r"^[ \t]*\|.*\|[ \t]*$|<tr[\s>]", re.MULTILINE | re.IGNORECASE),
    "блок HTML": re.compile(r"<(?:p|div|blockquote|ul|ol|table|section|pre)[\s>]", re.IGNORECASE),
}
EMPHASIS_RE = {
    "жирный": re.compile(r"\*\*[^*\n]+\*\*|__[^_\n]+__|<(?:strong|b)[\s>]", re.IGNORECASE),
    "курсив": re.compile(r"(?<![*\w])\*[^*\s][^*\n]*\*(?![*\w])|<(?:em|i)[\s>]", re.IGNORECASE),
}


def markup_counts(text: str) -> tuple[dict[str, int], dict[str, int]]:
    body = FENCE_RE.sub("", text)
    return ({k: len(r.findall(body)) for k, r in STRUCTURE_RE.items()},
            {k: len(r.findall(body)) for k, r in EMPHASIS_RE.items()})


QUOTE_RE = re.compile(r"«([^«»\n]+)»|„([^„“\n]+)“|“([^“”\n]+)”|\"([^\"\n]+)\"")
QUOTE_MIN_WORDS = 3  # короче это обычно название, его сверяют имена


def _quotes(text: str) -> set[str]:
    result = set()
    for m in QUOTE_RE.finditer(CODE_RE.sub(" ", FENCE_RE.sub("", text))):
        quote = re.sub(r"[*_]", "", next(g for g in m.groups() if g)).lower().replace("ё", "е")
        quote = " ".join(quote.split()).rstrip(".,;:!?…")
        if len(quote.split()) >= QUOTE_MIN_WORDS:
            result.add(quote)
    return result


# Перестановка: все числа на месте, но стоят при чужих словах. Текст режется на
# части, опора числа это существительные и имена его части. Единицы не опора:
# они ходят вместе с числом и в перечислении общие.
PART_RE = re.compile(r",(?!\d)|:(?!\d)|;|\n|[.!?…]+(?=\s|$)|\s(?:и|а|но)\s", re.IGNORECASE)
UNIT_LEMMAS = {"рубль", "доллар", "евро", "процент", "млн", "млрд", "тыс", "тысяча",
               "миллион", "миллиард", "человек", "штука", "руб"}


def _anchors(part: str) -> set[str]:
    result = set()
    for m in TOKEN_RE.finditer(part):
        tok = m.group(0)
        if tok[0].isdigit():
            continue
        p = get_morph().parse(tok.lower())[0]
        if tok.isascii() or not p.is_known or p.tag.POS == "NOUN":
            result.add(p.normal_form.replace("ё", "е"))
    return result - UNIT_LEMMAS


def _number_anchors(text: str) -> dict[str, set[str]]:
    """Опоры чисел, которые встречаются в тексте один раз и одни в своей части."""
    body = CONTACT_RE.sub(" ", CODE_RE.sub(" ", LINE_LEAD_RE.sub("", text)))
    seen: dict[str, int] = {}
    alone = {}
    for part in PART_RE.split(body):
        numbers = [k[6:] for k in numeric_facts(part) if k.startswith("число:")]
        for n in numbers:
            seen[n] = seen.get(n, 0) + 1
        if len(numbers) == 1:
            alone[numbers[0]] = _anchors(part)
    return {n: anchors for n, anchors in alone.items() if seen[n] == 1}


def number_swaps(before: str, after: str) -> list[str]:
    """Пары чисел, обменявшихся опорами. Сдвиг только одного числа не считается:
    его чаще всего даёт перефразировка, а не подмена."""
    b, a = _number_anchors(before), _number_anchors(after)
    common = sorted(b.keys() & a.keys())
    moved: dict[str, str] = {}
    for x in common:
        for y in common:
            if x == y:
                continue
            own, other = b[x] - b[y], b[y] - b[x]
            if own and not own & a[x] and other & a[x]:
                moved[x] = y
                break
    return sorted({" и ".join(sorted((x, y))) for x, y in moved.items() if y in moved})


def diff_facts(before: str, after: str) -> FactsDiff:
    b, a = extract_facts(before), extract_facts(after)
    hedges_lost = b.hedges - a.hedges
    if re.search(AVERAGE, mask_foreign(after), re.I):
        hedges_lost.discard("оговорка:в среднем")
    if any(PROBABILITY_HEDGE.fullmatch(x) for x in a.hedges):
        hedges_lost = {x for x in hedges_lost if not PROBABILITY_HEDGE.fullmatch(x)}
    lost = sorted(b.hard - a.hard) + sorted(b.claims - a.claims) + sorted(hedges_lost)
    qb, qa = _quotes(before), _quotes(after)
    lost += [f"цитата:«{q}»" for q in sorted(qb - qa)]
    (bs, be), (as_, ae) = markup_counts(before), markup_counts(after)
    lost += [f"разметка:{k} {bs[k]}→{as_[k]}" for k in bs if as_[k] < bs[k]]
    emphasis = [f"выделение:{k} {be[k]}→{ae[k]}" for k in be if ae[k] < be[k]]
    added = sorted(x for x in a.hard - b.hard if not _alias_covered(x, b.words))
    spans = review_spans(before, after)
    for side, text, source, other in (("before", before, b, a), ("after", after, a, b)):
        for key, (start, end) in source.durations.items():
            if key not in other.durations:
                spans.append({"kind": "длительность", "side": side, "start": start, "end": end,
                              "text": text[start:end], "before": int(side == "before"), "after": int(side == "after")})
    return FactsDiff(lost=lost, added=added, kept=len(b.hard & a.hard),
                     soft_added=sorted(a.soft - b.soft),
                     claims_added=sorted(a.claims - b.claims) + [f"цитата:«{q}»" for q in sorted(qa - qb)],
                     emphasis_lost=emphasis,
                     swapped=number_swaps(before, after), review_spans=spans)


def visible_losses(lost: list[str], spans: list[dict]) -> list[str]:
    """В тексте отчёта снятая оговорка уже показана с контекстом."""
    if any(h["kind"] == "возможность" and h["side"] == "before" for h in spans):
        return [x for x in lost if not PROBABILITY_HEDGE.fullmatch(x)]
    return lost


def facts_verdict(d: FactsDiff) -> str:
    scope = "Смысл, единицы вне словаря и связь чисел с утверждениями требуют ручной сверки."
    if d.added:
        return f"⚠ появились элементы, которых нет в исходнике: {len(d.added)}. {scope}"
    if d.swapped:
        return f"⚠ числа могли поменяться местами: {len(d.swapped)}. {scope}"
    if d.lost:
        return f"⚠ потеряно элементов исходника: {len(d.lost)}. Проверьте, намеренно ли. {scope}"
    if d.review_spans:
        return f"⚠ изменились условия или связи между утверждениями. {scope}"
    if d.claims_added or d.soft_added or d.emphasis_lost:
        return f"⚠ появились кванторы или количества; проверьте контекст. {scope}"
    return f"Совпало извлечённых элементов: {d.kept}; изменений в них не найдено. {scope}"
