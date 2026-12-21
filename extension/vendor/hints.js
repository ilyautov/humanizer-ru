// humanizer-ru: подсказки к находкам сканера. Один источник для трёх
// интерфейсов: главная (workshop.js), страница-инструмент (audit.js) и
// Chrome-расширение (extension/vendor/hints.js, копию кладёт
// scripts/build_extension.py, паритет держит его --check).
// Здесь только слова для читателя: что значит находка и что с ней сделать.
// Движок и правила живут в scan.js и scan-rules.js.
//
// API: globalThis.humanizerHints = { HINTS, BAN_HINTS, HUMAN_REASONS,
//   STRUCT_HINTS, NOT_RUSSIAN, num, plural, ruleName, humanReason,
//   structHint, penaltyCategory, hintFor, kindLabel, bandOf, genreNote, unmeasuredLine,
//   nextLine, compareFacts, renderComparison, renderReadiness }.
(function () {
  "use strict";

  const plural = (n, one, few, many) => {
    const m10 = n % 10, m100 = n % 100;
    if (m10 === 1 && m100 !== 11) return one;
    if (m10 >= 2 && m10 <= 4 && (m100 < 10 || m100 >= 20)) return few;
    return many;
  };
  const num = (n, one, few, many) => `${n} ${plural(n, one, few, many)}`;

  // Имена правил иногда содержат длинное тире («X [тире] это Y»). В интерфейсе
  // его нет: показываем словом, как в SKILL.md.
  const ruleName = (s) => String(s).replace(/\s*\u2014\s*/g, " [тире] ");

  // Что показать вместо балла, если текст не русский: правила под русский,
  // английский абзац иначе получил бы 100 и вердикт «чисто».
  const NOT_RUSSIAN = "Сканер рассчитан на русский текст. В этом тексте почти нет кириллицы, поэтому балл не считается: он вышел бы высоким и ничего бы не значил.";

  // Строки сканера в слова читателя; сырая строка остаётся в title.
  const HUMAN_REASONS = [
    [/^хард-баны \(фразы\): (\d+)/, (m) => num(+m[1], "запрещённый оборот", "запрещённых оборота", "запрещённых оборотов")],
    [/^артефакты копипасты: (\d+)/, (m) => `${num(+m[1], "след", "следа", "следов")} копирования из чата`],
    [/^почерк модели: (\d+)/, (m) => `${num(+m[1], "оборот", "оборота", "оборотов")} из почерка свежих моделей`],
    [/^обвязка чата: (\d+)/, (m) => `${num(+m[1], "след", "следа", "следов")} ответа чат-бота: разметка, «Вариант 1», оферта доработать`],
    [/^маркеры: (\d+) \(([\d.]+)\/100 слов\)/, (m) => `${num(+m[1], "маркер", "маркера", "маркеров")}, ${m[2].replace(".", ",")} на 100 слов`],
    [/^тире: (\d+) \(([\d.]+)\/100 слов\)/, (m) => `длинное тире ${num(+m[1], "раз", "раза", "раз")}, ${m[2].replace(".", ",")} на 100 слов`],
    [/^ровный ритм/, () => "предложения одной длины"],
    [/^ровные абзацы/, () => "абзацы одной длины"],
    [/^лексическое разнообразие/, () => "слова почти не повторяются: синоним там, где человек повторил бы слово"],
    [/^листикл \((\d+) пунктов, (\d+)% строк\)/, (m) => `список вместо текста: ${num(+m[1], "пункт", "пункта", "пунктов")}, ${m[2]}% строк`],
  ];
  const humanReason = (reason) => {
    for (const [re, fn] of HUMAN_REASONS) { const m = reason.match(re); if (m) return fn(m); }
    return reason;
  };

  // Что делать со штрафом за структуру: у него нет подсвеченного оборота.
  const PARAGRAPH_HINT = "Разделите абзац при смене мысли или объедините соседние, если они говорят об одном.";
  const STRUCT_HINTS = [
    [/^ровный ритм/, "Разбейте длинное предложение или склейте два коротких."],
    [/^ровные абзацы/, PARAGRAPH_HINT],
    [/^лексическое разнообразие/, "Где подобран синоним, верните то же слово или «он», «это»."],
    [/^листикл/, "Часть пунктов перескажите абзацем."],
  ];
  const structHint = (reason) => { const h = STRUCT_HINTS.find(([re]) => re.test(reason)); return h ? h[1] : ""; };

  // Название штрафа берём из данных сканера: начало reason до «:» или «(»
  // («обвязка чата», «тире», «ровный ритм»), а не одну подпись на всё.
  const penaltyCategory = (reason) => {
    const head = String(reason || "").split(/[:(]/)[0].trim();
    return head ? head[0].toUpperCase() + head.slice(1) : "Штраф";
  };

  // Что делать с находкой: одна фраза на категорию, по каталогу скилла.
  const HINTS = {
    "Канцелярит": "Отглагольное существительное. Верните глагол: не «осуществление проверки», а «проверить».",
    "Кальки": "Калька с английского. Уберите связку или замените глаголом по смыслу, двоеточием, точкой.",
    "Раздувание": "Слово-усилитель. Уберите его: если смысл не изменился, это была вода.",
    "Формула-выводы": "Вывод по формуле. Скажите сам вывод, без «таким образом» и «подводя итог».",
    "Чатбот": "Реплика ассистента, а не текст. Удалите целиком.",
    "Параллелизмы": "«Не просто X, а Y». Оставьте Y: про X читатель и так не думал.",
    "Вводные-открытия": "Пустое открытие. Начните с первого предложения по делу.",
    "Модальные хеджи": "Хедж. Решите, так это или нет, и напишите утверждение.",
    "Мотивационные клише": "Клише из мотивационных постов. Замените конкретным действием или результатом.",
    "Контекстуализаторы": "Обстоятельство ни о чём: «в условиях», «в рамках». Уберите или назовите условие точно.",
    "Маркетинговые штампы": "Штамп. Скажите, что именно получит читатель: числом, сроком, примером.",
    "Псевдо-сократические": "Вопрос самому себе и ответ. Оставьте ответ.",
    "Авторитетные трюизмы": "Анонс вывода вместо вывода. Уберите анонс, оставьте тезис.",
    "Псевдо-терапевтические": "Интонация психолога из чата. Уберите, если текст не о чувствах.",
    "Самомаркировка честности": "Честность не объявляют. Уберите «честно говоря» и «без прикрас».",
    "Эмодзи-декор": "Эмодзи как маркер списка или украшение. Уберите.",
    "Технические маркеры": "Артефакт генерации: латиница внутри русского слова или лишний символ. Исправьте.",
    "Неодушевлённый субъект": "Предмет не «подчёркивает» и не «демонстрирует». Кто это делает? Назовите человека.",
    "Триада-отрицание": "«Без X. Без Y. Только Z.» Скажите одним предложением, что есть.",
    "Финальная мораль": "Мораль в финале. Читатель решит сам: закончите фактом или действием.",
    "Почерк модели": "Оборот из почерка свежих моделей. Один бывает и у человека, два-три в тексте выдают генерацию. Скажите то же проще или конкретнее.",
    "Обвязка чата": "Кусок ответа чат-бота, а не текста: разметка, «Вариант 1», плейсхолдер, предложение доработать. Удалите или впишите свои данные.",
    "Артефакты копипасты": "След копирования из чата: служебная разметка или ссылка-цитата. Удалите.",
  };
  const BAN_HINTS = [
    [/тире/i, "Тире через предложение выдаёт генерацию. Замените точкой, запятой или двоеточием."],
    [/^данн/i, "«Данный» замените на «этот» или уберите совсем."],
    [/^явля/i, "«Является» уберите: «X это Y», «X стал Y» или глагол по смыслу."],
    [/не просто/i, "Оставьте вторую часть: про первую читатель и так не думал."],
    [/не только/i, "Сохраните оба действия или факта. Если важен акцент на второй части, оставьте оборот."],
    [/важно/i, "Если это важно, скажите само утверждение. Анонс важности уберите."],
    [/стоит отметить|следует отметить/i, "Уберите анонс и оставьте то, что хотели отметить."],
    [/современном мире/i, "Пустое открытие. Начните с первого предложения по делу."],
    [/горизонт/i, "Штамп. Скажите, что именно откроется: рынок, число, срок."],
    [/погруз|окунит/i, "Штамп приглашения. Скажите, что читатель увидит или сделает."],
    [/ключев|важную роль/i, "Раздувание значимости. Оставьте то, ПОЧЕМУ это важно, если оно есть в тексте."],
    [/комплексн/i, "Значит всё и ничего. Перечислите, что входит, или уберите."],
    [/потенциал|новый уровень/i, "Мотивационный штамп. Назовите конкретный результат или удалите."],
    [/в связи с этим/i, "Формульная связка. Уберите или покажите связь словами текста."],
    [/уверенностью/i, "Преамбула перед утверждением. Скажите само утверждение."],
    [/таким образом|подводя итог/i, "Вывод по формуле. Уберите вводное и начните вывод с действия."],
  ];
  const GENERIC_BAN = "Оборот, по которому нейросеть узнают с первого абзаца. Уберите или скажите то же конкретно.";
  const GENERIC_MK = "Маркер: по одному не приговор, но их плотность выдаёт генерацию. Замените менее ожидаемым словом.";
  // kind: "ban" для жёсткого запрета, иначе маркер категории cat.
  const hintFor = (kind, cat, name) => {
    if (kind === "ban") { const h = BAN_HINTS.find(([re]) => re.test(name)); return h ? h[1] : GENERIC_BAN; }
    return HINTS[cat] || GENERIC_MK;
  };
  const kindLabel = (kind) => (kind === "ban" ? "жёсткий запрет" : "маркер");
  const bandOf = (r) => (r.band === "чисто" ? "good" : r.band === "правка" ? "warn" : "bad");

  // Что именно выключает выбранный жанр: читатель видит, почему научный текст
  // не тонет в «является», а не гадает, куда делись маркеры.
  function genreNote(genre, label, rules) {
    const R = rules || globalThis.HUMANIZER_RULES || {};
    if (!genre || genre === "marketing") return "";
    const cats = ((R.genre_muted_categories || {})[genre] || []).map((c) => c.toLowerCase());
    if (((R.score || {}).lex_muted_genres || []).includes(genre)) cats.push("лексическое разнообразие");
    const bans = ((R.genre_muted_bans || {})[genre] || []).map((b) => (typeof b === "string" ? b : b.name)).filter(Boolean);
    const parts = [];
    if (cats.length) parts.push(cats.join(", "));
    if (bans.length) parts.push(`${num(bans.length, "запрет", "запрета", "запретов")} вроде ${bans.slice(0, 2).map((b) => `«${ruleName(b.split(" / ")[0])}»`).join(" и ")}`);
    return parts.length ? `Жанр «${label}»: не считаются ${parts.join(" и ")}.` : `Жанр «${label}»: часть маркеров не считается.`;
  }

  // Чего браузер посчитать не может: без морфологического разбора нет штрафа
  // за номинальность. Разница всегда в пользу текста, поэтому о ней говорим вслух.
  function unmeasuredLine(r) {
    const gaps = r.unmeasured || [];
    if (!gaps.length) return "";
    const names = gaps.map((g) => `${g.name}, до ${g.max_points} баллов`).join("; ");
    return `Не измерено в браузере: ${names}. Счёт в скилле для агентов может быть ниже на эту величину.`;
  }

  // Одна строка «что делать дальше» под баллом.
  function nextLine(band, hasSpans, r) {
    if (!hasSpans) {
      if (!r.penalties.length) return "Совпадений со стилевыми правилами нет. Прочитайте текст целиком.";
      const reasons = r.penalties.map((p) => p.reason).join(" ");
      if (/ровный ритм/.test(reasons)) return "Обороты не найдены. Предложения почти одной длины: разбейте длинное или склейте два коротких.";
      if (/лексическое разнообразие/.test(reasons)) return "Обороты не найдены. Слова почти не повторяются, так чаще пишут модели: где подобран синоним, верните то же слово или «он», «это».";
      if (/ровные абзацы/.test(reasons)) return `Абзацы одной длины. ${PARAGRAPH_HINT}`;
      if (/листикл/.test(reasons)) return "Обороты не найдены. Слишком много списка: часть пунктов перескажите абзацем.";
      return "Обороты не найдены, штраф только за структуру.";
    }
    if (band === "bad") return "Начните с красного: уберите оборот или скажите то же конкретно. Потом жёлтое.";
    if (band === "warn") return "Точечная правка: пройдитесь по подчёркнутому, структуру не трогайте.";
    return "Сверьте выделенные обороты по смыслу.";
  }

  // Одни и те же строки для экрана сравнения и буфера обмена.
  function compareFacts(before, after) {
    const title = "Проверка фактов";
    const warnings = [];
    let fd;
    try { fd = globalThis.humanizerFacts?.factsDiff(before, after); }
    catch { /* При сбое модуля доступно сравнение баллов. */ }
    const describe = (values) => [...new Set(values)].join(", ");
    if (!fd) {
      warnings.push("Проверка фактов недоступна.");
    } else {
      if (fd.swapped.length) warnings.push(`Могли поменяться местами: ${describe(fd.swapped)}. Сверьте суммы и получателей с исходником.`);
      if (fd.lost.length) warnings.push(`Пропало из исходника: ${describe(fd.lost)}.`);
      if (fd.added.length) warnings.push(`Появилось в правке: ${describe(fd.added)}.`);
      if (fd.claimsAdded.length) warnings.push(`Новые обобщения и цитаты: ${describe(fd.claimsAdded)}.`);
      warnings.push(...new Set(fd.review || []));
    }
    let summary = "";
    if (fd && !warnings.length) {
      summary = fd.total
        ? "Среди распознанных элементов различий не найдено."
        : "Сканер не нашёл элементов для автоматической сверки.";
    }
    const limit = fd
      ? (fd.swapped.length ? "Условия и сроки проверьте отдельно." : "Сверьте смысл, получателей, условия и сроки с исходником.")
      : "Доступно сравнение стиля. Числа, имена, даты, ссылки, цитаты и смысл нужно сверить вручную.";
    return { title, warnings, summary, limit, report: [title, ...warnings, summary, limit].filter(Boolean).join("\n") };
  }

  function renderComparison({ title, warnings, summary, limit }) {
    const section = document.createElement("section");
    section.className = warnings.length ? "comparison-facts warn" : "comparison-facts";
    const heading = document.createElement("h3");
    heading.textContent = title;
    section.append(heading);
    if (warnings.length) {
      const list = document.createElement("ul");
      for (const warning of warnings) {
        const li = document.createElement("li");
        li.textContent = warning;
        list.append(li);
      }
      section.append(list);
    }
    const p = document.createElement("p");
    p.textContent = [summary, limit].filter(Boolean).join(" ");
    section.append(p);
    return section;
  }

  const READINESS = {
    placeholder: ["Поле для заполнения", "Подставьте проверенные данные. В шаблоне поле можно оставить."],
    wrapper: ["Служебная реплика", "Уберите реплику, если она относится к работе с черновиком."],
    note: ["Редакторская пометка", "Выполните указание и уберите пометку из отправляемого текста."],
  };
  function renderReadiness(container, report, input, beforeJump) {
    const findings = report.readiness || [];
    container.replaceChildren();
    container.hidden = !findings.length;
    if (!findings.length) return "";

    const snapshot = input.value;
    const title = document.createElement("h3");
    title.textContent = "Перед отправкой";
    const count = document.createElement("p");
    count.textContent = num(findings.length, "место для проверки", "места для проверки", "мест для проверки");
    const list = document.createElement("ul");
    const lines = [];
    for (const { kind, start, end, text } of findings) {
      const [label, action] = READINESS[kind];
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = `${label} · «${text}»`;
      btn.title = "Перейти к этому месту в тексте";
      btn.addEventListener("click", () => {
        if (input.value !== snapshot) return;
        beforeJump?.();
        input.focus({ preventScroll: true });
        input.setSelectionRange(start, end);
        input.scrollIntoView({ block: "nearest" });
      });
      li.append(btn, document.createTextNode(action));
      list.append(li);
      lines.push(`${label} · «${text}». ${action}`);
    }
    container.append(title, count, list);
    return [title.textContent, count.textContent, ...lines].join("\n");
  }

  globalThis.humanizerHints = {
    HINTS, BAN_HINTS, HUMAN_REASONS, STRUCT_HINTS, NOT_RUSSIAN, GENERIC_BAN, GENERIC_MK,
    num, plural, ruleName, humanReason, structHint, penaltyCategory, hintFor, kindLabel, bandOf,
    genreNote, unmeasuredLine, nextLine, compareFacts, renderComparison, renderReadiness,
  };
})();
