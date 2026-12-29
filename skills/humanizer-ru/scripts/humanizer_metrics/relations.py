"""Сверка коротких фраз с теми же участниками и действиями. См. docs/facts.js."""
from __future__ import annotations

import re

MESSAGES = {
    "срок действия": "Проверьте, что и к какому сроку нужно сделать.",
    "условие действия": "Проверьте, для какого действия нужно выполнить условие.",
    "перенос отрицания": "Проверьте, к кому и к какому действию относится «не».",
    "смена ролей": "Сверьте, кто кому что передаёт.",
    "смена исполнителя": "Проверьте, кто должен выполнить действие.",
    "обязательство": "Возможность могла стать обещанием. Сверьте, что именно обещали.",
    "завершение действия": "Проверьте, завершена ли работа.",
    "новое обещание": "В правке появилось обещание «{text}». Сверьте его с исходником.",
}

# Список форм ограничен намеренно. «Сможем вернуть» и «вернём» различаются,
# но «можем вернуть» и «можем предложить возврат» не сравниваем по одному слову.
_VERBS = {
    "вернуть": "верну вернем вернет вернут", "отправить": "отправлю отправим отправит отправят",
    "прислать": "пришлю пришлем пришлет пришлют", "доставить": "доставлю доставим доставит доставят",
    "перевести": "переведу переведем переведет переведут", "оплатить": "оплачу оплатим оплатит оплатят",
    "выплатить": "выплачу выплатим выплатит выплатят", "подписать": "подпишу подпишем подпишет подпишут",
    "одобрить": "одобрю одобрим одобрит одобрят", "предоставить": "предоставлю предоставим предоставит предоставят",
    "перенести": "перенесу перенесем перенесет перенесут", "заменить": "заменю заменим заменит заменят",
    "проверить": "проверю проверим проверит проверят", "помочь": "помогу поможем поможет помогут",
    "исправить": "исправлю исправим исправит исправят", "открыть": "открою откроем откроет откроют",
    "подготовить": "подготовлю подготовим подготовит подготовят", "сделать": "сделаю сделаем сделает сделают",
    "заплатить": "заплачу заплатим заплатит заплатят", "отменить": "отменю отменим отменит отменят",
    "ответить": "отвечу ответим ответит ответят", "выдать": "выдам выдадим выдаст выдадут",
    "передать": "передам передадим передаст передадут", "перечислить": "перечислю перечислим перечислит перечислят",
    "согласовать": "согласую согласуем согласует согласуют", "закрыть": "закрою закроем закроет закроют",
    "оформить": "оформлю оформим оформит оформят", "написать": "напишу напишем напишет напишут",
    "забрать": "заберу заберем заберет заберут", "продлить": "продлю продлим продлит продлят",
}
FORMS = {modal + " " + verb: form for verb, forms in _VERBS.items()
         for modal, form in zip(("могу", "можем", "может", "могут"), forms.split(), strict=True)}
COMPLETED = {"тестируем": "протестировали", "проверяем": "проверили", "готовим": "подготовили",
             "согласовываем": "согласовали", "оформляем": "оформили", "рассматриваем": "рассмотрели"}

# В браузере нет морфологии. Нужны два известных имени и одно и то же
# действие, иначе «Вскоре проверит врач» → «Скоро проверит врач» даст тревогу.
_NAMES = (
    "александр александра алексей алена анастасия анатолий андрей анна антон арина артем "
    "борис вадим валерий виктор виктория владимир галина георгий дарья денис дмитрий "
    "евгений евгения екатерина елена иван игорь илья ирина кирилл константин ксения "
    "лариса максим марина мария михаил наталья никита николай оксана олег ольга павел "
    "петр полина роман светлана сергей татьяна федор юлия юрий яна"
)
_FUTURE = [forms.split()[2] for forms in _VERBS.values()] + [
    "рассмотрит", "утвердит", "получит", "встретит",
]

# Вход нормализован до нижнего регистра и «е», пробелы уже схлопнуты.
PATTERNS = {
    "actor": r"^(" + "|".join(_NAMES.split()) + r") ((?:" + "|".join(_FUTURE) + r") [^,]+)$",
    "deadline": (r"\b(?:до|к|после|не позднее|в) (?:понедельник[ау]?|вторник[ау]?|сред[ыеу]|четверг[ау]?|"
                 r"пятниц[ыеу]|суббот[ыеу]|воскресень[еяю]|полудня|обеда|вечера|завтра|согласования|"
                 r"подтверждения|оплаты|регистрации|получения|подписания|проверки|"
                 r"[0-9]{1,2}(?::[0-9]{2}| (?:января|февраля|марта|апреля|мая|июня|июля|августа|"
                 r"сентября|октября|ноября|декабря))?)\b"),
    "condition": r"^(если [^,]+), (.+)$|^(.+), (если [^,]+)$",
    "negative": r"\bне (?!только\b|просто\b|позднее\b)",
    "actions": r" и (?=[а-я-]+(?:ите|йте|ьте|ем|им)\b)",
    "intro": r"^(?:конечно, |(?:стоит|важно) отметить, что )?(?:мы |я )?",
    "promise": r"^(?:(?:мы|я) )?(?:обеща(?:ю|ем)|обязу(?:юсь|емся)|гарантиру(?:ю|ем))\b",
    "modal": r"\b(?:с?могу|с?можем|с?может|могут|смогут) [а-я-]+\b",
    "progress": r"\b(?:" + "|".join(COMPLETED) + r")\b",
    "transfer": (r"\b(?:переда(?:л[аи]?|ст|дут)|верн(?:ул[аи]?|ет|ут)|перев(?:ел|ела|ели|едет|едут)|"
                 r"(?:отправ|перечисл|выплат|заплат|оплат|предостав)(?:ил[аи]?|ит|ят)|"
                 r"выда(?:л[аи]?|ст|дут)|пришл(?:ет|ют)|дал[аи]?|даст)\b"),
}
_RX = {k: re.compile(v) for k, v in PATTERNS.items()}


def _unique(index, key, value):
    # Не выбирать произвольный вариант, если одна фраза встречается дважды.
    index[key] = None if key in index else value


def _words(s):
    return " ".join(sorted(s.split()))


def _statement(s):
    # В письме «Можем ответить» может превратиться в «Мы ответим».
    # Лицо сохраняется в форме глагола, местоимение и вводная фраза необязательны.
    return _words(_RX["intro"].sub("", s, count=1))


def _profile(rows):
    actions, transfers, promises, statements, actors = {}, {}, [], {}, {}
    for raw, start, end in rows:
        s = raw.replace("ё", "е")
        span = start, end
        if "·" in s:
            continue
        _unique(statements, _statement(s), span)
        actor = _RX["actor"].match(s)
        if actor:
            _unique(actors, actor[2], (actor[1], span))
        if _RX["promise"].search(s):
            promises.append(span)
        if _RX["transfer"].search(s) and "," not in s:
            # Нужны две встречные смены падежа. Перенос дополнения в начало
            # предложения без смены падежа не меняет роли.
            words = s.split()
            stems = [re.sub(r"(?:ия|ии|[аяеуюь])$", "", w) for w in words]
            dative = {k for w, k in zip(words, stems) if w.endswith(("у", "ю", "е", "ии"))}
            if dative and len(set(stems)) == len(stems):
                _unique(transfers, " ".join(sorted(stems)), (dative, span))

        cues = {}
        condition = _RX["condition"].match(s)
        if condition:
            cues["условие действия"] = condition[1] or condition[4]
            s = condition[2] or condition[3]
        if "," in s:
            continue
        for action in _RX["actions"].split(s):
            marks = cues.copy()
            for pattern, kind in (("deadline", "срок действия"), ("negative", "перенос отрицания")):
                m = _RX[pattern].search(action)
                if m:
                    marks[kind] = m[0]
                    action = action[:m.start()] + " " + action[m.end():]
            key = _words(action)
            if key:
                _unique(actions, key, (marks, span))
    return actions, transfers, promises, statements, actors


def review_relations(texts, old, new):
    """Сверять привязку оговорок по фразам, не по позиции в документе."""
    left, senders, promises, original, actors = _profile(old)
    right, receivers, revised_promises, revised, new_actors = _profile(new)
    changes = []

    def add(kind, source, target):
        start, end = target
        item = {"kind": kind, "side": "after", "start": start, "end": end,
                "text": texts[1][start:end], "before": 0, "after": 1}
        if source:
            item["original"] = texts[0][source[0]:source[1]]
        changes.append(item)

    for key, first in actors.items():
        second = new_actors.get(key)
        if first and second and first[0] != second[0]:
            add("смена исполнителя", first[1], second[1])
    for key, first in senders.items():
        second = receivers.get(key)
        if first and second and first[0] - second[0] and second[0] - first[0]:
            add("смена ролей", first[1], second[1])

    # Фраза без оговорки есть и после правки, но срок/отрицание/условие
    # осталось в другом месте. Обычная перестановка целых фраз не сработает.
    targets = {}
    for key, row in right.items():
        prior = left.get(key)
        if row and prior:
            for kind, marker in row[0].items():
                if prior[0].get(kind) != marker:
                    _unique(targets, (kind, marker), row[1])
    for key, first in left.items():
        second = right.get(key)
        if not first or not second:
            continue
        for kind, marker in first[0].items():
            other = second[0].get(kind)
            if marker == other:
                continue
            target = targets.get((kind, marker))
            # Не цитируем соседнее неизменное «не». Пропажу одиночного
            # отрицания уже проверяет editorial.review_spans.
            if target or other or kind != "перенос отрицания":
                add(kind, first[1], target or second[1])

    for raw, start, end in old:
        s = raw.replace("ё", "е")
        if _statement(s) in revised or "·" in s:
            continue
        for pattern, kind, forms in (("modal", "обязательство", FORMS),
                                     ("progress", "завершение действия", COMPLETED)):
            m = _RX[pattern].search(s)
            if not m:
                continue
            form = forms.get(m[0].removeprefix("с") if pattern == "modal" else m[0])
            if not form:
                continue
            result = s[:m.start()] + form + s[m.end():]
            key = _statement(result)
            if key not in original and revised.get(key):
                add(kind, (start, end), revised[key])
    if len(revised_promises) > len(promises):
        for start, end in revised_promises:
            if _statement(" ".join(texts[1][start:end].lower().replace("ё", "е").split())) not in original:
                add("новое обещание", None, (start, end))
    return changes
