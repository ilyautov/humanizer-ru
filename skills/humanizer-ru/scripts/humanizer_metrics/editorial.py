"""Editorial prompts independent of style scoring. Patterns exported to JS."""
from __future__ import annotations

import re

from .context_review import MESSAGES, context_changes
from .markdown import mask_foreign

# Варианты через косую черту считаем полем, только если все пункты одной
# категории. Формулировки действий могут быть длиннее названий полей.
_SERVICE = r"(?:услуг(?:ах|и)|поставк(?:ах|и)|доступе?(?: к [а-яё -]{1,32})?)(?<! )"
_ACTION = (r"(?:приостановить|ограничить|отменить|продлить|возобновить|расторгнуть|передать|начислить)"
           r" [а-яё][^\[\]/\r\n]{0,59}(?<! )")
_DAYS = r"(?:(?:рабочих|календарных)[ \t\u00a0\u202f]+)?дней"
# Ссылка по метке может предшествовать её определению, адрес может быть на следующей строке.
# После адреса допустим только заголовок. Обычная фраза после двоеточия сохраняет поле.
_LINK_DEFINITION = re.compile(
    r"^ {0,3}\[([^\[\]\r\n]+)\]:[ \t]*(?:\r?\n[ \t]*)?"
    r"(?:<[^<>\r\n]*>|(?!\[[^\[\]\r\n]+\](?=\s|$))[^\s<>]+)"  # [Имя]: [Телефон] содержит два поля
    r"""(?:[ \t]+(?:"[^"\r\n]*"|'[^'\r\n]*'|\([^()\r\n]*\)))?[ \t]*\r?$""", re.M)

READINESS = {
    "placeholder": (
        r"(?<!\])\[(?:"
        r"(?:ваш(?:е|а|и)?|имя|название|дата|компания|должность|указать|число|телефон|"
        r"ссылка|город|продукт|причина|адрес|фамилия|вставьте)\b[^\[\]\r\n]{0,60}|"
        r"(?:укажите|добавьте) [^\[\]\r\n]{1,140}|"
        r"номер|сумма|валюта|срок|новая дата|контакт(?:ы|ная информация)?|часы работы|время|email|площадь|"
        r"реквизиты(?: */ *ссылка на сч[её]т)?|"
        rf"(?<!\w\[)n(?=\][ \t\u00a0\u202f]+{_DAYS}\b)|"
        rf"[xn] {_DAYS}(?: */ *до (?:(?:конкретной|указанной) )?даты)?|"
        rf"{_SERVICE}(?: */ *{_SERVICE}){{1,3}}|{_ACTION}(?: */ *{_ACTION}){{1,3}}|"
        r"[^\[\]\s]{1,40}@(?:ваш[-.]домен|example)\.[a-zа-я]{2,12}"
        r")\](?![(\[])"
    ),
    "wrapper": (r"^[ \t]*(?:вот (?:вариант|пример) (?:ответа|текста|письма|поста)[^\n:]{0,180}:|"
                r"хотите,? (?:я )?(?:сделаю|подготовлю|напишу|предложу) [^\n?]{0,90}"
                r"(?:вариант|версию|короче)[^\n?]{0,120}\?)[ \t]*\r?$"),
    "note": (r"^[ \t]*(?:пара замечаний|примечани[ея] (?:для редактора|для заказчика|редактору)|"
             r"перед публикацией проверьте)[ \t]*:[ \t]*\r?$"),
}
LABELS = {"placeholder": "Поле для заполнения", "wrapper": "Служебная реплика",
          "note": "Редакторская пометка"}


ACTIONS = {
    "placeholder": "Подставьте проверенные данные. В шаблоне поле можно оставить.",
    "wrapper": "Уберите реплику, если она относится к работе с черновиком.",
    "note": "Выполните указание и уберите пометку из отправляемого текста.",
}
FACTS_HELP = ("facts.ok=true означает только отсутствие новых жёстких элементов. "
              "При этом возможен facts.status=review_required.")


def _reference_label(label: str) -> str:
    return " ".join(label.lower().split())


def _after_operator(text: str, start: int) -> bool:
    pos = start
    while pos and text[pos - 1] not in "\r\n" and (text[pos - 1] == "(" or text[pos - 1].isspace()):
        pos -= 1
    if not pos or text[pos - 1] not in "=+*×÷/−-":
        return False
    # Знак с отступом в начале строки может открывать пункт списка.
    if pos < start and text[pos] != "(" and text[pos - 1] in "*+-":
        pos -= 1
        while pos and text[pos - 1] in " \t":
            pos -= 1
        return bool(pos and text[pos - 1] not in "\r\n")
    return True


def readiness(text: str) -> list[dict]:
    masked = mask_foreign(text)
    references = {_reference_label(m[1]) for m in _LINK_DEFINITION.finditer(masked)}
    hits = []
    for kind, pattern in READINESS.items():
        for m in re.finditer(pattern, masked, re.IGNORECASE | re.MULTILINE):
            if kind == "placeholder":
                label = _reference_label(m[0][1:-1])
                if label in references or (label == "n" and _after_operator(masked, m.start())):
                    continue
            hits.append({"kind": kind, "start": m.start(), "end": m.end(), "text": text[m.start():m.end()]})
    return sorted(hits, key=lambda h: h["start"])


def readiness_lines(hits: list[dict]) -> list[str]:
    if not hits:
        return []
    lines = [f"Перед отправкой (мест для проверки: {len(hits)})"]
    lines.extend(f"  {LABELS[h['kind']]} [{h['start']}]: {h['text']}" for h in hits)
    lines.extend("  " + ACTIONS[kind] for kind in dict.fromkeys(h["kind"] for h in hits))
    return lines


# Метафоры и интонацию проверяет редактор. Здесь лишь наблюдаемые изменения
# в числе ограничителей. Синонимы с одинаковой функцией считаем вместе.
PROBABILITY = (r"(?:может\s+быть|мо(?:жет|гут)(?!\s+показаться\b)|возможно|"
               r"вероятно|скорее\s+всего|предположительно)")
REVIEW_RULES = {
    "отрицание": r"\bне\b(?!\s+(?:только|просто)\b)",
    "ограничение": r"(?<!\bне )\b(?:только|лишь)\b",
    "условие": r"\bесли\b",
    "возможность": r"\b" + PROBABILITY + r"\b",
    # «Планируем» и «намерены» взаимозаменяемы. Не захватываем «план»,
    # «планирование» и «намеренно», у них есть другие значения.
    "намерение": (r"\b(?:планиру(?:ю|ешь|ет|ем|ете|ют|ется|ются)|"
                  r"(?:за)?планировал(?:[аои]|ся|ась|ось|ись)?|запланирован[аоы]?|намерен[аоы]?)\b"),
    "источник": r"\bпо\s+данным\b",
    "верхняя граница": r"\bдо(?=\s+\d)",
    "нижняя граница": r"\bот(?=\s+\d)",
    "после указанного срока": r"\bпосле(?=\s+\d)",
    "причинная связь": r"\b(?:поэтому|потому\s+что|из-за|благодаря|в\s+результате|прив(?:ел|ёл|ела|ело|ели)\s+к)\b",
}


def review_spans(before: str, after: str) -> list[dict]:
    """Prefer unmatched context when the same cue occurs several times."""
    texts = (before, after)
    masked = tuple(mask_foreign(t) for t in texts)
    contextual, equivalent = context_changes(texts, masked)
    changed = []
    for kind, pattern in REVIEW_RULES.items():
        groups = []
        for side, body in enumerate(masked):
            occurrences = []
            for m in re.finditer(pattern, body, re.I):
                if kind == "отрицание" and side == 1 and m.start() in equivalent:
                    continue
                # Bound the excerpt even on long one-line input.
                left = body[max(0, m.start() - 38):m.start()]
                right = body[m.end():m.end() + 46]
                start = m.start() - len(re.split(r"[.!?\n]", left)[-1].lstrip())
                end = m.end() + len(re.split(r"[.!?\n]", right)[0].rstrip())
                occurrences.append((start, end, body[start:end]))
            groups.append(occurrences)
        if len(groups[0]) == len(groups[1]):
            continue
        side = int(len(groups[1]) > len(groups[0]))
        other = {excerpt for _, _, excerpt in groups[1 - side]}
        start, end, _ = next((hit for hit in groups[side] if hit[2] not in other), groups[side][0])
        changed.append({"kind": kind, "side": ("before", "after")[side],
                        "start": start, "end": end, "text": texts[side][start:end],
                        "before": len(groups[0]), "after": len(groups[1])})
    return changed + contextual


def describe_review(item: dict) -> str:
    if item["kind"] in MESSAGES:
        message = MESSAGES[item["kind"]].format(text=item["text"])
        if "original" in item:
            message += f' В исходнике «{item["original"]}». В правке «{item["text"]}».'
        return message
    side = "исходник" if item["side"] == "before" else "правка"
    return (f"Сверьте фрагмент ({side}) «{item['text']}». "
            f"Изменился маркер «{item['kind']}» ({item['before']} → {item['after']}).")
