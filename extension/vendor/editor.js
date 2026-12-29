// Сеанс правки в памяти окна. Подключить после scan-rules.js, scan.js и hints.js.
//
// const s = humanizerEditor.create(text, genre, profile)
// Необязательный профиль сайта {dictionary: [[фраза, замена]], exceptions: [фраза]}.
// setProfile обновляет подсказки, сохраняя историю. У ban, mk и personal
// accept(item, строка) ставит свой вариант вместо выделенного диапазона.
// Чтение: s.text, original (первый текст), genre, report (humanizerScan),
// queue, index (-1 без находок), current (или null), kept (массив находок),
// accepted (число принятых правок), canUndo, canRedo. groups содержит
// по одному {items} на шаг. items ссылается на находки в queue.
// В queue находки {kind, name, cat, a, b} в порядке разбора. Для вывода в
// тексте отсортируйте копию по a, пропустив struct (у них reason, hint вместо
// координат). Все диапазоны [a, b) в единицах UTF-16, как у String.slice.
// У находки a,b для показа, у proposal точный диапазон операции:
// {type: "promo" | "intro" | "now" | "plain" | "offer" | "opening" | "closing",
//  a, b, before, after}.
// У intro операция захватывает пробел и первую букву следующего слова,
// которое может иметь свою пометку. У служебных реплик удаляются и пустые строки.
//
// select(index) выбирает находку. keep(current) оставляет её в тексте,
// keepGroup(groups[groupIndex]) оставляет все повторы текущего правила,
// revisit(keptItem) возвращает в очередь и выбирает. accept(current, value?)
// принимает предложение или заполняет поле, возвращает {a,b} нового фрагмента
// либо false. Остальные команды возвращают boolean. После любого решения,
// edit(text, genre), undo() или redo() берите объекты находок заново.
(function () {
  "use strict";

  const priority = {placeholder: 0, wrapper: 1, note: 2, personal: 3, ban: 4, mk: 5};
  const listEmoji = "эмодзи вместо маркеров списка";
  const heading = "markdown-подзаголовок ##";
  const dash = "Длинное тире";
  const groupedRules = new Set([
    dash, heading, "жирный подзаголовок **…**", listEmoji,
  ]);

  function groupFindings(queue) {
    const groups = new Map();
    for (const item of queue) {
      const id = groupedRules.has(item.name) ? item.kind + ":" + item.name : item;
      if (!groups.has(id)) groups.set(id, []);
      groups.get(id).push(item);
    }
    return Object.freeze(Array.from(groups.values(), items => Object.freeze({items: Object.freeze(items)})));
  }

  // Короткие цитаты и Markdown уже скрыты сканером. В длинных цитатах,
  // других кавычках и незакрытом коде оставляем только ручную правку.
  function protectedRanges(text) {
    const mask = new Uint8Array(text.length);
    const pairs = {"«": "»", "„": "“", "“": "”", "‘": "’", "‹": "›", '"': '"', "'": "'", "`": "`"};
    const stack = [];
    let start;
    const prose = globalThis.humanizerScanInternals.maskForeign(text);
    for (const {0: char, index} of prose.matchAll(/[«»„“”‘’‹›"'`]/gu)) {
      if (stack.at(-1) === char) {
        stack.pop();
        if (!stack.length) mask.fill(1, start, index + 1);
      } else if (pairs[char]) {
        if (!stack.length) start = index;
        stack.push(pairs[char]);
      }
    }
    if (stack.length) mask.fill(1, start);
    // Перенос строки внутри реплики не завершает её. Пустая строка
    // начинает новый абзац. CRLF читаем как один перенос.
    let dialogue = false;
    for (const m of prose.matchAll(/[^\r\n]*(?:\r\n?|\n|$)/g)) {
      const line = m[0];
      if (!line.trim()) { dialogue = false; continue; }
      // Перед репликой в той же строке слова автора можно редактировать.
      const speech = line.search(/(?:^|:)\s*[\u2013\u2014-]\s/u);
      const offset = dialogue || /^(?: {4}|\t)/.test(line) ? 0 : speech;
      if (offset >= 0) mask.fill(1, m.index + offset, m.index + line.length);
      if (speech >= 0) dialogue = true;
    }
    // Разбираем только границы тегов. Учитываем вложенные цитаты,
    // не ищем конец каждого открытого блока повторным проходом по тексту.
    const tags = [];
    for (const m of prose.matchAll(/<(\/?)(code|pre|blockquote|q)(?=[\s>])[^<>]*>/giu)) {
      const name = m[2].toLowerCase();
      if (!m[1]) {
        if (!tags.length) start = m.index;
        tags.push(name);
      } else if (tags.at(-1) === name) {
        tags.pop();
        if (!tags.length) mask.fill(1, start, m.index + m[0].length);
      }
    }
    if (tags.length) mask.fill(1, start);
    const fence = prose.search(/^ {0,3}(?:`{3,}|~{3,})/m);
    if (fence >= 0) mask.fill(1, fence);
    return mask;
  }

  function sentenceStart(text, a) {
    let i = a, lines = 0;
    while (i > 0 && /\s/u.test(text[i - 1])) {
      if (text[--i] === "\n") lines++;
    }
    if (i === 0 || lines > 1) return true;
    return i < a && /[.!?]/.test(text[i - 1]) && !/[.!?]/.test(text[i - 2]);
  }

  function replacement(text, type, a, b, after) {
    return Object.freeze({type, a, b, before: text.slice(a, b), after});
  }

  const plainPhrases = new Map([
    ["данного исследования", "этого"], ["данное решение", "это"], ["данное руководство", "это"],
    ["данный подход", "этот"], ["данный инструмент", "этот"], ["данный тариф", "этот"], ["данную технологию", "эту"],
  ]);

  function plainFor(text, a, b) {
    if (a && !/\s/u.test(text[a - 1])) return;
    const upper = text[a] === "Д";
    const startsSentence = sentenceStart(text, a);
    if (upper && !startsSentence) return;
    const noun = /^ [а-яё]+(?=$|\s|[.,!?:;](?:\s|$))/u.exec(text.slice(b));
    if (!noun) return;
    const phrase = text[a].toLowerCase() + text.slice(a + 1, b) + noun[0];
    const after = plainPhrases.get(phrase);
    if (!after) return;
    // Внутри предложения нужен явный контекст. Одного «что» недостаточно:
    // «только что данное решение» сохраняет смысл «кто-то дал».
    const left = text.slice(0, a).trimEnd();
    if (phrase === "данную технологию") {
      if (!/(?:^|\s)[Вв]$/u.test(left)) return;
    } else if (!startsSentence && !/,\s+что$/u.test(left)) {
      if (phrase !== "данного исследования" ||
          !/(?:^|\s)(?:\*\*)?(?:актуальность|цель|результаты|задачи|методы|предмет|объект)(?:\*\*)?$/iu.test(left)) return;
    }
    return replacement(text, "plain", a, b, upper ? after[0].toUpperCase() + after.slice(1) : after);
  }

  // Проверяем и подлежащее, и сказуемое. За «на данный момент я» может
  // следовать «обратил внимание вчера», где речь о конкретном эпизоде.
  const currentStates = [
    /^(?:заказ|товар|проект|ответ|доступ) (?:готов|доступен|отправлен|открыт)$/u,
    /^(?:доставка|заявка|посылка|работа) (?:готова|доступна|отправлена|завершена)$/u,
    /^(?:письмо|всё) (?:готово|доступно|отправлено)$/u,
  ];
  const presentVerbs = [
    /^(?:сервис|сайт|магазин|офис|команда|система|всё) работает$/u,
    /^мы (?:жд[её]м|работаем|готовим|проверяем|обрабатываем|ожидаем)$/u,
    /^я (?:жду|работаю|готовлю|проверяю|обрабатываю|ожидаю)$/u,
  ];

  function nowFor(text, a, b) {
    const prefix = /(?:На|В) $/u.exec(text.slice(0, a));
    if (!prefix || !sentenceStart(text, prefix.index) || /(?:^|\n)\s*\d+\.\s+$/u.test(text.slice(0, prefix.index))) return;
    const clause = /^ момент ([а-яё]+ [а-яё]+)(?=$|\s|[.,!?:;](?:\s|$))/u.exec(text.slice(b));
    if (!clause) return;
    // У «заказ готов» за пределами совпадения может быть «был» или «будет».
    // Краткая форма надёжна только в конце простого предложения.
    const end = /^(?:[.!?](?:\s|$)|\s*$)/u.test(text.slice(b + clause[0].length));
    if (presentVerbs.some(pattern => pattern.test(clause[1])) ||
        (end && currentStates.some(pattern => pattern.test(clause[1])))) {
      return replacement(text, "now", prefix.index, b + " момент".length, "Сейчас");
    }
  }

  // Просьба сохранить начало или конец и её предмет должны находиться
  // в одном предложении. Само примечание может быть в любой части текста.
  const beginning = /(?<!\p{L})(?:(?:перв|начальн|вступительн)\p{L}+\s+(?:вопрос|абзац|строк[ау]|фраз[ау]|предложение|реплик[ау])|вступление)(?!\p{L})/iu;
  const ending = /(?<!\p{L})(?:последн|финальн|заключительн|следующ)\p{L}+\s+(?:вопрос|абзац|строк[ау]|фраз[ау]|предложение|реплик[ау])(?!\p{L})/iu;
  const preserve = /(?<!\p{L})(?:остав(?:ить|ь(?:те)?|ляем)|сохран(?:ить|и(?:те)?|яем)|без изменений|дословно)(?!\p{L})/iu;
  const doNotEdit = /(?<!\p{L})не\s+(?:удал|убир|убер|убрат|трог|меня|измен|прав|редактир|сокращ)\p{L}+/iu;

  function preserveRequested(body, target) {
    for (const [sentence] of body.matchAll(/[^.!?]+/gu)) {
      if (target.test(sentence) && (preserve.test(sentence) || doNotEdit.test(sentence))) return true;
    }
    return false;
  }

  function lastParagraphFor(text, type, a) {
    const body = text.slice(0, a).trimEnd();
    if (!/[^.!?][.!?]$/u.test(body) || !/^[ \t]*\r?\n(?:[ \t]*\r?\n)+$/u.test(text.slice(body.length, a))) return;
    if (preserveRequested(body, ending)) return;
    return replacement(text, type, body.length, text.length, "");
  }

  // Не удаляем произвольный хвост после «Хотите, чтобы я». Проверяем и
  // вопрос о переработке текста, и необязательную фразу о выборе тона.
  function offerFor(text, a) {
    const question = /^Хотите, чтобы я (?:(?:сократил|переписал|доработал|адаптировал) (?:этот )?текст|сделал текст (?:короче|понятнее)|развернул эту идею дальше(?:, или изменил тон\/акцент)?)\?/u.exec(text.slice(a));
    if (!question) return;
    const tail = text.slice(a + question[0].length).trimEnd();
    if (tail && !/^ Могу сделать более (?:техническим|саркастичным|практичным)(?:(?:, | или )более (?:техническим|саркастичным|практичным)){0,2}\.$/u.test(tail)) return;
    return lastParagraphFor(text, "offer", a);
  }

  // Проверяем весь первый абзац. Одного маркера «Конечно!» или начала
  // «Вот вариант» недостаточно: дальше могут быть факты и инструкции.
  const drafts = [
    /^(?:текста|письма|поста)$/u,
    /^ответа(?: на (?:положительный |отрицательный )?отзыв(?: гостя| клиента| пользователя)?(?: в (?:Google Play|App Store))?)?$/u,
    /^описания (?:приложения|товара|продукта|услуги)(?: для (?:уч[её]та|контроля|планирования) (?:личных )?(?:финансов|расходов|бюджета))?$/u,
  ];

  function openingFor(text) {
    const head = /^(?:Конечно! )?(?:Вот|Ниже) (?:вариант|пример|варианты|несколько вариантов) ([^:\r\n]{1,180}):[ \t]*\r?\n(?:[ \t]*\r?\n)+/u.exec(text);
    if (!head) return;
    const body = text.slice(head[0].length);
    if (!body.trim() || preserveRequested(body, beginning)) return;
    const subject = head[1]
      .replace(/ \(можно (?:скопировать|использовать)(?: как есть)?(?: или (?:подправить|адаптировать) под (?:тон|стиль) бренда)?\)$/u, "")
      .replace(/, в зависимости от тона(?: и конкретики отзыва)?$/u, "")
      .replace(/, которое можно использовать для страницы в (?:App Store|Google Play)$/u, "");
    if (drafts.some(pattern => pattern.test(subject))) return replacement(text, "opening", 0, head[0].length, "");
  }

  // Только отдельный вопрос о сокращении. В скобках допускается
  // пояснение о лимите символов, оно тоже должно попасть в предпросмотр.
  function closingFor(text, a, b) {
    const line = text.slice(a, b).trimEnd();
    const question = /^Хотите,? (?:я )?(?:сделаю|подготовлю|напишу|предложу) (?:(?:более )?(?:короткий вариант|короткую версию|краткий вариант|краткую версию)|(?:текст|ответ|вариант|версию) (?:по)?короче)(.*)\?$/u.exec(line);
    if (!question || text.slice(b).trim()) return;
    if (question[1] && !/^ \((?:до|для лимита(?: символов| знаков)?(?: на (?:некоторых )?аккаунтах разработчика он)?(?: около| в)?) [1-9]\d{1,4} (?:знаков|символов)\)$/u.test(question[1])) return;
    return lastParagraphFor(text, "closing", a);
  }

  function proposalFor(text, kind, a, b) {
    const source = text.slice(a, b);
    if (kind === "mk" && source === "Хотите, чтобы я") return offerFor(text, a);
    if (kind === "ban" && /^[Дд]анн/u.test(source)) {
      if (source === "данный" && text.startsWith(" момент ", b)) return nowFor(text, a, b);
      return plainFor(text, a, b);
    }
    if (kind === "ban" && /^(?:Стоит|Важно) отметить$/u.test(source) && sentenceStart(text, a)) {
      const match = /^, что ([а-яё]+)(?=$|\s|[.,!?:;](?:\s|$))/u.exec(text.slice(b));
      if (match && (match[1].length > 1 || /^ [а-яё]/u.test(text.slice(b + match[0].length)))) {
        return replacement(text, "intro", a, b + ", что ".length + 1, match[1][0].toUpperCase());
      }
    }
    if (kind === "mk" && /^[Вв] рамках$/.test(source) && /^ акции(?=$|\s|[.,!?:;](?:\s|$))/u.test(text.slice(b))) {
      if (sentenceStart(text, a)) {
        if (source[0] === "В") return replacement(text, "promo", a, b, "По");
      } else if (source[0] === "в" && /[ \t]/.test(text[a - 1]) &&
                 /[а-яёА-ЯЁ0-9,\]]/u.test(text.slice(0, a).trimEnd().at(-1))) {
        return replacement(text, "promo", a, b, "по");
      }
    }
  }

  // Подсветка может стать короче или длиннее после правки предшествующего
  // текста. Для переноса решений сравниваем исходные границы находок.
  const extensions = new WeakMap();

  // Границы подсветки не влияют на диапазон самой операции.
  function markBounds(text, name, a, b) {
    if (name === dash) return [a, b];
    if (groupedRules.has(name) || name === "«Вот вариант:» / «Вариант 1»") {
      // Сканер захватывает перенос и отступ как признак начала строки.
      while (a < b && /\s/u.test(text[a])) a++;
      if (name === listEmoji || (name === heading && /\p{Extended_Pictographic}$/u.test(text.slice(a, b)))) {
        // Учитываем весь модификатор, включая вторую кодовую единицу UTF-16.
        const marks = /^[\p{M}\p{Emoji_Modifier}]*/u.exec(text.slice(b))[0];
        return [a, b + marks.length];
      }
    } else {
      while (a > 0 && /[\p{L}\p{M}]/u.test(text[a - 1])) a--;
    }
    while (b < text.length && /[\p{L}\p{M}]/u.test(text[b])) b++;
    return [a, b];
  }

  // Личные правила состоят из буквальных фраз, без пользовательских регулярок.
  function occurrences(text, phrase) {
    const escaped = phrase.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    // Заглядываем вперёд, чтобы увидеть и пересекающиеся вхождения.
    return text.matchAll(new RegExp("(?<![\\p{L}\\p{N}_])(?=(" + escaped + ")(?![\\p{L}\\p{N}_]))", "giu"));
  }

  function exclusions(text, profile) {
    if (!profile?.exceptions.length) return;
    const omitted = new Uint8Array(text.length);
    for (const phrase of profile.exceptions) {
      for (const m of occurrences(text, phrase)) omitted.fill(1, m.index, m.index + m[1].length);
    }
    return omitted;
  }

  function personal(text, dictionary, ignored, protectedText) {
    const lexical = globalThis.humanizerScanInternals.maskForeign(text);
    // В дополнение к маске кода не предлагать словарные замены в таблицах,
    // адресах и ссылках. Не меняем общую маску движка расширения.
    const reserved = protectedText.slice();
    const contact = new RegExp(globalThis.HUMANIZER_RULES.context_review.patterns.contact, "giu");
    for (const pattern of [contact, /^[^\n|]*\|[^\n|]*\|[^\n]*/gm]) {
      for (const m of lexical.matchAll(pattern)) reserved.fill(1, m.index, m.index + m[0].length);
    }
    const matches = [];
    for (const [phrase, after] of dictionary) {
      for (const m of occurrences(lexical, phrase)) {
        const a = m.index, b = a + m[1].length;
        if (m[1] === after || ignored?.subarray(a, b).includes(1) ||
            reserved.subarray(a, b).includes(1) || m[1] !== text.slice(a, b)) continue;
        matches.push({kind: "personal", a, b, name: phrase, cat: "Мой словарь",
          proposal: replacement(text, "personal", a, b, after)});
      }
    }
    return matches;
  }

  function collect(text, report, profile, ignored) {
    // Сканер по-прежнему показывает совпадения в юридическом тексте.
    // Стилевые замены и удаления для него не предлагаем.
    const legal = report.genre === "legal";
    const candidates = report.readiness.map(({kind, start, end, text: name}) =>
      ({kind, a: start, b: end, name, cat: ""}));
    const protectedText = protectedRanges(text);
    if (!legal && profile?.dictionary.length) {
      for (const hit of personal(text, profile.dictionary, ignored, protectedText)) candidates.push(hit);
    }
    for (const [kind, hits] of [["ban", report.effective_bans], ["mk", report.muted_markers]]) {
      for (const hit of hits) {
        for (const [start, end] of hit.positions) {
          const proposal = !legal && !protectedText[start] && proposalFor(text, kind, start, end);
          const [a, b] = markBounds(text, hit.name, start, end);
          const item = {kind, a, b, name: hit.name, cat: kind === "ban" ? "" : hit.category};
          if (proposal) item.proposal = proposal;
          candidates.push(item);
        }
      }
    }
    candidates.sort((x, y) => priority[x.kind] - priority[y.kind] || x.a - y.a || y.b - x.b);
    // Убираем пересечения до учёта оставленных мест, иначе за отвергнутым
    // запретом сразу появится маркер из второго списка на тех же буквах.
    const occupied = new Uint8Array(text.length);
    const queue = candidates.filter(({a, b}) => {
      if (occupied.subarray(a, b).includes(1)) return false;
      occupied.fill(1, a, b);
      return true;
    });
    // Длинная подсветка не должна скрыть другое замечание. У вводной
    // меняем регистр первой буквы, оставляя соседнее слово доступным.
    for (const item of queue) {
      // Анонс может попасть и в readiness, и в маркеры. Работаем
      // с единственной находкой, оставшейся после проверки пересечений.
      if (legal) continue;
      let op = item.proposal;
      if (item.a === 0 && (item.kind === "wrapper" || item.kind === "mk")) op ??= openingFor(text);
      else if (item.kind === "wrapper") op = closingFor(text, item.a, item.b);
      if (!op) continue;
      const end = op.type === "intro" ? op.b - 2 : op.b;
      // Перенос перед пустой строкой может входить в маску последней
      // реплики или пункта списка. Сам вопрос проверяем полностью.
      const start = op.type === "closing" ? item.a : op.a;
      if (protectedText.subarray(start, op.b).includes(1) ||
          ignored?.subarray(start, op.b).includes(1) ||
          occupied.subarray(op.a, item.a).includes(1) || occupied.subarray(item.b, end).includes(1)) {
        delete item.proposal;
        continue;
      }
      item.proposal = op;
      const a = op.type === "offer" ? item.a : start;
      const b = op.after === "" ? op.a + op.before.trimEnd().length : end;
      if (item.a !== a || item.b !== b) extensions.set(op, [item.a - a, b - item.b]);
      item.a = a;
      item.b = b;
    }
    for (const {reason} of report.penalties) {
      const hint = globalThis.humanizerHints.structHint(reason, report.genre);
      if (hint) queue.push({kind: "struct", name: reason, cat: "", reason, hint});
    }
    return queue;
  }

  function shift(item, {a, b, after, type}) {
    if (item.kind === "struct") return null;
    if (item.b <= a) return item;
    // У вводной соседний оборот целиком сохранился, изменилась только
    // заглавная буква. После сдвига всё равно сверим находку со сканером.
    if (item.a >= b || (type === "intro" && item.a === b - 1)) {
      const delta = after.length - (b - a);
      return {...item, a: item.a + delta, b: item.b + delta};
    }
    return null;
  }

  function key(f) {
    const extra = extensions.get(f.proposal);
    const a = extra ? f.a + extra[0] : f.a;
    const b = extra ? f.b - extra[1] : f.b;
    return JSON.stringify([f.kind, a, b, f.cat, f.name]);
  }

  function create(original = "", genre = "", profile = null) {
    // В историю попадают текст, выбор и решения. Отчёт и очередь нужны
    // только для текущего шага, при возврате к другому тексту сканируем его.
    const past = [], future = [];
    let state, report, findings, queue, groups, kept;
    function restore(next, refresh = false) {
      if (refresh || !state || state.text !== next.text || state.genre !== next.genre) {
        const ignored = exclusions(next.text, profile);
        report = globalThis.humanizerScan(next.text, next.genre, ignored);
        findings = collect(next.text, report, profile, ignored);
      }
      const keys = new Set(next.kept.map(key));
      const active = [], decisions = [];
      for (const f of findings) {
        if (keys.size && keys.has(key(f))) decisions.push(f);
        else active.push(f);
      }
      // Внешние объекты принадлежат одной ревизии. В истории общие ссылки
      // на те же решения, чтобы не копировать их при каждом «Оставить».
      const revision = items => Object.freeze(items.map(f => Object.freeze({...f})));
      queue = revision(active);
      groups = groupFindings(queue);
      kept = revision(decisions);
      state = {...next, kept: decisions, index: Math.min(Math.max(0, next.index), queue.length - 1)};
    }
    function change(update) {
      past.push(state);
      future.length = 0;
      restore({...state, ...update});
      return true;
    }
    function finishStep(update) {
      // После решения следующий шаг занимает прежнее место в списке групп.
      // В плоской очереди там может стоять ещё одно вхождение прошлой группы.
      const i = session.groupIndex;
      change(update);
      const next = groups[i] || groups.at(-1);
      state.index = next ? queue.indexOf(next.items[0]) : -1;
      return true;
    }
    function move(from, to) {
      if (!from.length) return false;
      to.push(state);
      restore(from.pop());
      return true;
    }

    restore({text: original, genre, accepted: 0, kept: [], index: 0});
    const session = {
      original,
      get text() { return state.text; },
      get genre() { return state.genre; },
      get report() { return report; },
      get queue() { return queue; },
      get groups() { return groups; },
      get groupIndex() { return groups.findIndex(g => g.items.includes(session.current)); },
      get index() { return state.index; },
      get current() { return queue[state.index] ?? null; },
      get accepted() { return state.accepted; },
      get kept() { return kept; },
      get canUndo() { return past.length > 0; },
      get canRedo() { return future.length > 0; },
      select(index) {
        if (!Number.isInteger(index) || !queue[index]) return false;
        state.index = index;
        return true;
      },
      setProfile(next) {
        profile = next;
        restore({...state, index: 0}, true);
      },
      accept(item, value) {
        if (!item || item !== session.current) return false;
        let op = item.proposal;
        if (item.kind === "placeholder") {
          if (typeof value !== "string" || !value.trim()) return false;
          op = {a: item.a, b: item.b, before: item.name, after: value.trim()};
        }
        if (typeof value === "string" && ["ban", "mk", "personal"].includes(item.kind)) {
          op = replacement(state.text, "manual", item.a, item.b, value);
        }
        if (!op || op.before === op.after || state.text.slice(op.a, op.b) !== op.before) return false;
        const text = state.text.slice(0, op.a) + op.after + state.text.slice(op.b);
        const kept = state.kept.map(f => shift(f, op)).filter(Boolean);
        finishStep({text, kept, accepted: state.accepted + 1});
        return {a: op.a, b: op.a + op.after.length};
      },
      keep(item) {
        if (!item || item !== session.current) return false;
        const update = {kept: [...state.kept, item]};
        return groups[session.groupIndex].items.length === 1 ? finishStep(update) : change(update);
      },
      keepGroup(group) {
        const i = session.groupIndex;
        if (!group || group !== groups[i] || group.items.length < 2) return false;
        return finishStep({kept: [...state.kept, ...group.items]});
      },
      revisit(item) {
        if (!kept.includes(item)) return false;
        const id = key(item);
        change({kept: kept.filter(f => f !== item)});
        return session.select(queue.findIndex(f => key(f) === id));
      },
      undo() { return move(past, future); },
      redo() { return move(future, past); },
      edit(text, genre = state.genre) {
        if (state.text === text && state.genre === genre) return false;
        return change({text, genre, accepted: 0, kept: [], index: 0});
      },
    };
    return Object.freeze(session);
  }

  globalThis.humanizerEditor = {create, exclusions};
})();
