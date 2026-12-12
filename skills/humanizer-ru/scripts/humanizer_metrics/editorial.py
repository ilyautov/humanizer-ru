"""Editorial prompts independent of style scoring. Patterns exported to JS."""
from __future__ import annotations

import re

from .markdown import mask_foreign

READINESS = {
    "placeholder": (r"\[(?:(?:ваш(?:е|а|и)?|имя|название|дата|компания|должность|указать|число|телефон|"
                    r"ссылка|город|продукт|причина|адрес|фамилия|вставьте)\b[^\]\n]{0,60}|"
                    r"[^\]\s]{1,40}@(?:ваш[-.]домен|example)\.[a-zа-я]{2,12})\](?![(\[])"),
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


def readiness(text: str) -> list[dict]:
    masked = mask_foreign(text)
    hits = [{"kind": kind, "start": m.start(), "end": m.end(), "text": text[m.start():m.end()]}
            for kind, pattern in READINESS.items()
            for m in re.finditer(pattern, masked, re.IGNORECASE | re.MULTILINE)]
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
    changed = []
    for kind, pattern in REVIEW_RULES.items():
        groups = []
        for body in masked:
            occurrences = []
            for m in re.finditer(pattern, body, re.I):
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
    return changed


def describe_review(item: dict) -> str:
    side = "исходник" if item["side"] == "before" else "правка"
    return (f"Сверьте фрагмент ({side}) «{item['text']}». "
            f"Изменился маркер «{item['kind']}» ({item['before']} → {item['after']}).")
