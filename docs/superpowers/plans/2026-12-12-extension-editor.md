# Правка в строке для расширения Chrome Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Реализовать [вариант В](../specs/2026-12-12-extension-editor-design.md) в настоящем расширении с проверкой обоих режимов.

**Architecture:** Отделить модель сеанса и точные правки от DOM. Привязать окно и вкладку к одной модели. Сохранить существующие модули сканера и проверки фактов.

**Tech Stack:** Chrome MV3, локальные JS, HTML, CSS, node:test, Playwright Python.

## Global Constraints

- Работать от 3.33.0 без изменения версии, публикации, новых разрешений, доступа к сети и модификации vendor. Сохранить PNG в манифесте и работу без Chrome API.
- Вся [спецификация](../specs/2026-12-12-extension-editor-design.md) обязательна для результата. Прототип показывает презентацию. В расширении состояние и баллы выводит сканер.
- Интерфейс на русском без длинного тире. Текст автора выводить через текстовые узлы или экранировать. Только локальные шрифты. Приоритет существующей сборки из каталога extension.
- Покрыть проверки в `scripts/test_editor_browser.py`, не ослаблять смысл проверок сайта, старых форм, отчётов и фактологических предупреждений.

---

### Task 1: Модель сеанса, очередь и диапазоны

**Files:** Создать `extension/editor.js`, `scripts/test_extension_editor.mjs`. Включить тест Node в `.github/workflows/ci.yml` перед проверкой сборки расширения.

**Interfaces:** После `vendor/scan-rules.js`, `vendor/scan.js` и `vendor/hints.js` обычный скрипт предоставляет `globalThis.humanizerEditor.create(text, genre)`. Без DOM. Контракт чтения сеанса: `text`, `original`, `genre`, `report`, `queue`, `index`, `current`, `kept`, `accepted`, `canUndo`, `canRedo`. События: `select(index)`, `accept(item, fieldValue?)`, `keep(item)`, `revisit(item)`, `undo()`, `redo()`, `edit(text, genre)`. Выбранный объект привязан к текущей ревизии. У каждой находки `kind`, `a`, `b` (UTF-16, конец исключён), `name`, `cat`, для структурных замечаний `reason` и `hint` без диапазона. Типы `placeholder`, `wrapper`, `note`, `ban`, `mk`, `struct`. Необязательное `proposal` задаёт точную замену и отображение. Подробный контракт задокументировать в файле модели.

- [ ] **1. Сначала тест.** Подключить настоящие vendor через import в mjs и проверить, что одинаковые фразы различаются по позиции.

```js
import assert from 'node:assert/strict';
import test from 'node:test';
import '../extension/vendor/scan-rules.js';
import '../extension/vendor/scan.js';
import '../extension/vendor/hints.js';
import '../extension/editor.js';
test('Сдвиг после имени и отказ от одной из двух фраз', () => {
  const s = humanizerEditor.create('Привет, [Имя]! В рамках акции доставка бесплатная. В рамках акции привезём заказ.', '');
  const field = s.current;
  assert.equal(field.kind, 'placeholder');
  s.select(s.queue.findIndex(f => f.kind === 'mk' && f.proposal));
  s.keep(s.current);
  s.select(s.queue.findIndex(f => f.kind === 'placeholder'));
  s.accept(s.current, 'Анна');
  assert.equal(s.queue.filter(f => f.kind === 'mk' && f.proposal).length, 1);
  assert.equal(s.report.score, humanizerScan(s.text).score);
  s.undo();
  assert.match(s.text, /\[Имя\]/);
  s.redo();
  assert.match(s.text, /Привет, Анна!/);
});
```

- [ ] **2. Красный тест.** `node --test scripts/test_extension_editor.mjs` завершается ошибкой импорта нового модуля.
- [ ] **3. Реализация и регрессии.** Объединить readiness, effective_bans, muted_markers и структурные штрафы. Один приоритетный элемент на пересечение. Использовать позиции сканера, различать границы отображения и операции. Проверять целую конструкцию и исключать цитаты, код, сомнительные регистр, контекст и пунктуацию. Учитывать обе очерёдности правок из макета, эмодзи, повторяющиеся совпадения, сдвиг и инвалидацию, отказ от последнего элемента, повтор после отмены, повторное открытие поля и устаревший объект. Хранить в истории состояние текста и решений, не копировать полные отчёты сканера на каждом шаге.

```js
const replace = (text, a, b, value) => text.slice(0, a) + value + text.slice(b);
const shift = (item, a, b, delta) => {
  if (item.kind === "struct") return null;
  if (item.b <= a) return item;
  if (item.a >= b) return {...item, a: item.a + delta, b: item.b + delta};
  return null;
};
```

- [ ] **4. Зелёный тест.** `node --test scripts/test_extension_editor.mjs` проходит, включая примеры «в рамках договора», вводную в цитате и устаревшее предложение.
- [ ] **5. Коммит.** `git add extension/editor.js scripts/test_extension_editor.mjs .github/workflows/ci.yml && git commit -m "feat: управлять очередью правок и историей текста"`.

### Task 2: Интерфейс В, проверка, сохранение и перенос во вкладку

**Files:** Изменить `extension/popup.html`, `extension/popup.css`, `extension/popup.js`, `scripts/test_editor_browser.py`, `extension/README.md`, `docs/privacy.html`, `PRIVACY_POLICY.md`. Допустимы тематические модули в `extension/`, проверка их упаковки в `scripts/build_extension.py`. Эталон в `docs/superpowers/specs/extension-editor/{dark,light}.png`.

**Interfaces:** Подключить `editor.js` перед popup.js и использовать документированный сеанс задачи 1. Сохранить работу глобальных humanizerHints и humanizerFacts, сравнение из renderCompare, отчёты и задание, а также контекстное меню и тему до первой отрисовки. Окно и вкладка используют одну страницу с `?tab=1`.

- [ ] **1. Сначала тест.** Добавить сценарии для реального письма в обоих цветах, адаптировать пути к существующим действиям через меню. Различать кнопку копирования письма и отчёта. Пример сценария для файла с тестовым буфером из load, идентификаторы привязать к новой разметке.

```python
letter = "Здравствуйте, [Имя]!\n\nМы собрали ваш заказ. Курьер привезёт его в пятницу с 14 до 18 часов.\n\nСтоит отметить, что в рамках акции доставка бесплатная.\n\nАнна, служба поддержки"
scan(page, view, letter)
expect(page.get_by_role("button", name="Вписать имя")).to_be_visible()
page.get_by_role("button", name="Оставить", exact=True).click()
page.get_by_role("button", name="Убрать вводную").click()
expect(page.locator("#marked ins")).to_have_text("По")
assert copy(page, "#copy-text") == letter.replace("Стоит отметить, что в", "В")
page.get_by_role("button", name="Принять", exact=True).click()
assert "По акции" in copy(page, "#copy-text")
```

- [ ] **2. Красный тест.** Запустить выбранный сценарий через Playwright. До реализации кнопка «Вписать имя» отсутствует.
- [ ] **3. Разметка и привязка.** Использовать две темы из спецификации и шрифты PT Serif с системным запасным, Onest, JetBrains Mono. В заголовке история, копирование и «Ещё». В центре прокручиваемый текст с доступными отметками. Внизу закреплённое пояснение, активные действия, навигация и оригинал. Реальный жанр, счётчик, выбор темы, пример, очистка, «Во вкладке», причины балла, внешнее сравнение с отдельным полем, проверка перед отправкой и предупреждения доступны с клавиатуры. Сохранять выделение в ручном редактировании, показывать ошибки буфера, отключать анимацию при reduced motion. Источником копирования является строка модели.

```js
const visibleText = (session, original) => original ? session.original : session.text;
const row = document.createElement('mark');
row.setAttribute('role', 'button');
row.tabIndex = 0;
```

- [ ] **4. Сохранение.** Писать в last только рабочий текст и after, хранить историю в памяти. Для ручной передачи из окна во вкладку отдельный одноразовый ключ. Загружать только соответствующей вкладкой, удалить после чтения, обработать неуспешное открытие и очистку. Не записывать текст в URL. Не потерять after при переходе. Синхронизировать документацию.

```js
const token = crypto.randomUUID();
const key = 'editor-transfer:' + token;
const url = chrome.runtime.getURL('popup.html?tab=1&transfer=' + token);
```

- [ ] **5. Зелёные тесты.** Запустить `python scripts/test_editor_browser.py --unpacked`, `node --test scripts/test_extension_editor.mjs`, `python scripts/self_scan.py` и `python scripts/build_extension.py --check`. Ожидаем нулевые коды и сохранение прежних проверок. Покрыть фактический перенос в MV3, восстановление и очистку. Снять 440 × 600 в двух темах, 390 и широкую вкладку, проверить длинный текст, клавиатуру, отсутствие переполнения, сравнение, пропущенное поле, отмену и оригинал. Собрать локальный ZIP и проверить, что новые модули попали внутрь.
- [ ] **6. Коммит.** `git add extension scripts/test_editor_browser.py scripts/build_extension.py docs/privacy.html PRIVACY_POLICY.md && git commit -m "feat: редактировать текст в строке в окне и вкладке Chrome"`.
