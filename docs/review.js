// Одинаковый разбор на главной и в полном отчёте. Движок и история общие с Chrome.
(function () {
  "use strict";
  const H = globalThis.humanizerHints;
  const editor = globalThis.humanizerEditor;
  const lexical = item => ["mk", "ban", "personal"].includes(item.kind);
  function describe(item, genre) {
    if (item.kind === "personal") return ["Мой словарь", item.name, "Замена из вашего профиля. Проверьте падеж и регистр."];
    if (!lexical(item)) {
      const [label, hint] = H.readinessHint(item.kind, genre);
      return ["Перед отправкой", label, hint];
    }
    return [H.kindLabel(item.kind), H.ruleName(item.kind === "ban" ? item.name : item.cat + ": " + item.name),
      H.hintFor(item.kind, item.cat, item.name, genre)];
  }

  function mount(input, genre, marked, hint, refresh) {
    const $ = id => document.getElementById(id);
    const history = $("review-history");
    history.innerHTML = `
      <div class="hr-buttons">
        <button id="undo-edit">Отменить</button>
        <button id="redo-edit">Повторить</button>
        <button id="copy-edited">Скопировать текст</button>
      </div>
      <p id="edit-count" role="status"></p>
      <div id="edit-check"></div>`;
    const message = $("edit-count");
    let session, spans = [], editReport = "";
    const profile = humanizerProfile.mount(input, () => {
      if (session) session.setProfile(profile.current);
      if (input.value.trim()) refresh(false);
    });
    function reset() {
      session = null;
      editReport = "";
      spans = [];
      history.hidden = hint.hidden = true;
      hint.replaceChildren();
      marked.replaceChildren();
      $("edit-check").replaceChildren();
      profile.clearBrief();
    }
    input.addEventListener("input", reset);
    genre.addEventListener("change", reset);
    function current() {
      return session && session.text === input.value && session.genre === genre.value;
    }
    function summary() {
      $("undo-edit").disabled = !session.canUndo;
      $("redo-edit").disabled = !session.canRedo;
      history.hidden = false;
      message.textContent = session.canUndo || session.canRedo
        ? "Принято правок: " + session.accepted + ". Оставлено без изменений: " + session.kept.length +
          ". Ручной ввод начнёт новую историю." : "";
      const check = $("edit-check");
      check.replaceChildren();
      editReport = "";
      if (session.original !== session.text) {
        const cmp = H.compareFacts(session.original, session.text);
        if (cmp.warnings.length) {
          check.append(H.renderComparison(cmp));
          editReport = "После правок на сайте\n" + cmp.report;
        }
      }
    }
    function update() {
      const changed = session.text !== input.value;
      input.value = session.text;
      profile.clearBrief();
      refresh(changed);
      // Если последняя правка оставила одно число или пустую строку, отмена всё ещё доступна.
      if (!input.value.trim() || !humanizerIsRussian(input.value)) summary();
      const focus = hint.hidden ? $("undo-edit") : hint;
      focus.focus({preventScroll: true});
    }
    $("undo-edit").onclick = () => { if (current() && session.undo()) update(); };
    $("redo-edit").onclick = () => { if (current() && session.redo()) update(); };
    $("copy-edited").onclick = async () => {
      if (!current()) return;
      try { await navigator.clipboard.writeText(input.value); message.textContent = "Текст скопирован."; }
      catch { input.select(); message.textContent = "Скопируйте выделенный текст вручную."; }
    };

    function show(item) {
      if (!current() || !session.select(session.queue.indexOf(item))) return;
      const index = spans.indexOf(item);
      marked.querySelectorAll("mark").forEach((m, i) => m.setAttribute("aria-pressed", String(i === index)));
      const [label, title, advice] = describe(item, genre.value);
      const phrase = session.text.slice(item.a, item.b);
      hint.hidden = false;
      hint.innerHTML = `
        <div class="hr-step">
          <b></b>
          <div class="hr-buttons">
            <button aria-label="Предыдущая правка">←</button>
            <span></span>
            <button aria-label="Следующая правка">→</button>
          </div>
        </div>
        <p class="hr-advice"></p>
        <div class="hr-preview"></div>
        <div class="hr-buttons hr-decisions"></div>
        <div class="hr-manual" hidden>
          <label>Свой вариант<textarea rows="2" maxlength="30000"></textarea></label>
          <div class="hr-buttons"><button class="hr-primary">Применить</button></div>
        </div>
        <p role="status"></p>`;
      const step = hint.querySelector(".hr-step");
      const [prev, next] = step.querySelectorAll("button");
      step.querySelector("b").textContent = label + " · " + title;
      step.querySelector("span").textContent = (index + 1) + " / " + spans.length;
      const navigate = delta => {
        show(spans[(index + delta + spans.length) % spans.length]);
        hint.focus({preventScroll: true});
        const mark = marked.querySelector('[aria-pressed="true"]');
        if (mark && marked.scrollHeight > marked.clientHeight) marked.scrollTop += mark.getBoundingClientRect().top - marked.getBoundingClientRect().top - 25;
      };
      prev.onclick = () => navigate(-1);
      next.onclick = () => navigate(1);
      if (spans.length === 1) step.querySelector(".hr-buttons").hidden = true;
      hint.querySelector(".hr-advice").textContent = advice;
      const op = item.proposal;
      const preview = hint.querySelector(".hr-preview");
      const before = document.createElement(op ? "del" : "span");
      before.textContent = phrase;
      preview.append(before);
      if (op) {
        const after = document.createElement("ins");
        after.textContent = op.type === "intro" ? "Начать со следующего слова" : op.after || "Убрать";
        preview.append(" → ", after);
      }
      const notify = hint.querySelector('[role="status"]');
      function button(text, fn, main = false) {
        const b = document.createElement("button");
        b.type = "button";
        b.textContent = text;
        if (main) b.className = "hr-primary";
        b.onclick = () => { if (current() && item === session.current) fn(); };
        hint.querySelector(".hr-decisions").append(b);
        return b;
      }
      function accept(value) {
        if (!current() || item !== session.current) return;
        const change = value === undefined ? op : {a:item.a, b:item.b, after:value};
        if (input.maxLength > 0 && input.value.length + change.after.length - (change.b - change.a) > input.maxLength) {
          notify.textContent = "После замены текст превысит лимит поля.";
          return;
        }
        if (!session.accept(item, value)) { notify.textContent = "Укажите другой вариант."; return; }
        update();
      }
      if (op) button("Принять", () => accept(), true);
      button("Оставить", () => { if (session.keep(item)) update(); });
      if (lexical(item) || item.kind === "placeholder") {
        const manual = hint.querySelector(".hr-manual");
        const field = manual.querySelector("textarea");
        field.value = item.kind === "placeholder" ? "" : phrase;
        const own = button(item.kind === "placeholder" ? "Заполнить" : "Свой вариант", () => {
          manual.hidden = !manual.hidden;
          own.setAttribute("aria-expanded", String(!manual.hidden));
          if (!manual.hidden) { field.focus(); field.select(); }
        }, !op);
        own.setAttribute("aria-expanded", "false");
        manual.querySelector("button").onclick = () => accept(field.value);
      }
      if (lexical(item) && phrase.trim() && !phrase.trim().includes("\n")) {
        button("В исключения", () => profile.exclude(phrase));
      }
    }

    function render() {
      if (!current()) session = editor.create(input.value, genre.value, profile.current);
      const text = session.text;
      spans = session.queue.filter(item => lexical(item) || item.proposal || item.kind === "placeholder")
        .sort((a, b) => a.a - b.a);
      const fragment = document.createDocumentFragment();
      let cursor = 0;
      for (const item of spans) {
        fragment.append(text.slice(cursor, item.a));
        const mark = document.createElement("mark");
        mark.className = item.kind === "ban" ? "ban" : "mk";
        mark.tabIndex = 0;
        mark.setAttribute("role", "button");
        const [label, title] = describe(item, genre.value);
        mark.setAttribute("aria-label", label + ": " + title);
        mark.textContent = text.slice(item.a, item.b);
        mark.onclick = () => show(item);
        mark.onkeydown = e => {
          if (e.key === "Enter" || e.key === " ") { e.preventDefault(); show(item); }
          if (e.key === "Escape") { hint.hidden = true; mark.setAttribute("aria-pressed", "false"); }
        };
        fragment.append(mark);
        cursor = item.b;
      }
      fragment.append(text.slice(cursor));
      marked.replaceChildren(fragment);
      hint.hidden = true;
      hint.replaceChildren();
      if (spans.length) show(spans.includes(session.current) ? session.current : spans[0]);
      summary();
      return {report:session.report, spans:spans.map(item => {
        const [label, title, advice] = describe(item, genre.value);
        return {...item, label, title, advice};
      })};
    }
    const score = text => humanizerScan(text, genre.value, editor.exclusions(text, profile.current));
    return {render, reset, score, get editReport() { return editReport; }};
  }
  globalThis.humanizerReview = {mount};
})();
