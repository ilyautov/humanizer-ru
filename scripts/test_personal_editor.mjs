import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import '../docs/scan-rules.js';
import '../docs/scan.js';
import '../docs/hints.js';
import '../docs/editor.js';
import '../docs/profile.js';

const {parse, markdown, readMarkdown} = humanizerProfile;
const profile = (dictionary = '', exceptions = '') => parse({dictionary, exceptions});
const create = (text, dictionary, exceptions, genre = '') =>
  humanizerEditor.create(text, genre, profile(dictionary, exceptions));
const personal = s => s.queue.filter(item => item.kind === 'personal');
const fragments = s => personal(s).map(({a, b}) => s.text.slice(a, b));

test('Пример из инструкции агента импортируется и экспортируется без потерь', () => {
  const path = new URL('../skills/humanizer-ru/references/profile.md', import.meta.url);
  const source = readFileSync(path, 'utf8').replace(/\r\n/g, '\n');
  const example = source.match(/^```markdown\n([\s\S]+?)^```/m)?.[1];
  assert.ok(example, 'В инструкции нужен переносимый пример профиля');
  const values = readMarkdown(example.replaceAll('\n', '\r\n'));
  assert.equal(markdown(values), example);
  for (const id of ['audience', 'voice', 'yes', 'no', 'dictionary', 'exceptions']) {
    assert.ok(values[id], id);
  }
  const s = humanizerEditor.create('Личный кабинет продавца и личный кабинет.', '', parse(values));
  assert.deepEqual(fragments(s), ['личный кабинет']);
  assert.equal(s.current.proposal.after, 'кабинет');
});

test('Частичный профиль хранит многострочный голос. Примеры сами по себе не задают замен', () => {
  const values = readMarkdown('# Профиль Humanizer RU\n\n## Голос\nПишу на вы.\nКоротко.\n\n## Так не пишу\nДобрый день.');
  assert.equal(values.voice, 'Пишу на вы.\nКоротко.');
  assert.equal(values.dictionary, '');
  assert.deepEqual(readMarkdown(markdown(values)), values);
  assert.deepEqual(fragments(humanizerEditor.create('Добрый день.', '', parse(values))), []);
});

test('Профиль не принимает неизвестные разделы, дубли заголовков или заголовки из значений', () => {
  for (const bad of [
    '# Другое название\n## Голос\nПишу коротко.',
    '# Профиль Humanizer RU\n## Чужой раздел\nБез примера.',
    '# Профиль Humanizer RU\n## Голос\nЯ\n## Голос\nМы',
  ]) assert.throws(() => readMarkdown(bad));
  for (const voice of [
    '# Мои заметки\nТекст', '  # Мои заметки\nТекст', '  ## Словарь\nТекст',
    'Образец\n## Исключения\nДополнение', 'а'.repeat(4001),
  ]) assert.throws(() => parse({voice}));
  assert.equal(parse({voice: 'а'.repeat(4000)}).values.voice.length, 4000);
});

test('Словарь отсекает пустые и неоднозначные пары, но пропускает пустые строки', () => {
  for (const bad of [
    'слово', 'слово → ', ' → слово', 'слово → слово', 'а → б → в', 'счёт → платёж\nСЧЁТ → квитанция',
  ]) assert.throws(() => profile(bad), bad);
  assert.deepEqual(profile('  Счёт → Счёт на оплату\n\n  чек → Квитанция ').dictionary,
    [['счёт', 'Счёт на оплату'], ['чек', 'Квитанция']]);
});

test('Спецсимволы в ключе, исключении и замене остаются буквальными', () => {
  const s = create('🚲 Счёт (v2)+, А.Б, А0Б, C++, C#.', 'Счёт (v2)+ → $1 и $&\nА.Б → АБ\nС++ → кириллица\nC++ → язык\nC# → платформа', 'А.Б');
  assert.deepEqual(fragments(s), ['Счёт (v2)+', 'C++', 'C#']);
  const change = s.accept(s.current);
  assert.equal(s.text.slice(change.a, change.b), '$1 и $&');
  assert.equal(s.text, '🚲 $1 и $&, А.Б, А0Б, C++, C#.');
  assert.deepEqual(fragments(s), ['C++', 'C#']);
  assert.deepEqual(fragments(create('А.Б и А0Б', 'А.Б → АБ')), ['А.Б']);
});

test('Поиск различает ё и е, учитывает буквы разных алфавитов, цифры и подчёркивание', () => {
  const s = create('СЧЁТ, Счёт, счётчик, счет, счёт5, 2счёт, _счёт, счёт_, xсчёт, 𐌀счёт.', 'Счёт → документ');
  assert.deepEqual(fragments(s), ['СЧЁТ', 'Счёт']);
  assert.equal(s.current.proposal.after, 'документ');
  s.accept(s.current);
  assert.ok(s.text.startsWith('документ, Счёт,'));
  assert.deepEqual(fragments(create('СЧЁТ и счет.', 'счёт → заказ\nсчет → платёж', 'сЧёТ')), ['счет']);
});

test('Первое совпадение побеждает более позднее, при одинаковом начале побеждает длинное', () => {
  const s = create('Личный кабинет продавца доступен. Кабинет открыт.',
    'кабинет продавца доступен → профиль открыт\nличный → свой\nличный кабинет → профиль\nкабинет → раздел');
  assert.deepEqual(fragments(s), ['Личный кабинет', 'Кабинет']);
  assert.deepEqual(personal(s).map(x => x.proposal.after), ['профиль', 'раздел']);
  assert.equal(s.accepted, 0);
  assert.equal(s.text, s.original);
});

test('Исключение запрещает даже частичное пересечение с заменой, в том числе на повторах', () => {
  assert.deepEqual(fragments(create('Личный кабинет продавца.', 'личный кабинет → профиль', 'кабинет продавца')), []);
  assert.deepEqual(fragments(create('бум бум бум', 'бум → стук', 'бум бум')), []);
});

test('Словарь не предлагает замену в коде, цитатах и репликах, сохраняет смещение открытого текста', () => {
  for (const protectedText of [
    '«кабинет»', '“кабинет”', '"кабинет"', '„кабинет“', '«Пишу „кабинет“ и ещё раз кабинет»',
    '> кабинет', '— кабинет', '<blockquote>кабинет</blockquote>', '<code>кабинет</code>',
    '`кабинет`', '```txt\nкабинет\n```',
  ]) {
    const s = create(protectedText + '\n\nОткройте кабинет.', 'кабинет → профиль');
    assert.deepEqual(fragments(s), ['кабинет'], protectedText);
    assert.equal(personal(s)[0].a, s.text.lastIndexOf('кабинет'), protectedText);
  }
});

test('Словарь не трогает адрес ссылки, URL и значения в таблице Markdown', () => {
  const s = create('https://example.ru/кабинет\n\n[Ссылка](https://example.ru/кабинет)\n\n' +
    '| Раздел | Статус |\n|---|---|\n| кабинет | открыт |\n\nОткройте кабинет.', 'кабинет → профиль');
  assert.deepEqual(fragments(s), ['кабинет']);
  assert.equal(personal(s)[0].a, s.text.lastIndexOf('кабинет'));
});

test('В юридическом жанре словарь не предлагает замен. Пустое поле по-прежнему видно', () => {
  const s = create('Данный тариф действует до [Дата].', 'данный тариф → Тариф', '[Дата]', 'legal');
  assert.deepEqual(fragments(s), []);
  assert.equal(s.current.kind, 'placeholder');
  assert.ok(s.queue.every(item => !item.proposal));
});

test('Лексические исключения не скрывают поля, приписки и заметки из проверки перед отправкой', () => {
  const text = 'Примечание для редактора:\nВот вариант текста:\nВ рамках акции [Имя] получит скидку. Стоит отметить, что [Дата] уже прошла.';
  const exceptions = '[Имя]\n[Дата]\nПримечание для редактора:\nВот вариант текста:\nВ рамках\nСтоит отметить';
  const s = create(text, 'Имя → гость\nВот вариант текста → Письмо', exceptions);
  assert.deepEqual(s.report.readiness, humanizerScan(text).readiness);
  assert.deepEqual(s.queue.map(item => item.kind), ['placeholder', 'placeholder', 'wrapper', 'note']);
  assert.equal(s.report.effective_bans.length, 0);
  assert.ok(s.accept(s.current, 'Ольга'));
  assert.equal(s.report.readiness.length, 3);
  assert.equal(s.current.name, '[Дата]');
});

test('Поля и приписки важнее словаря даже без исключений', () => {
  const s = create('Вот вариант текста:\n\nКабинет [Имя].', 'Вот вариант текста → Текст\nИмя → гость\nКабинет → Профиль');
  assert.deepEqual(s.queue.map(item => item.kind), ['placeholder', 'wrapper', 'personal']);
  assert.deepEqual(fragments(s), ['Кабинет']);
});

test('Защищённое слово не меняет регистр при удалении соседней вводной', () => {
  const s = create('Стоит отметить, что заказ готов.', '', 'заказ');
  assert.ok(!s.queue.some(f => f.proposal?.type === 'intro'));
});

test('Словарь опережает штатную подсказку, а исключение убирает одно вхождение из отчёта', () => {
  const text = 'В рамках акции привезём заказ. В рамках договора всё согласовано.';
  const s = create(text, 'в рамках → по', 'в рамках договора');
  assert.deepEqual(s.queue.map(f => f.kind), ['personal']);
  assert.deepEqual(s.report.markers.find(h => h.name === 'в рамках')?.positions, [[0, 8]]);
  s.setProfile(null);
  assert.deepEqual(s.report, humanizerScan(text));
  assert.deepEqual(s.queue.map(f => f.kind), ['mk', 'mk']);
  assert.equal(s.current.proposal.type, 'promo');
  assert.equal(s.canUndo, false);
});

test('Ручная правка работает по показанному фрагменту и отменяется для всех трёх типов подсказок', () => {
  for (const [text, kind, value, expected] of [
    ['Стоит отметить, что заказ готов.', 'ban', 'Кажется,', 'Кажется, заказ готов.'],
    ['В рамках акции доставка бесплатная.', 'mk', 'По условиям', 'По условиям акции доставка бесплатная.'],
    ['Откройте кабинет.', 'personal', 'свой раздел', 'Откройте свой раздел.'],
  ]) {
    const s = create(text, 'кабинет → профиль');
    const stale = s.current;
    assert.equal(stale.kind, kind);
    assert.equal(s.accept(stale, text.slice(stale.a, stale.b)), false);
    assert.equal(s.canUndo, false);
    const change = s.accept(stale, value);
    assert.equal(s.text, expected);
    assert.equal(s.text.slice(change.a, change.b), value);
    assert.equal(s.original, text);
    assert.equal(s.accepted, 1);
    assert.ok(s.undo());
    assert.equal(s.text, text);
    assert.equal(s.accept(stale, value), false);
    assert.ok(s.redo());
    assert.equal(s.text, expected);
    assert.equal(s.accepted, 1);
  }
});

test('После замены сдвигается только оставленная подсказка, не соседнее совпадение', () => {
  const s = create('Первый заказ. Второй заказ. Третий заказ.', 'заказ → чек');
  s.select(1);
  s.keep(s.current);
  s.select(0);
  s.accept(s.current, 'заказ клиента');
  assert.equal(s.kept.length, 1);
  assert.equal(s.kept[0].a, s.text.indexOf('Второй заказ') + 'Второй '.length);
  assert.ok(s.revisit(s.kept[0]));
  assert.equal(s.current.a, s.text.indexOf('Второй заказ') + 'Второй '.length);
  assert.ok(s.undo());
  assert.equal(s.kept.length, 1);
  assert.ok(s.undo());
  assert.equal(s.text, s.original);
  assert.equal(s.kept.length, 1);
});

test('Отмена и повтор используют текущий профиль, включая историю с изначально пустой очередью', () => {
  const s = create('Заявка получена.');
  s.edit('Заявка закрыта.');
  assert.equal(s.index, -1);
  s.setProfile(profile('заявка → Просьба'));
  assert.equal(s.current.proposal.after, 'Просьба');
  assert.ok(s.undo());
  assert.equal(s.text, s.original);
  assert.equal(s.index, 0);
  assert.equal(s.current.proposal.after, 'Просьба');
  s.setProfile(profile('заявка → Запись'));
  assert.ok(s.redo());
  assert.equal(s.text, 'Заявка закрыта.');
  assert.equal(s.current.proposal.after, 'Запись');
  s.undo();
  s.accept(s.current);
  assert.equal(s.canRedo, false);
});

test('Профиль меняет подсказки без скрытых правок, старые кнопки недействительны', () => {
  const s = create('Заявка принята.', 'заявка → Просьба');
  const first = s.current;
  s.setProfile(profile('заявка → Запись'));
  assert.equal(s.text, s.original);
  assert.equal(s.accept(first), false);
  s.accept(s.current);
  assert.equal(s.text, 'Запись принята.');
  s.undo();
  s.setProfile(profile('запись → Карточка'));
  assert.ok(s.redo());
  assert.equal(s.text, 'Запись принята.');
  assert.equal(s.current.proposal.after, 'Карточка');
});
