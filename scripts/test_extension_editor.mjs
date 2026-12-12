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

const letter = 'Здравствуйте, [Имя]!\n\nМы собрали ваш заказ. Курьер привезёт его в пятницу с 14 до 18 часов.\n\nСтоит отметить, что в рамках акции доставка бесплатная.\n\nАнна, служба поддержки';
const create = (text = letter, genre = '') => humanizerEditor.create(text, genre);
const fragment = (s, f) => s.text.slice(f.a, f.b);
const kinds = s => s.queue.map(f => f.kind);
function choose(s, kind) {
  assert.ok(s.select(s.queue.findIndex(f => f.kind === kind)));
  return s.current;
}

test('Поля, служебные реплики, заметки, запреты и маркеры идут в порядке приоритета', () => {
  const s = create('Примечание для редактора:\nВот вариант текста:\nВ рамках акции [Имя] получит скидку. Стоит отметить, что [Дата] уже прошла.');
  assert.deepEqual(kinds(s), ['placeholder', 'placeholder', 'wrapper', 'note', 'ban', 'mk']);
  assert.deepEqual(s.queue.map(f => fragment(s, f)), ['[Имя]', '[Дата]', 'Вот вариант текста:', 'Примечание для редактора:', 'Стоит отметить', 'В рамках']);
  assert.equal(s.queue.at(-1).cat, 'Канцелярит');
  assert.equal(s.queue.at(-2).name, 'Стоит отметить, что');
  const nested = create('Вот вариант текста для [Имя]:');
  assert.deepEqual(kinds(nested), ['placeholder']);
  nested.keep(nested.current);
  assert.equal(nested.current, null);
  nested.revisit(nested.kept[0]);
  nested.accept(nested.current, 'Анны');
  assert.deepEqual(kinds(nested), ['wrapper']);
});

test('Штрафы со структурными советами идут в конце, без вымышленной позиции', () => {
  const s = create('Звоните. Скажите. Закажите. Примите. Выдохните.');
  assert.deepEqual(kinds(s), ['struct', 'struct']);
  for (const f of s.queue) {
    assert.ok(s.report.penalties.some(p => p.reason === f.reason));
    assert.ok(f.hint);
    assert.ok(!('a' in f) && !('b' in f));
  }
  assert.equal(s.accept(s.current), false);
  s.keep(s.current);
  assert.equal(s.queue.length, 1);
});

test('В письме три правки. Вводная первой, затем «По»', () => {
  const s = create();
  assert.deepEqual(kinds(s), ['placeholder', 'ban', 'mk']);
  assert.equal(s.index, 0);
  assert.equal(s.original, letter);
  assert.equal(s.accepted, 0);
  assert.ok(!s.canUndo && !s.canRedo);
  assert.equal(s.report.effective_bans[0].positions[0][1], letter.indexOf(', что'));
  const score = s.report.score;
  s.keep(s.current);
  assert.equal(s.report.score, score);
  const intro = s.current;
  assert.equal(fragment(s, intro), 'Стоит отметить, что');
  assert.equal(intro.proposal.type, 'intro');
  assert.equal(fragment(s, intro.proposal), 'Стоит отметить, что в');
  assert.equal(intro.proposal.before, fragment(s, intro.proposal));
  assert.equal(intro.proposal.after, 'В');
  assert.equal(s.text, letter);
  assert.equal(fragment(s, s.accept(intro)), 'В');
  assert.equal(s.current.proposal.type, 'promo');
  assert.equal(s.current.proposal.after, 'По');
  assert.equal(s.text, letter.replace('Стоит отметить, что в', 'В'));
  const changed = s.accept(s.current);
  assert.equal(fragment(s, changed), 'По');
  assert.equal(s.text, letter.replace('Стоит отметить, что в рамках', 'По'));
  assert.equal(s.original, letter);
  assert.equal(s.kept.length, 1);
  assert.equal(s.accepted, 2);
  assert.equal(s.index, -1);
  assert.equal(s.current, null);
});

test('В письме сначала «по», затем убираем вводную. Старое предложение недействительно', () => {
  const s = create();
  const stale = s.queue[1];
  const promo = choose(s, 'mk');
  assert.equal(fragment(s, promo), 'в рамках');
  assert.equal(promo.proposal.before, 'в рамках');
  assert.equal(promo.proposal.after, 'по');
  s.accept(promo);
  assert.equal(s.text, letter.replace('в рамках', 'по'));
  assert.equal(s.current.kind, 'ban');
  assert.equal(s.current.proposal.after, 'П');
  assert.equal(s.accept(stale), false);
  s.accept(s.current);
  assert.equal(s.text, letter.replace('Стоит отметить, что в рамках', 'По'));
  assert.deepEqual(kinds(s), ['placeholder']);
  s.accept(s.current, 'Ольга');
  assert.equal(s.accepted, 3);
  assert.equal(s.queue.length, 0);
  assert.deepEqual(s.report, humanizerScan(s.text));
});

test('Смена регистра соседнего оставленного оборота сохраняет решение для этого места', () => {
  const s = create('Стоит отметить, что в рамках акции доставка бесплатная. В рамках акции вернём деньги.');
  s.keep(choose(s, 'mk'));
  s.accept(choose(s, 'ban'));
  assert.equal(s.kept.length, 1);
  assert.equal(s.kept[0].a, 0);
  assert.equal(s.kept[0].proposal.after, 'По');
  assert.equal(s.queue.length, 1);
  assert.equal(s.current.a, s.text.lastIndexOf('В рамках'));
  s.revisit(s.kept[0]);
  assert.equal(s.current.a, 0);
  assert.equal(s.current.proposal.after, 'По');
});

test('Возврат к оставленной вводной использует актуальный следующий символ', () => {
  const s = create('Стоит отметить, что в рамках акции доставка бесплатная.');
  s.keep(s.current);
  s.accept(s.current);
  assert.equal(s.queue.length, 0);
  assert.equal(s.kept.length, 1);
  s.revisit(s.kept[0]);
  assert.equal(s.current.proposal.after, 'П');
  s.accept(s.current);
  assert.equal(s.text, 'По акции доставка бесплатная.');
});

test('Последнее поле можно оставить, вернуть и заполнить. Отмена и повтор восстанавливают выбор', () => {
  const s = create('📮 Для [Имя] и [Имя].');
  const original = s.text;
  s.select(1);
  const second = s.current;
  assert.equal(second.a, original.lastIndexOf('[Имя]'));
  assert.equal(s.accept(second, '   '), false);
  assert.equal(s.accept(second), false);
  assert.equal(s.accept(second, '[Имя]'), false);
  assert.equal(s.canUndo, false);
  s.keep(second);
  assert.equal(s.current.a, original.indexOf('[Имя]'));
  s.keep(s.current);
  assert.equal(s.queue.length, 0);
  assert.equal(s.kept.length, 2);
  assert.equal(s.text, original);
  s.undo();
  assert.equal(s.current.a, original.indexOf('[Имя]'));
  s.undo();
  assert.equal(s.index, 1);
  assert.equal(s.kept.length, 0);
  assert.equal(s.keep(second), false);
  s.redo();
  s.redo();
  assert.equal(s.current, null);
  const kept = s.kept.find(f => f.a === second.a);
  assert.ok(s.revisit(kept));
  assert.equal(s.revisit(kept), false);
  const range = s.accept(s.current, 'Алёна 📨');
  assert.equal(s.text, '📮 Для [Имя] и Алёна 📨.');
  assert.equal(fragment(s, range), 'Алёна 📨');
  assert.equal(s.accepted, 1);
  s.undo();
  assert.equal(s.current.a, second.a);
  assert.equal(s.accepted, 0);
  assert.ok(s.canRedo);
  s.accept(s.current, 'Маша');
  assert.equal(s.redo(), false);
  assert.equal(s.text, '📮 Для [Имя] и Маша.');
});

test('При изменении контекста оставленного оборота заново проверяем предложение', () => {
  const s = create('Для [Имя] в рамках акции скидка.');
  s.keep(choose(s, 'mk'));
  s.accept(s.current, '«Тани');
  assert.equal(s.kept.length, 1);
  assert.equal(s.kept[0].proposal, undefined);
  s.undo();
  assert.equal(s.kept[0].proposal.after, 'по');
});

test('Свободная правка и жанр сбрасывают решения, устаревшие объекты неприменимы', () => {
  const s = create('В рамках акции действует данное правило.');
  assert.deepEqual(kinds(s), ['ban', 'mk']);
  const ban = s.current;
  s.keep(ban);
  const promo = s.current;
  assert.equal(s.accept({ ...promo }), false);
  assert.equal(s.accept(create(s.text).queue[1]), false);
  assert.equal(s.keep(ban), false);
  assert.ok(s.edit(s.text, 'legal'));
  assert.deepEqual(kinds(s), []);
  assert.deepEqual(s.report, humanizerScan(s.text, 'legal'));
  assert.equal(s.kept.length, 0);
  assert.equal(s.accept(promo), false);
  s.undo();
  assert.equal(s.genre, '');
  assert.equal(s.kept.length, 1);
  assert.equal(s.accept(promo), false);
  s.accept(s.current);
  assert.equal(s.accepted, 1);
  s.edit('В рамках договора действует данное правило.', '');
  assert.equal(s.accepted, 0);
  assert.equal(s.kept.length, 0);
  assert.equal(s.canRedo, false);
  assert.deepEqual(kinds(s), ['ban', 'mk']);
  assert.equal(s.accept(choose(s, 'mk')), false);
  assert.equal(s.text, 'В рамках договора действует данное правило.');
  s.undo();
  assert.equal(s.text, 'По акции действует данное правило.');
});

test('Без находок и при неверной навигации состояние не меняется', () => {
  for (const text of ['', 'Спокойный текст без повторяющихся слов.']) {
    const s = create(text);
    assert.equal(s.select(0), false);
    assert.equal(s.index, -1);
    assert.equal(s.current, null);
    assert.equal(s.accept(null), false);
    assert.equal(s.keep(null), false);
    assert.equal(s.revisit(null), false);
    assert.equal(s.edit(s.text, s.genre), false);
    assert.equal(s.undo(), false);
    assert.equal(s.redo(), false);
  }
});

test('Проверяем полное слово, пунктуацию и контекст, даже когда сканер нашёл маркер', () => {
  for (const text of [
    'Платёж в рамках договора.', 'В рамках акции-то мы ответили.', 'В рамках акции2.',
    'В рамках акции_лето.', 'В рамках акций скидка.', 'В рамках акции/договора.',
    'Сегодня В рамках акции будет скидка.', 'В РАМКАХ АКЦИИ.', 'в рамках акции скидка.',
    'Очень много слов рамках акции получили покупатели.',
    'Выражение “в рамках акции” здесь подходит.', 'Автор пишет: “Для вас в рамках акции будет скидка.”',
    'Он сказал: «Получу ответ. Стоит отметить, что в рамках акции доставка бесплатная. Для всех без исключения покупателей текст фразы нужно оставить абсолютно неизменным в том виде, какой поставщик услуг счёл подходящим для распространения в магазине».',
    'Он сказал: "Решено. Стоит отметить, что мы едем с вами."',
    'Она пишет: „Если хотите, в рамках акции дадим скидку.“',
    'Может, стоит отметить, что всё готово.', 'Сегодня Стоит отметить, что заказ прибыл.',
    'Стоит отметить что заказ прибыл.', 'Стоит отметить, что: заказ прибыл.',
    'Стоит отметить, что\nзаказ прибыл.', 'Стоит отметить, что 12 коробок хватит.',
    'Стоит отметить, что ООО ответит.', 'Стоит отметить, что оОО ответит.',
    'Стоит отметить, что iPhone работает.', 'Стоит отметить, что «новость» важна.',
    'Стоит отметить, что...'
  ]) {
    const s = create(text);
    assert.ok(s.queue.some(f => /стоит отметить|в рамках/i.test(f.name)), text);
    for (const f of s.queue) assert.equal(f.proposal, undefined, text);
    assert.equal(s.accept(s.current), false, text);
    assert.equal(s.text, text);
  }
});

test('Код и цитата не становятся предложениями даже рядом с обычным текстом', () => {
  const s = create('> Стоит отметить, что в рамках акции доставка бесплатная.\n\n`В рамках акции.`\n\n~~~\nСтоит отметить, что пора.\n~~~\n\n«Стоит отметить, что пора».\n\nСтоит отметить, что ёлка выросла.');
  assert.deepEqual(kinds(s), ['ban']);
  s.accept(s.current);
  assert.ok(s.text.endsWith('\n\nЁлка выросла.'));
});

test('Если исправленное поле закрыло цитату, скрытый сканером маркер исчезает из решений', () => {
  const s = create('Для [Имя] в рамках акции скидка».');
  s.keep(choose(s, 'mk'));
  s.accept(s.current, '«Тани');
  assert.equal(s.kept.length, 0);
  assert.equal(s.queue.length, 0);
  s.undo();
  assert.equal(s.kept.length, 1);
});

test('Оборванный маркер расширяется до границ слова только для подсветки', () => {
  const s = create('Он стал ключевым.');
  assert.equal(s.current.name, 'ключев');
  assert.equal(fragment(s, s.current), 'ключевым');
  assert.equal(s.accept(s.current), false);
  assert.equal(s.text, s.original);
});

test('Прямая речь, код и неоднозначная пунктуация требуют ручной правки', () => {
  const unsafe = [
    '    Стоит отметить, что пора.',
    '~~~\nЭтот код. Стоит отметить, что в рамках акции скидка.',
    'Фраза <code>Тест. Стоит отметить, что в рамках акции скидка.</code>',
    'Он сказал:\n\u2014 Для вас в рамках акции будет скидка.',
    'Читатель: в рамках акции кому положена скидка?',
    'Скажите... Стоит отметить, что скидка работает.',
    'Стоит отметить, что в.',
  ];
  assert.deepEqual(unsafe.filter(text => create(text).queue.some(f => f.proposal)), []);
});

for (const [label, quote] of [
  ['Неразрывный пробел после тире', 'Он сказал:\n\u2014\u00a0Для вас в рамках акции будет скидка.'],
  ['Перенос прямой речи', 'Я ответил:\n\u2014 Добрый день.\nДля вас в рамках акции будет скидка.'],
  ['Узкий пробел и перенос CRLF', '\u2013\u202fДобрый день.\r\nСтоит отметить, что в рамках акции будет скидка.'],
  ['Цитата blockquote', '<blockquote>Добрый день. Стоит отметить, что в рамках акции будет скидка.</blockquote>'],
  ['Цитата q', '<q>Добрый день. Стоит отметить, что в рамках акции будет скидка.</q>'],
  ['Вложенные HTML-цитаты', '<Q cite="ответ"><q>Хорошо.</q> Стоит отметить, что в рамках акции будет скидка.</Q>'],
]) {
  test(label + '. В цитате только ручная правка, дальше обе замены доступны', () => {
    const text = quote + '\n\nСтоит отметить, что в рамках акции доставка бесплатная.';
    const s = create(text);
    const inside = s.queue.filter(f => f.a < quote.length);
    assert.ok(inside.some(f => f.name === 'в рамках'));
    assert.deepEqual(inside.filter(f => f.proposal), []);
    assert.deepEqual(s.queue.filter(f => f.proposal).map(f => f.proposal.type), ['intro', 'promo']);
  });
}

for (const [label, punctuation] of [
  ['Реплика в той же строке', ': \u2014 '],
  ['Неразрывный и узкий пробелы', ':\u00a0\u2013\u202f'],
  ['Несколько пробелов и перенос реплики', ':  -\tЗаказ готов.\n'],
  ['Тире после переноса строки', ':\r\n  \u2014 '],
]) {
  test(label + '. Обычный текст по обе стороны реплики можно править', () => {
    const sentence = 'Стоит отметить, что в рамках акции доставка бесплатна.';
    const before = sentence + ' Сотрудник ответил';
    const quote = punctuation + 'Заказ готов. ' + sentence;
    const s = create(before + quote + '\n\n' + sentence);
    const inside = s.queue.filter(f => f.a >= before.length && f.a < before.length + quote.length);
    assert.ok(inside.some(f => f.name === 'в рамках'));
    assert.ok(inside.some(f => f.name === 'Стоит отметить, что'));
    assert.deepEqual(inside.filter(f => f.proposal), []);
    for (const outside of [f => f.a < before.length, f => f.a >= before.length + quote.length]) {
      const available = s.queue.filter(f => outside(f) && f.proposal);
      assert.deepEqual(available.map(f => f.proposal.type), ['intro', 'promo']);
    }
  });
}
