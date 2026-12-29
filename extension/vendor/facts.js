// humanizer-ru: браузерный факт-замок, общий для сайта (audit.js) и
// Chrome-расширения (extension/vendor/facts.js, копию кладёт
// scripts/build_extension.py). Без DOM: только извлечение фактов и разница
// «было и стало». Экспорт: globalThis.humanizerFacts = { extractFacts, factsDiff }.
(function () {
  "use strict";
  // --- Факт-замок в браузере ---------------------------------------------------
  // Упрощённый порт humanizer_metrics/facts.py без морфологии: числа, ссылки,
  // месяцы, имена с заглавной не в начале предложения, латиница с заглавной,
  // крупные числительные словами и кванторы-утверждения («единственный»,
  // «впервые»). Сравниваются множества: что пропало и что появилось.
  const CONTACT_RE = new RegExp(globalThis.HUMANIZER_RULES.context_review.patterns.contact, "giu");
  const CODE_RE = /`([^`\n]+)`/g;
  // Левая граница входит в совпадение, правая только проверяется: один
  // разделитель может стоять между соседними фактами.
  const MONTH_RE = /(?:^|[^\p{L}\p{N}_])((?:(январ|феврал|апрел|июн|июл|сентябр|октябр|ноябр|декабр)(?:ь|я|ю|ем|ём|е|и|ей|ям|ями|ях)|(март|август)(?:а|у|ом|е|ы|ов|ам|ами|ах)?|(ма)(?:й|я|ю|ем|е|и|ев|ям|ями|ях)))(?![\p{L}\p{N}_])/giu;
  const TOKEN_RE = /[A-Za-z][A-Za-z\d-]*|[А-Яа-яЁё][А-Яа-яЁё-]*|\d[\d.,:/-]*/g;
  const CLAIM_PHRASE_RE = /(?:^|[^\p{L}\p{N}_])(до сих пор|в мире|в россии)(?![\p{L}\p{N}_])/giu;
  const HARD_NUMERALS = new Set(["четыре", "пять", "шесть", "семь", "восемь", "девять", "десять", "одиннадцать", "двенадцать", "пятнадцать", "двадцать", "тридцать", "сорок", "пятьдесят", "шестьдесят", "семьдесят", "восемьдесят", "девяносто", "сто", "двести", "триста", "тысяча", "миллион", "миллиард", "десяток", "сотня", "дюжина"]);
  // Кванторы ловятся по основе с любым окончанием: «первые», «единственная»,
  // «крупнейшим». Полные формы наречий и местоимений перечислены целиком.
  const CLAIM_RE = /^(?:перв(?:ый|ая|ое|ые|ым|ой|ых|ыми|ому|ую|ого)|единственн[а-я]+|впервые|сам(?:ый|ая|ое|ые|ым|ой|ых|ыми|ому|ую|ого)|рекордн[а-я]+|крупнейш[а-я]+|старейш[а-я]+|никогда|никто|навсегда|беспрецедентн[а-я]+)$/;
  const stem = (w) => w.toLowerCase().replace(/ё/g, "е").replace(/-+$/, "").slice(0, 5);
  function sentenceStarts(text) {
    const starts = new Set([0]);
    for (const m of text.matchAll(/[.!?…]\s+|«|\n/g)) starts.add(m.index + m[0].length);
    // Начало строки после маркера списка («-», «1.», «2)»), «>», «#», «**» и
    // эмодзи-буллета: «- Говорить» не имя. Как LINE_LEAD_RE в facts.py.
    for (const m of text.matchAll(/^[ \t]*(?:(?:\d{1,3}[.)]|[^\p{L}\p{N}_\s«"'(\[])[ \t]*)*/gmu)) starts.add(m.index + m[0].length);
    return starts;
  }
  function extractFacts(text) {
    const hard = new Map(), claims = new Map(); // ключ → как показать
    // Сначала код, иначе URL захватит закрывающую кавычку и скроет текст
    // до следующей вставки кода. Длину маски сохраняем для позиций чисел.
    for (const m of text.matchAll(CODE_RE)) hard.set("код:" + m[1].trim(), "`" + m[1].trim() + "`");
    const blank = match => "·".repeat(match.length);
    const withoutCode = text.replace(CODE_RE, blank);
    for (const m of withoutCode.matchAll(CONTACT_RE)) {
      if (m[1]) {
        hard.set("почта:" + m[1] + "@" + m[2].toLowerCase(), m[0]);
        continue;
      }
      const url = m[0].replace(/^(?:https?:\/\/)?(?:www\.)?/i, "").replace(/[.,;:!?]+$/, "");
      const [, host, tail] = url.match(/^([^/?#]*)(.*)/);
      hard.set("ссылка:" + host.toLowerCase() + (tail === "/" ? "" : tail), url);
    }
    const body = withoutCode.replace(CONTACT_RE, blank);
    const durations = new Map();
    for (const m of body.matchAll(MONTH_RE)) hard.set("месяц:" + (m[2] || m[3] || m[4]).toLowerCase(), m[1]);
    for (const m of body.matchAll(CLAIM_PHRASE_RE)) claims.set("утверждение:" + m[1].toLowerCase().replace(/ё/g, "е"), m[1]);
    // Числа целиком, с единицами («1,5» не равно «15», проценты не равны
    // процентным пунктам): humanizerNumericFacts из scan.js, как в facts.py.
    const numeric = globalThis.humanizerNumericFacts;
    if (numeric) for (const [key, value] of numeric(body, {durations})) hard.set(key, value);
    const starts = sentenceStarts(body), initials = new Set();
    for (const m of body.matchAll(TOKEN_RE)) {
      const tok = m[0], at = m.index;
      if (/^\d/.test(tok)) {
        if (numeric) continue;
        const n = tok.replace(/[.,:/-]+$/, "").replace(/,/g, ".");
        if (n) hard.set("число:" + n, tok.replace(/[.,:/-]+$/, ""));
        continue;
      }
      const low = tok.toLowerCase().replace(/ё/g, "е");
      if (HARD_NUMERALS.has(low)) { hard.set("число:" + low, tok); continue; }
      if (CLAIM_RE.test(low)) { claims.set("утверждение:" + stem(low), tok); continue; }
      if (!/^[A-ZА-ЯЁ]/.test(tok)) continue;
      if (/^[A-Za-z]/.test(tok)) { hard.set("имя:" + low, tok); continue; }
      // В начале предложения сверяем только имена, уже известные из другой версии.
      if (starts.has(at)) initials.add("имя:" + stem(low));
      else hard.set("имя:" + stem(low), tok);
    }
    return { hard, claims, initials, durations };
  }
  // Цитаты от трёх слов сверяются целиком, как _quotes в facts.py.
  function quotes(text) {
    const result = new Set();
    const body = text.replace(/^[ \t]{0,3}(?:`{3,}|~{3,})[^]*?^[ \t]{0,3}(?:`{3,}|~{3,})[ \t]*$/gm, "").replace(CODE_RE, " ");
    for (const m of body.matchAll(/«([^«»\n]+)»|„([^„“\n]+)“|“([^“”\n]+)”|"([^"\n]+)"/g)) {
      const q = (m[1] || m[2] || m[3] || m[4]).replace(/[*_]/g, "").toLowerCase().replace(/ё/g, "е").trim().replace(/\s+/g, " ").replace(/[.,;:!?…]+$/, "");
      if (q.split(" ").length >= 3) result.add(q);
    }
    return result;
  }
  // Перестановка чисел, как number_swaps в facts.py. Морфологии нет, поэтому
  // опора числа это основы всех слов его части, глаголы тоже: обмен, где вместе
  // с числом переехал глагол («выручка упала на 2%»), здесь не виден.
  const UNIT_STEMS = new Set(["рубль", "рубле", "рубля", "руб", "долла", "евро", "проце", "млн", "млрд", "тыс", "тысяч", "милли", "челов", "штук", "штука", "штуки"]);
  function numberAnchors(text) {
    const numeric = globalThis.humanizerNumericFacts;
    const seen = new Map(), alone = new Map();
    if (!numeric) return alone;
    const lead = /^[ \t]*(?:(?:\d{1,3}[.)]|[^\p{L}\p{N}_\s«"'(\[])[ \t]*)*/gmu;
    const body = text.replace(lead, "").replace(CODE_RE, " ").replace(CONTACT_RE, " ");
    for (const part of body.split(/,(?!\d)|:(?!\d)|;|\n|[.!?…]+(?=\s|$)|\s(?:и|а|но)\s/i)) {
      const numbers = [...numeric(part)].map(([k]) => k).filter((k) => k.startsWith("число:")).map((k) => k.slice(6));
      for (const n of numbers) seen.set(n, (seen.get(n) || 0) + 1);
      if (numbers.length !== 1) continue;
      const anchors = new Set();
      for (const m of part.matchAll(TOKEN_RE)) {
        if (/^\d/.test(m[0]) || m[0].length < 3) continue;
        const s = stem(m[0]);
        if (!UNIT_STEMS.has(s)) anchors.add(s);
      }
      alone.set(numbers[0], anchors);
    }
    for (const n of [...alone.keys()]) if (seen.get(n) !== 1) alone.delete(n);
    return alone;
  }
  function numberSwaps(before, after) {
    const a = numberAnchors(before), b = numberAnchors(after);
    const common = [...a.keys()].filter((n) => b.has(n)).sort();
    const moved = new Map();
    for (const x of common) {
      for (const y of common) {
        if (x === y) continue;
        const own = [...a.get(x)].filter((w) => !a.get(y).has(w));
        const other = [...a.get(y)].filter((w) => !a.get(x).has(w));
        if (own.length && !own.some((w) => b.get(x).has(w)) && other.some((w) => b.get(x).has(w))) {
          moved.set(x, y);
          break;
        }
      }
    }
    const pairs = new Set();
    for (const [x, y] of moved) if (moved.has(y)) pairs.add([x, y].sort().join(" и "));
    return [...pairs].sort();
  }
  // Парная проверка как в humanizer_metrics/context_review.py. Шаблоны, формы
  // глаголов и тексты приходят из Python вместе с остальными правилами.
  const context = globalThis.HUMANIZER_RULES.context_review;
  const rx = Object.fromEntries(Object.entries(context.patterns).map(([key, source]) =>
    [key, new RegExp(source, "imu")]));
  const matches = (body, key) => body.matchAll(new RegExp(rx[key], "gimu"));
  const priceKinds = ["условия оплаты", "состав цены", "бесплатная услуга"];
  function charges(body) {
    const groups = new Map();
    if (!rx.price.test(body)) return groups;
    let start = 0;
    for (const split of [...matches(body, "priceBreak"), {index: body.length, 0: ""}]) {
      const part = body.slice(start, split.index), chunk = part.trim();
      const pos = start + part.length - part.trimStart().length;
      start = split.index + split[0].length;
      const prices = [...matches(chunk, "price")];
      for (const p of prices) {
        const token = (p[3] || p[4]).toLowerCase();
        const currency = token.startsWith("руб") ? "₽" : token === "евро" ? "€" : token.startsWith("доллар") ? "$" : token;
        const key = (p[1] || p[5]).replace(/\s/g, "").replace(",", ".") + (p[2] || "").toLowerCase() + "/" + currency;
        if (!groups.has(key)) groups.set(key, []);
        const group = groups.get(key);
        if (prices.length > 1 || Array.from(chunk).length > 240) {
          group.push({start: pos + p.index, end: pos + p.index + p[0].length, anchors: [], period: null, terms: []});
          continue;
        }
        let rest = chunk.replace(rx.price, " ");
        const bill = rx.billing.exec(rest);
        const period = bill ? bill.slice(1).findIndex(Boolean) % 7 : null;
        rest = rest.replace(new RegExp(rx.billing, "giu"), " ");
        const terms = [];
        for (const kind of [...priceKinds, "noCharge", "commission"]) {
          for (const m of matches(rest, kind)) {
            const term = kind === "commission" ? "комис" : (m[1] || m[2]).toLowerCase().slice(0, 5);
            terms.push((["noCharge", "commission", "условия оплаты"].includes(kind) ? "" : kind) + term);
          }
          rest = rest.replace(new RegExp(rx[kind], "giu"), " ");
        }
        const audience = rx.audience.exec(rest);
        const words = audience ? [audience[1]] : rest.replace(new RegExp(rx.priceStop, "giu"), " ").match(/[а-яёa-z]{3,}/gi) || [];
        const anchors = words.map(word => word.toLowerCase().replace(/ё/g, "е").slice(0,5)).sort();
        group.push({start: pos, end: pos + chunk.length, anchors, period, terms: terms.sort()});
      }
    }
    return groups;
  }
  function unmatched(rows, other, getKey) {
    const kept = new Map();
    for (const row of other) {
      const key = JSON.stringify(getKey(row));
      kept.set(key, (kept.get(key) || 0) + 1);
    }
    return rows.filter(row => {
      const key = JSON.stringify(getKey(row));
      if (!kept.get(key)) return true;
      kept.set(key, kept.get(key) - 1);
      return false;
    });
  }
  function priceChanges(before, after, add, reported) {
    const old = charges(before), revised = charges(after);
    const one = old.size === 1 && revised.size === 1;
    const amounts = new Set([...revised.keys()].map(k => k.split("/")[0]));
    for (const [key, a] of old) {
      const b = revised.get(key);
      if (!b) {
        if (amounts.has(key.split("/")[0])) add("валюта", 0, a[0].start, a[0].end);
        continue;
      }
      if (a.length !== b.length) {
        const side = Number(a.length < b.length);
        for (const row of unmatched(side ? b : a, side ? a : b, r => r.anchors))
          add("число платежей", side, row.start, row.end);
        continue;
      }
      const sameAnchors = !unmatched(a, b, row => row.anchors).length;
      for (const [field, kind] of [["period", "период оплаты"], ["terms", "условие тарифа"]]) {
        if (field === "terms" && one && a.length === 1) {
          if (reported || (rx.included.test(after) && [...a[0].terms, ...b[0].terms].every(t => t.length > 5))) continue;
          if (a[0].terms.length && !b[0].terms.length && a[0].terms.every(t =>
            (t.length > 5 && after.toLowerCase().includes(t.slice(-5))) || (t === "комис" && rx.commission.test(after))
            || [...matches(after, "noCharge")].some(m => (m[1] || m[2]).toLowerCase().slice(0,5) === t))) continue;
        }
        for (const row of unmatched(a, b, r => [sameAnchors ? r.anchors : [], r[field]]))
          add(kind, 0, row.start, row.end);
      }
      if (!sameAnchors) {
        const surviving = new Set(b.flatMap(row => row.anchors));
        for (const row of a) {
          if (row.anchors.length && surviving.size && !row.anchors.some(word => surviving.has(word)))
            add("назначение платежа", 0, row.start, row.end);
        }
      }
    }
  }
  function priceKey(body) {
    if (body.length > 800 || Array.from(body).length > 400) return null;
    const price = rx.price.exec(body);
    if (!price) return null;
    let rest = body.replace(rx.price, " ");
    if (/\d/.test(rest)) return null;
    for (const key of priceKinds) rest = rest.replace(new RegExp(rx[key], "gimu"), " ");
    const words = rest.toLowerCase().match(/[а-яё-]+/g) || [];
    return (price[1] || price[5]).replace(/\s/g, "") + ":" + words.filter(w => !["цена", "стоимость", "стоит"].includes(w))
      .map(w => w.slice(0, 5)).sort().join(" ");
  }
  function sentences(body) {
    const result = [];
    for (const m of matches(body, "sentence")) {
      if (m[0].length > 360 || Array.from(m[0]).length > 180 || body[m.index + m[0].length] === "?") continue;
      const value = m[0].trim();
      if (!value) continue;
      const start = m.index + m[0].length - m[0].trimStart().length;
      result.push({s: value.toLowerCase().replace(/\s+/g, " "), start, end: start + value.length});
    }
    return result;
  }
  function statuses(body) {
    const rows = new Map();
    for (const m of matches(body, "status")) {
      const key = (m[2] + " " + m[4]).toLowerCase();
      // Не связываем одинаковые строки из разных заказов.
      rows.set(key, rows.has(key) ? null : m);
    }
    return rows;
  }
  function feeNegations(before, after) {
    const key = m => (m[1] || m[2]).toLowerCase().slice(0, 5);
    const replaced = new Set(Array.from(matches(before, "условия оплаты"), key));
    const offsets = new Set();
    if (!replaced.size) return offsets;
    for (const m of matches(after, "условия оплаты")) replaced.delete(key(m));
    for (const m of matches(before, "noCharge")) replaced.delete(key(m));
    for (const m of matches(after, "noCharge")) {
      if (replaced.delete(key(m))) {
        offsets.add(m.index + m[0].toLowerCase().indexOf("не", (m[1] || "").length));
      }
    }
    return offsets;
  }
  function contextChanges(texts, [before, after]) {
    const changes = [], equivalent = feeNegations(before, after);
    function add(kind, side, start, end) {
      changes.push({kind, side: side ? "after" : "before", start, end,
        text: texts[side].slice(start, end), before: 1 - side, after: side});
    }
    [before, after] = [before, after].map(s => s.replace(CONTACT_RE, m => "·".repeat(m.length)));
    for (const [key, kind] of [["inclusive", "граница срока"], ["average", "средний срок"]]) {
      const groups = [before, after].map(body => [...matches(body, key)]);
      if (groups[0].length === groups[1].length) continue;
      const side = Number(groups[1].length > groups[0].length);
      const survivors = new Set(groups[1-side].map(m => m[0].toLowerCase()));
      const m = groups[side].find(m => !survivors.has(m[0].toLowerCase())) || groups[side][0];
      add(kind, side, m.index, m.index + m[0].length);
    }
    const price = priceKey(before);
    if (price && price === priceKey(after)) {
      for (const kind of priceKinds) {
        if (kind !== "условия оплаты" && rx.included.test(after)) continue;
        for (const m of matches(before, kind)) {
          if (!after.toLowerCase().includes((m[1] || m[2]).toLowerCase().slice(0, 5))) {
            add(kind, 0, m.index, m.index + m[0].length);
          }
        }
      }
    }
    priceChanges(before, after, add, changes.some(item => priceKinds.includes(item.kind)));
    if (rx.price.test(before) && !changes.some(item => ["условие тарифа", "условия оплаты"].includes(item.kind))) {
      const revised = after.toLowerCase();
      for (const m of matches(before, "условия оплаты")) {
        const term = m[1].toLowerCase().slice(0,5);
        if (!revised.includes(term) && !(term === "комис" && rx.commission.test(after)))
          add("условия оплаты", 0, m.index, m.index + m[0].length);
      }
    }
    if (before.includes("❌") && before.includes("✅")) {
      const targets = statuses(after);
      for (const [key, m] of statuses(before)) {
        const target = targets.get(key);
        if (!m || m[1] !== "❌" || m[3] || !target) continue;
        if (target[3]) {
          equivalent.add(target.index + target[0].lastIndexOf(target[3]));
        } else if (target[1] !== "❌") {
          add("статус", 0, m.index + m[0].indexOf("❌"), m.index + m[0].lastIndexOf(m[4]) + m[4].length);
        }
      }
    }
    const old = sentences(before), revised = sentences(after);
    reviewRelations(texts, old, revised, changes);
    const originals = new Set(old.map(row => row.s)), kept = new Set(revised.map(row => row.s));
    const transitions = new Map(), actions = new Set();
    const history = rx.history.test(before);
    const sortedWords = s => s.trim().split(/\s+/).sort().join(" ");
    for (const row of revised) {
      if (originals.has(row.s)) continue;
      const state = rx.became.exec(row.s);
      if (state && !history) transitions.set(state[1] + " " + state[2], row);
      actions.add(sortedWords(row.s));
    }
    const trend = rx.trend.test(after);
    for (const {s, start, end} of old) {
      if (kept.has(s)) continue;
      const state = rx.state.exec(s);
      if (state) {
        const key = state[1] + " " + state[2], target = transitions.get(key);
        if (target) {
          add("изменение состояния", 1, target.start, target.end);
          transitions.delete(key);
        }
      }
      const right = rx.right.exec(s);
      if (right && context.commands[right[1]]) {
        if (context.commands[right[1]].some(form => actions.has(sortedWords(form + " " + right[2])))) {
          add("право выбора", 0, start, end);
        }
      }
      if (!trend && rx.frequency.test(s)) {
        const rest = sortedWords(s.replace(rx.frequency, ""));
        if (rest.includes(" ") && actions.has(rest)) add("частота", 0, start, end);
      }
    }
    return {changes, equivalent};
  }
  // Как в humanizer_metrics/relations.py. Сопоставляем фразы по словам,
  // а не по позиции, поэтому перестановка строк не переносит срок.
  function reviewRelations(texts, old, revised, changes) {
    const words = s => s.trim().split(/\s+/).sort().join(" ");
    const unique = (map, key, value) => map.set(key, map.has(key) ? null : value);
    const norm = s => s.replace(/ё/g, "е");
    const statement = s => words(s.replace(rx.intro, ""));
    function profile(rows) {
      const actions = new Map(), transfers = new Map(), promises = [], statements = new Map(), actors = new Map();
      for (const row of rows) {
        let s = norm(row.s);
        if (s.includes("·")) continue;
        unique(statements, statement(s), row);
        const actor = rx.actor.exec(s);
        if (actor) unique(actors, actor[2], {name: actor[1], row});
        if (rx.promise.test(s)) promises.push(row);
        if (rx.transfer.test(s) && !s.includes(",")) {
          const tokens = s.split(" ");
          const stems = tokens.map(w => w.replace(/(?:ия|ии|[аяеуюь])$/, ""));
          const dative = new Set(stems.filter((_, i) => /(?:[уюе]|ии)$/.test(tokens[i])));
          if (dative.size && new Set(stems).size === stems.length)
            unique(transfers, stems.sort().join(" "), {dative, row});
        }
        const condition = rx.condition.exec(s);
        if (condition) s = condition[2] || condition[3];
        if (s.includes(",")) continue;
        for (let action of s.split(rx.actions)) {
          const marks = {};
          if (condition) marks["условие действия"] = condition[1] || condition[4];
          for (const [pattern, kind] of [[rx.deadline, "срок действия"], [rx.negative, "перенос отрицания"]]) {
            const m = pattern.exec(action);
            if (m) {
              marks[kind] = m[0];
              action = action.replace(pattern, " ");
            }
          }
          const key = words(action);
          if (key) unique(actions, key, {marks, row});
        }
      }
      return {actions, transfers, promises, statements, actors};
    }
    const left = profile(old), right = profile(revised);
    function add(kind, source, {start, end}) {
      const item = {kind, side: "after", start, end, text: texts[1].slice(start, end), before: 0, after: 1};
      if (source) item.original = texts[0].slice(source.start, source.end);
      changes.push(item);
    }
    for (const [key, a] of left.actors) {
      const b = right.actors.get(key);
      if (a && b && a.name !== b.name) add("смена исполнителя", a.row, b.row);
    }
    for (const [key, a] of left.transfers) {
      const b = right.transfers.get(key);
      if (a && b && [...a.dative].some(k => !b.dative.has(k)) && [...b.dative].some(k => !a.dative.has(k)))
        add("смена ролей", a.row, b.row);
    }
    const targets = new Map();
    for (const [key, action] of right.actions) {
      const prior = left.actions.get(key);
      if (!action || !prior) continue;
      for (const [kind, marker] of Object.entries(action.marks))
        if (prior.marks[kind] !== marker) unique(targets, kind + ":" + marker, action.row);
    }
    for (const [key, a] of left.actions) {
      const b = right.actions.get(key);
      if (!a || !b) continue;
      for (const [kind, marker] of Object.entries(a.marks)) {
        if (marker === b.marks[kind]) continue;
        const target = targets.get(kind + ":" + marker);
        if (target || b.marks[kind] || kind !== "перенос отрицания") add(kind, a.row, target || b.row);
      }
    }
    for (const row of old) {
      const s = norm(row.s);
      if (right.statements.has(statement(s)) || s.includes("·")) continue;
      for (const [pattern, kind, forms] of [[rx.modal, "обязательство", context.forms],
                                           [rx.progress, "завершение действия", context.completed]]) {
        const m = pattern.exec(s);
        if (!m) continue;
        const form = forms[pattern === rx.modal ? m[0].replace(/^с/, "") : m[0]];
        if (!form) continue;
        const result = s.replace(pattern, form);
        const key = statement(result);
        if (!left.statements.has(key) && right.statements.get(key))
          add(kind, row, right.statements.get(key));
      }
    }
    if (right.promises.length > left.promises.length) {
      for (const row of right.promises)
        if (!left.statements.has(statement(norm(row.s)))) add("новое обещание", null, row);
    }
  }
  function reviewSpans(before, after) {
    const texts = [before, after];
    const masked = texts.map(globalThis.humanizerScanInternals.maskForeign);
    const contextual = contextChanges(texts, masked);
    const changes = [];
    for (const [kind, pattern] of Object.entries(globalThis.HUMANIZER_RULES.review)) {
      const groups = masked.map((body, side) => Array.from(body.matchAll(new RegExp(pattern, "giu")), m => {
        if (kind === "отрицание" && side && contextual.equivalent.has(m.index)) return null;
        const tail = m.index + m[0].length;
        const left = body.slice(Math.max(0, m.index - 38), m.index).split(/[.!?\n]/).pop().trimStart();
        const right = body.slice(tail, tail + 46).split(/[.!?\n]/)[0].trimEnd();
        const start = m.index - left.length, end = tail + right.length;
        return { start, end, snippet: body.slice(start, end) };
      }).filter(Boolean));
      if (groups[0].length === groups[1].length) continue;
      const side = Number(groups[1].length > groups[0].length);
      const other = new Set(groups[1 - side].map(x => x.snippet));
      const {start, end} = groups[side].find(x => !other.has(x.snippet)) || groups[side][0];
      changes.push({kind, side: side ? "after" : "before", start, end,
        text: texts[side].slice(start, end), before: groups[0].length, after: groups[1].length});
    }
    return changes.concat(contextual.changes);
  }
  function describeReview(item) {
    const message = context.messages[item.kind];
    if (message) return message.replace("{text}", () => item.text) +
      (item.original ? " В исходнике «" + item.original + "». В правке «" + item.text + "»." : "");
    const side = item.side === "before" ? "исходник" : "правка";
    return "Сверьте фрагмент (" + side + ") «" + item.text + "». Изменился маркер «" +
      item.kind + "» (" + item.before + " → " + item.after + ").";
  }
  function factsDiff(before, after) {
    const a = extractFacts(before), b = extractFacts(after);
    const qa = quotes(before), qb = quotes(after);
    const lost = [...a.hard].filter(([k]) => !b.hard.has(k) && !b.initials.has(k)).map(([, v]) => v)
      .concat([...qa].filter((q) => !qb.has(q)).map((q) => `цитата «${q}»`));
    const added = [...b.hard].filter(([k]) => !a.hard.has(k) && !a.initials.has(k)).map(([, v]) => v);
    const claimsAdded = [...b.claims].filter(([k]) => !a.claims.has(k)).map(([, v]) => v)
      .concat([...qb].filter((q) => !qa.has(q)).map((q) => `цитата «${q}»`));
    const kept = [...a.hard].filter(([k]) => b.hard.has(k) || b.initials.has(k)).length;
    const review_spans = reviewSpans(before, after);
    // Длительности уже показаны в lost/added. Сохраняем позиции без повторных предупреждений.
    const review = review_spans.map(describeReview);
    for (const [side, text, source, other] of [["before", before, a, b], ["after", after, b, a]]) {
      for (const [key, {start, end}] of source.durations) {
        if (!other.durations.has(key)) review_spans.push({kind: "длительность", side, start, end,
          text: text.slice(start, end), before: Number(side === "before"), after: Number(side === "after")});
      }
    }
    return { lost, added, claimsAdded, review_spans, review,
      swapped: numberSwaps(before, after), kept, total: a.hard.size };
  }

  globalThis.humanizerFacts = { extractFacts, factsDiff };
})();
