import assert from 'node:assert/strict';
import {readFileSync, readdirSync} from 'node:fs';
import test from 'node:test';
import '../extension/vendor/scan-rules.js';
import '../extension/vendor/scan.js';
import '../extension/vendor/hints.js';
import '../extension/vendor/editor.js';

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

test('Юридический текст. Сохраняем находки и проверяем факты без предложений переписать документ', () => {
  for (const text of [
    'Поставщик не просто принимает заявку, а подтверждает её в течение 2 часов.',
    'Стоит отметить, что заказ готов.',
    'Вот вариант письма:\n\nСумма указана в приложении.',
  ]) {
    const s = create(text, 'legal');
    assert.deepEqual(s.report, humanizerScan(text, 'legal'));
    assert.ok(s.queue.length);
    assert.ok(!s.queue.some(f => f.proposal));
    for (const f of s.queue.filter(f => f.kind === 'ban' || f.kind === 'mk')) {
      assert.match(humanizerHints.hintFor(f.kind, f.cat, f.name, s.genre), /только факты/);
    }
    assert.match(humanizerHints.nextLine(humanizerHints.bandOf(s.report), true, s.report), /только факты/);
  }
});

test('Подсказки к структуре сохраняют перечень полей и авторский ритм', () => {
  for (const [text, genre, expected] of [
    ['- Дата отправки\n- Номер заказа\n- Адрес получателя\n- Имя получателя\n- Способ оплаты\n- Подпись курьера', '', /Сохраните список/],
    ['Платёж поступил. Сумма верна. Товар собран. Посылка уехала. Срок истёк.', 'fiction', /авторский ритм/],
  ]) {
    const s = create(text, genre);
    assert.equal(s.current.kind, 'struct');
    assert.match(s.current.hint, expected);
    assert.equal(humanizerHints.nextLine(humanizerHints.bandOf(s.report), false, s.report), s.current.hint);
  }
});

test('В коротком тексте подсказка отделяет маркеры от запретов', () => {
  const s = create('Новый тариф может повлиять на стоимость 18 заказов.');
  assert.match(humanizerHints.nextLine(humanizerHints.bandOf(s.report), true, s.report), /только жёсткие запреты/);
});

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

const corpus = new URL('../eval/corpus/', import.meta.url);
const fixture = path => readFileSync(new URL(path, corpus), 'utf8');

test('Счёт. Все 19 полей заполняются по очереди, включая повторные номера и сроки', () => {
  const invoice = fixture('modern/sonnet_h_email_invoice.txt');
  assert.equal(humanizerScan(invoice).score, 75);
  const text = '📮 ' + invoice.replace(/\r?\n/g, '\r\n');
  const s = create(text);
  const fields = [...text.matchAll(/\[[^\[\]\r\n]+\]/g)];
  assert.equal(fields.length, 19);
  assert.deepEqual(s.queue.filter(f => f.kind === 'placeholder').map(f => [f.a, f.b, f.name]),
    fields.map(m => [m.index, m.index + m[0].length, m[0]]));
  const values = ['123', '5', 'Ольга', '123', '7 мая', '500', 'руб.', '10 мая', '5', 'трёх дней',
    'поставках', 'Банк', '20 мая', 'приостановить поставки', 'суток', 'Иван', 'Менеджер', 'Фирма', 'Почта'];
  for (const [i, field] of fields.entries()) {
    assert.equal(fragment(s, s.current), field[0]);
    assert.equal(fragment(s, s.accept(s.current, values[i])), values[i]);
  }
  const filled = text.replace(/\[[^\[\]\r\n]+\]/g, () => values.shift());
  assert.equal(s.text, filled);
  assert.ok(!s.queue.some(f => f.kind === 'placeholder'));
  assert.ok(!s.report.readiness.some(f => f.kind === 'placeholder'));
  assert.ok(s.undo());
  assert.equal(fragment(s, s.current), '[Контакты]');
  assert.ok(s.redo());
  assert.equal(s.text, filled);
  assert.equal(s.original, text);
});

test('Ссылки, цитаты, код, даты и переменные не попадают в очередь полей', () => {
  const text = '[Номер][id] [Телефон](url) [телефонная книга][Контакт] [1] [7 мая] [6 ноября] ' +
    '«[Email]» `[время]` A[N] дней, [N] + 1, [N], [вариант / пример].\n\n> [срок]\n\n[срок]';
  const s = create(text);
  assert.deepEqual(s.queue.filter(f => f.kind === 'placeholder').map(f => f.a), [text.lastIndexOf('[срок]')]);
});

test('Ссылка по метке и формула остаются в тексте, срок в списке можно заполнить', () => {
  const text = '📮 Подробнее в [Сумма].\r\n\r\n[СУММА]:\r\n  https://example.org\r\n\r\n' +
    'Срок =  [N] дней + 2 дня.\r\n   - [N] дней на доставку';
  const s = create(text);
  assert.deepEqual(s.queue.filter(f => f.kind === 'placeholder').map(f => f.a), [text.lastIndexOf('[N]')]);
  assert.ok(s.accept(s.current, '5'));
  assert.equal(s.text, text.replace('- [N]', '- 5'));
});

test('Двоеточие перед фразой не превращает повторные поля в ссылки', () => {
  const text = '[Имя]: добрый день!\r\n\r\nС уважением, [Имя]: менеджер по продажам.\r\n\r\n' +
    'См. [Сумма].\r\n\r\n[Сумма]:\r\n  <https://example.org/a b> "К оплате"';
  const s = create(text);
  assert.deepEqual(s.queue.filter(f => f.kind === 'placeholder').map(f => [f.a, fragment(s, f)]),
    [[0, '[Имя]'], [text.lastIndexOf('[Имя]'), '[Имя]']]);
});

test('Ограды кода с CRLF сохраняют позицию настоящего поля после блока', () => {
  for (const fence of ['~~~', '```']) {
    const text = fence + '\r\n[СУММА]: /url\r\n[СУММА]\r\n' + fence + '\r\n\r\n📮 Цена [СУММА]';
    const s = create(text);
    assert.deepEqual(s.queue.filter(f => f.kind === 'placeholder').map(f => f.a), [text.lastIndexOf('[СУММА]')]);
    assert.ok(s.accept(s.current, '100'));
    assert.equal(s.text, text.replace('Цена [СУММА]', 'Цена 100'));
  }
});

test('Срок в скобках остаётся полем только вне формулы', () => {
  const text = 'Срок = ([N] дней + 2 дня) / 3.\nДоставка ([N] дней)\n   - [N] дней на возврат';
  const s = create(text);
  assert.deepEqual(s.queue.filter(f => f.kind === 'placeholder').map(f => f.a),
    [text.indexOf('[N]', text.indexOf('Доставка')), text.lastIndexOf('[N]')]);
});

test('Телефон после имени не делает имя ссылкой', () => {
  const text = 'Шаблон письма клиенту\n[Имя]: [Телефон]\nУважаемый [Имя]!';
  const s = create(text);
  assert.deepEqual(s.queue.filter(f => f.kind === 'placeholder').map(f => f.a),
    [text.indexOf('[Имя]'), text.indexOf('[Телефон]'), text.lastIndexOf('[Имя]')]);
});

test('Ипотека. Все места в семи группах остаются доступны в очереди', () => {
  const s = create(fixture('modern/haiku_explain_mortgage.txt'));
  assert.equal(s.queue.length, 28);
  assert.ok(Array.isArray(s.groups));
  assert.deepEqual(s.groups.map(g => g.items.length), [11, 1, 5, 8, 1, 1, 1]);
  const groups = s.groups;
  assert.ok(Object.isFrozen(groups));
  for (const [index, group] of groups.entries()) {
    assert.ok(Object.isFrozen(group) && Object.isFrozen(group.items));
    for (const item of group.items) {
      assert.ok(s.select(s.queue.indexOf(item)));
      assert.equal(s.current, item);
      assert.equal(s.groupIndex, index);
      assert.equal(s.groups, groups);
      assert.equal(s.groups[index], group);
    }
  }
  assert.equal(s.keepGroup(groups[0]), false);
  assert.equal(s.keepGroup(groups.at(-1)), false);
  assert.equal(s.canUndo, false);
});

for (const [name, text, expected] of [
  ['Эмодзи', 'Товар\n✅ Доставка\n✅ Оплата\n✅ Есть скидки', ['✅', '✅', '✅']],
  ['Знаки без пробела', 'Товар\n✅Год\n  ✅\uFE0FОплата\n✅\u0301Перевод', ['✅', '✅\uFE0F', '✅\u0301']],
  ['Модификаторы в списке', 'Товар\n👉🏽Доставка\n👉🏾Оплата\n👉🏼Есть скидки', ['👉🏽', '👉🏾', '👉🏼']],
  ['Модификаторы в заголовке', 'Фото\n## 👉🏽Доставка\nОкно\n## 👉🏾Оплата\n## 👉Год', ['## 👉🏽', '## 👉🏾', '## 👉']],
  ['Разметка', 'Фото\n## Как проверить статус\nОкно\n## Условия договора', ['## Как', '## Условия']],
  ['Полужирный шрифт', 'Товар\n**Кратко о товаре**\nПродажи\n**Продолжение**\n', ['**Кратко о товаре**', '**Продолжение**']],
]) {
  test(name + '. Подсветка не захватывает слово из предыдущей строки', () => {
    const s = create(text);
    assert.deepEqual(s.groups[0].items.map(item => fragment(s, item)), expected);
    assert.ok(s.keepGroup(s.groups[0]));
    assert.equal(s.text, text);
    assert.ok(s.undo());
    assert.deepEqual(s.groups[0].items.map(item => fragment(s, item)), expected);
  });
}

test('Два тире без пробелов сохраняют точные позиции обоих знаков', () => {
  const s = create('Санкт-Петербург—Москва—Сочи');
  const dashes = s.report.effective_bans.find(hit => hit.name === 'Длинное тире');
  assert.deepEqual(s.groups[0].items.map(item => [item.a, item.b]), dashes.positions);
  assert.deepEqual(s.groups[0].items.map(item => fragment(s, item)), ['—', '—']);
  assert.ok(s.keep(s.current));
  assert.equal(s.current.a, s.text.lastIndexOf('—'));
  assert.equal(s.text, s.original);
});

for (const op of ['keep', 'accept']) {
  test(op + '. После вводной между тире выбирается следующий шаг, включая повтор', () => {
    const s = create('Заказ отправлен. — День. Стоит отметить, что заказ готов. Встреча — завтра. В рамках акции доставка бесплатна.');
    assert.deepEqual(s.groups.map(g => g.items.length), [2, 1, 1]);
    assert.ok(s.select(1));
    assert.equal(s.current.proposal.type, 'intro');
    assert.ok(s[op](s.current));
    assert.equal(s.groupIndex, 1);
    assert.equal(s.current.proposal?.type, 'promo');
    assert.equal(s.text, op === 'keep' ? s.original : s.original.replace('Стоит отметить, что з', 'З'));
    assert.ok(s.undo());
    assert.equal(s.current.proposal?.type, 'intro');
    assert.ok(s.redo());
    assert.equal(s.groupIndex, 1);
    assert.equal(s.current.proposal?.type, 'promo');
    assert.ok(s[op](s.current));
    assert.equal(s.current.a, s.text.indexOf('—'));
  });
}

test('Пропуск группы из несмежных мест. Отмена возвращает выбор, повтор снова убирает группу', () => {
  const s = create('📮 День первый — вторник. Важно понимать, что мы успеем. День второй — среда. В рамках акции доставка бесплатна.');
  assert.equal(s.groupIndex, 0);
  const g = s.groups[0];
  assert.ok(s.select(s.queue.indexOf(g.items[1])));
  assert.equal(s.keepGroup({...g}), false);
  assert.equal(s.keepGroup(g), true);
  assert.equal(s.kept.length, 2);
  assert.equal(s.accepted, 0);
  assert.equal(s.current.kind, 'ban');
  assert.equal(s.groupIndex, 0);
  assert.equal(s.text, s.original);
  const next = s.groups[0];
  assert.ok(s.undo());
  assert.equal(s.current.a, s.text.lastIndexOf('—'));
  assert.equal(s.groupIndex, 0);
  assert.equal(s.keepGroup(g), false);
  assert.equal(s.canUndo, false);
  assert.ok(s.redo());
  assert.notEqual(s.groups[0], next);
  assert.ok(s.revisit(s.kept[1]));
  assert.equal(s.current.a, s.text.lastIndexOf('—'));
  assert.equal(s.groups[0].items.length, 1);
  assert.equal(s.keepGroup(s.groups[0]), false);
});

test('Одинаковые поля и даты отдельно. После последней группы выбирается начало предыдущей', () => {
  const s = create('[Имя] [Дата] [Имя] [Дата]. День — первый. День — второй.');
  assert.ok(Array.isArray(s.groups));
  assert.deepEqual(s.groups.map(g => g.items.length), [1, 1, 1, 1, 2]);
  assert.ok(s.select(s.queue.length - 1));
  assert.ok(s.keepGroup(s.groups[4]));
  assert.equal(s.groupIndex, 3);
  assert.equal(s.current.a, s.text.lastIndexOf('[Дата]'));
  assert.ok(s.accept(s.current, '📆 12 декабря'));
  assert.deepEqual(s.kept.map(f => f.a), [s.text.indexOf('—'), s.text.lastIndexOf('—')]);
});

test('В 48 текстах пропуск каждой группы по очереди сохраняет все находки и отчёт', () => {
  const totals = {files: 0, hits: 0, steps: 0};
  const modern = {...totals};
  const rules = new Set(['Длинное тире', 'markdown-подзаголовок ##', 'жирный подзаголовок **…**', 'эмодзи вместо маркеров списка']);
  for (const dir of ['raw', 'human', 'humanized', 'literary', 'modern']) {
    for (const file of readdirSync(new URL(dir, corpus)).filter(f => f.endsWith('.txt'))) {
      const s = create(fixture(dir + '/' + file));
      const {queue, groups, report} = s;
      assert.ok(Array.isArray(groups), file);
      assert.deepEqual(new Set(groups.flatMap(g => g.items)), new Set(queue), file);
      let steps = 0;
      while (s.current) {
        assert.equal(s.groupIndex, 0, file);
        const group = s.groups[0];
        assert.equal(group.items[0], s.current, file);
        if (group.items.length > 1) {
          assert.ok(rules.has(s.current.name), file);
          assert.deepEqual(group.items, s.queue.filter(f => f.kind === s.current.kind && f.name === s.current.name), file);
          assert.ok(s.keepGroup(group), file);
        } else {
          assert.ok(s.keep(s.current), file);
        }
        assert.ok(++steps <= queue.length, file);
      }
      assert.equal(steps, groups.length, file);
      assert.equal(s.groupIndex, -1, file);
      assert.equal(s.keepGroup(undefined), false, file);
      assert.deepEqual(s.kept, queue, file);
      assert.equal(s.text, s.original, file);
      assert.equal(s.report, report, file);
      for (const t of dir === 'modern' ? [totals, modern] : [totals]) {
        t.files++;
        t.hits += queue.length;
        t.steps += steps;
      }
    }
  }
  assert.deepEqual(totals, {files: 48, hits: 493, steps: 339});
  assert.deepEqual(modern, {files: 30, hits: 320, steps: 193});
});

test('«Важно отметить, что» сохраняет соседнюю пометку при смене регистра', () => {
  const s = create('📮 Посылка в пути. Важно отметить, что в рамках акции доставка бесплатна.');
  const intro = s.current;
  assert.equal(intro.proposal?.type, 'intro');
  assert.equal(fragment(s, intro), 'Важно отметить, что');
  assert.equal(intro.proposal.before, 'Важно отметить, что в');
  assert.equal(intro.proposal.after, 'В');
  assert.equal(fragment(s, intro.proposal), intro.proposal.before);
  assert.ok(s.keep(choose(s, 'mk')));
  assert.ok(s.accept(s.current));
  assert.equal(s.text, '📮 Посылка в пути. В рамках акции доставка бесплатна.');
  assert.equal(s.kept.length, 1);
  assert.equal(fragment(s, s.kept[0]), 'В рамках');
  assert.ok(s.undo());
  assert.equal(s.text, s.original);
  assert.equal(s.accept(intro), false);
});

test('«Сейчас» заменяет оба временных оборота целиком и только после подтверждения', () => {
  for (const phrase of ['На данный момент', 'В данный момент']) {
    const prefix = '📮 Письмо пришло. ';
    const s = create(prefix + phrase + ' заказ готов.');
    const item = s.current;
    assert.equal(item.proposal?.type, 'now');
    assert.equal(fragment(s, item), phrase);
    assert.deepEqual(item.proposal, {
      type: 'now', a: prefix.length, b: prefix.length + phrase.length, before: phrase, after: 'Сейчас',
    });
    assert.equal(s.text, s.original);
    assert.equal(fragment(s, s.accept(item)), 'Сейчас');
    assert.equal(s.text, prefix + 'Сейчас заказ готов.');
    assert.ok(s.undo());
    assert.equal(s.text, s.original);
    assert.equal(s.accept(item), false);
  }
});

test('Для вводной и временного оборота нужны полная фраза, простое продолжение и начало предложения', () => {
  for (const text of [
    'Важно понимать, что время вышло.', 'Важно помнить, что всё готово.', 'Важно отметить что пора.',
    'Важно отметить, что [Имя] ответит.', 'Важно отметить, что\nзаказ готов.', 'Важно отметить, что: заказ готов.',
    'Важно отметить, что ООО ответит.', 'Важно отметить, что оОО ответит.', 'Важно отметить, что 12 коробок хватит.',
    'Важно отметить, что в.', 'Верно... Важно отметить, что всё готово.', 'Сегодня Важно отметить, что пора.',
    'Данный момент упущен.', 'В данный моменте опечатка.', 'На данный момент-времени нет заказа.',
    'На данный момент времени заказ готов.', 'На данный момент инерции влияет масса тела.',
    'В данный момент силы приложены неверно.', 'В данный момент импульса входит масса.',
    'На данный момент [Дата] истекла.', 'На данный момент 12 коробок осталось.',
    'В данный момент.', 'В данный момент, пожалуй, нет.', 'В данный момент\nзаказ готов.',
    'На ДАННЫЙ момент заказ готов.', 'На данный момент заказ2 готов.', 'Сегодня На данный момент всё готово.',
    'Мы рассчитывали на данный момент в фильме.', '1. В данный момент заказ готов.',
  ]) {
    const s = create(text);
    assert.ok(s.queue.some(f => f.kind === 'ban'), text);
    assert.ok(!s.queue.some(f => f.proposal), text);
  }
});

test('Ответ в Google Play. Обе реплики можно убрать по отдельности, замечания и адрес остаются', () => {
  const text = fixture('modern/sonnet_h_reply_app.txt');
  const head = text.slice(0, text.indexOf('\n\n'));
  const question = text.trimEnd().split('\n\n').at(-1);
  const body = text.slice(head.length + 2, text.lastIndexOf('\n\n' + question));
  for (const first of [head, question]) {
    const s = create(text);
    assert.equal(s.report.score, 91);
    const wrappers = () => s.queue.filter(f => f.kind === 'wrapper');
    assert.deepEqual(wrappers().map(f => fragment(s, f)), [head, question]);
    assert.deepEqual(wrappers().map(f => f.proposal?.type), ['opening', 'closing']);
    assert.ok(s.select(s.queue.findIndex(f => f.name === first)));
    const item = s.current;
    assert.equal(item.proposal.before, fragment(s, item.proposal));
    assert.equal(item.proposal.before.trim(), first);
    assert.equal(s.text, text);
    assert.ok(s.keep(item));
    assert.equal(s.text, text);
    assert.equal(wrappers().length, 1);
    assert.ok(s.undo());
    assert.equal(s.accept(item), false);
    assert.ok(s.accept(s.current));
    const middle = first === head ? text.slice(head.length + 2) : head + '\n\n' + body;
    assert.equal(s.text, middle);
    assert.ok(s.accept(choose(s, 'wrapper')));
    assert.equal(s.text, body);
    assert.equal(s.original, text);
    assert.equal(s.report.score, humanizerScan(body).score);
    assert.deepEqual(s.queue.filter(f => f.kind === 'note' || f.kind === 'placeholder').map(f => fragment(s, f)),
      ['[support@ваш-домен.com]', 'Пара замечаний:']);
    assert.ok(s.undo());
    assert.equal(s.text, middle);
    assert.ok(s.redo());
    assert.equal(s.text, body);
  }
});

for (const [file, score] of [['qwen25_product_app', 54], ['gemma3_review_reply_pos', 79]]) {
  test(file + '. Подсвечено всё вступление и только оно, после принятия сохраняется разметка', () => {
    const text = fixture('modern/' + file + '.txt');
    const s = create(text);
    const b = text.indexOf('\n\n') + 2;
    assert.equal(s.report.score, score);
    assert.ok(s.select(s.queue.findIndex(f => f.a === 0 && f.kind === 'mk')));
    assert.equal(fragment(s, s.current), text.slice(0, b - 2));
    assert.deepEqual(s.current.proposal, {type: 'opening', a: 0, b, before: text.slice(0, b), after: ''});
    assert.deepEqual(s.accept(s.current), {a: 0, b: 0});
    assert.equal(s.text, text.slice(b));
    assert.equal(s.original, text);
    assert.ok(s.undo());
    assert.equal(s.text, text);
    assert.ok(s.redo());
    assert.equal(s.text, text.slice(b));
  });
}

test('Границы абзацев с CRLF. Другие решения и предложения в тексте не пропадают', () => {
  for (const [head, question] of [
    ['Вот пример письма:', 'Хотите, я подготовлю короткую версию?'],
    ['Конечно! Вот вариант описания товара:', 'Хотите, сделаю вариант покороче?'],
    ['Вот несколько вариантов ответа на отзыв клиента:', 'Хотите, я напишу более короткий вариант (до 250 знаков)?'],
  ]) {
    const prefix = head + '  \r\n \r\n\r\n';
    const body = '  **Добрый день, [Имя]!**  \r\n\r\n📮 Заказ готов.\r\n\r\nНа данный момент доставка доступна.';
    const tail = '\r\n  \r\n' + question + '  \r\n';
    const s = create(prefix + body + tail);
    assert.ok(s.keep(choose(s, 'placeholder')));
    assert.ok(s.select(s.queue.findIndex(f => f.a === 0)));
    assert.equal(fragment(s, s.current), head);
    assert.equal(s.current.proposal?.before, prefix);
    assert.ok(s.accept(s.current));
    const last = choose(s, 'wrapper');
    assert.equal(fragment(s, last), question);
    assert.equal(last.proposal?.before, tail);
    assert.ok(s.accept(last));
    assert.equal(s.text, body);
    assert.equal(fragment(s, s.kept[0]), '[Имя]');
    assert.ok(s.accept(choose(s, 'ban')));
    assert.equal(s.text, body.replace('На данный момент', 'Сейчас'));
  }
});

test('Варианты ответа сами имеют маркеры. Оставленный вариант сохраняется при удалении анонса', () => {
  const body = '**Вариант 1:**\nДобрый день!\n\n**Вариант 2:**\nЗдравствуйте!';
  const s = create('Вот несколько вариантов ответа:\n\n' + body);
  assert.ok(s.select(1));
  assert.ok(s.keep(s.current));
  assert.ok(s.select(0));
  assert.ok(s.accept(s.current));
  assert.equal(s.text, body);
  assert.equal(s.kept[0].a, 0);
  assert.equal(s.current.a, body.indexOf('**Вариант 2'));
});

test('Служебные реплики. Неоднозначные случаи, сведения, речь, код, списки и поля оставляем автору', () => {
  const head = 'Вот вариант ответа:';
  const question = 'Хотите, сделаю короткий вариант?';
  const body = 'Заказ готов.';
  for (const text of [
    head, head + '\n\n  ', question, head + '\n' + body, body + '\n' + question,
    'Примечание для редактора:\n' + head + '\n\n' + body,
    'Автор спросил:\n\n' + question, body + '\n\n' + question + '\n\nПодпись',
    ...['Конечно!', 'Конечно! Мы поможем:', 'Вот вариант ответа для [Имя]:', 'Вот вариант письма с оплатой до 1 мая:',
      'Вот вариант ответа, проверьте адрес:', 'Вот несколько вариантов решения задачи:', 'Вот вариант ответа на вопрос экзамена:',
      '- ' + head, '    ' + head, '«' + head + '»', '`' + head + '`', '~~~\n' + head + '\n~~~',
    ].map(line => line + '\n\n' + body),
    ...['Хотите, сделаю вариант?', 'Хотите, я предложу вариант оплаты?', 'Хотите, сделаю короткий вариант договора?',
      'Хотите, я подготовлю короткую версию к 18 мая?', 'Хотите, сделаю короткий вариант (бюджет 350 рублей)?',
      'Хотите, я подготовлю короткую версию для [Имя]?', 'Хотите, я сделаю короткий вариант (срок в 350 дней)?',
      '— ' + question, '1. ' + question, '    ' + question, '«' + question + '»', '~~~\n' + question, '<q>\n\n' + question,
    ].map(line => body + '\n\n' + line),
    ...['sonnet_h_email_invoice', 'sonnet_tg_coffee', 'sonnet_uni_intro'].map(id => fixture('modern/' + id + '.txt')),
  ]) {
    assert.ok(!create(text).queue.some(f => ['opening', 'closing'].includes(f.proposal?.type)), text);
  }
});

const shortOffer = 'Хотите, чтобы я сократил текст?';

test('Указание сохранить первую строку или абзац исключает удаление вступления', () => {
  for (const text of [
    'Вот вариант ответа:\n\nДобрый день!\n\nПримечание для редактора:\nНе удаляйте первый абзац.',
    'Вот несколько вариантов ответа:\n\nПримечание для редактора:\nСохраните первую строку дословно.',
    'Вот вариант письма:\r\n\r\nДобрый день!\r\n\r\nОставьте вступление без изменений.',
  ]) {
    const s = create(text);
    assert.ok(s.select(s.queue.findIndex(f => f.a === 0)));
    assert.equal(s.current.proposal, undefined, text);
    assert.equal(s.accept(s.current), false);
    assert.equal(s.text, text);
  }
  const s = create('Вот вариант ответа:\n\nСохраните последний абзац. Первую строку обсудим.\n\n' + shortOffer);
  assert.equal(s.queue.find(f => f.a === 0).proposal?.type, 'opening');
  assert.ok(!s.queue.some(f => f.proposal?.type === 'offer'));
});

for (const [question, type] of [[shortOffer, 'offer'], ['Хотите, я сделаю короткую версию?', 'closing']]) {
  test(type + '. Указание сохранить последний вопрос, строку или абзац исключает удаление', () => {
    for (const instruction of [
      'Примечание для редактора:\nСохраните последний вопрос дословно.',
      'Заказчик просил оставить последнюю фразу.',
      'Последнюю строку не трогайте!',
      'Не удаляйте финальный абзац.\r\n\r\n📮 Заказ готов.',
      'Оставьте, пожалуйста, следующее предложение без изменений.',
      'Заключительную реплику сохранить.',
      'Последний вопрос оставляем.',
      'Последнюю строку не редактируйте.',
    ]) {
      const s = create(instruction + '\n\n' + question);
      assert.ok(s.select(s.queue.findIndex(f => f.a === s.text.indexOf(question))));
      assert.equal(s.current.proposal, undefined, instruction);
      assert.equal(s.accept(s.current), false);
      assert.equal(s.text, s.original);
    }
    const s = create('Пара замечаний:\nСохраните номер заказа. Последний вопрос решим завтра.\n\n' + question);
    assert.equal(s.queue.find(f => f.a === s.text.indexOf(question)).proposal?.type, type);
  });
}

test('Удаление последней приписки захватывает разделитель и конечные пробелы, отмена сохраняет выбор', () => {
  for (const [text, body] of [
    ['📮 Заказ готов.\r\n  \r\n' + shortOffer + '  \r\n', '📮 Заказ готов.'],
    ['Заказ готов.\n\n' + shortOffer, 'Заказ готов.'],
    [fixture('modern/haiku_habr_microservices.txt'), fixture('modern/haiku_habr_microservices.txt').split('\n\nХотите,')[0]],
  ]) {
    const s = create(text);
    assert.ok(s.select(s.queue.findIndex(f => f.name === 'предложение доработки')));
    const item = s.current;
    assert.equal(item.proposal?.type, 'offer');
    const tail = text.slice(body.length);
    assert.equal(fragment(s, item), tail.trim());
    assert.deepEqual(item.proposal, {type: 'offer', a: body.length, b: text.length, before: tail, after: ''});
    assert.equal(s.text, text);
    assert.deepEqual(s.accept(item), {a: body.length, b: body.length});
    assert.equal(s.text, body);
    assert.equal(s.accepted, 1);
    assert.ok(s.undo());
    assert.equal(s.current.a, item.a);
    assert.equal(s.text, text);
    assert.ok(s.redo());
    assert.equal(s.text, body);
  }
});

test('Вопросы автора, списки, поля, оговорки, примечания и спорные границы остаются без удаления', () => {
  for (const text of [
    ...['sonnet_h_email_invoice', 'sonnet_tg_coffee', 'sonnet_uni_intro', 'sonnet_h_reply_app'].map(id => fixture('modern/' + id + '.txt')),
    shortOffer, 'Заказ готов. ' + shortOffer, 'Заказ готов.\n' + shortOffer,
    'Автор ответил:\n\n' + shortOffer, 'Заказ готов.\n\n— ' + shortOffer,
    'Письмо готово.\n\nХотите, чтобы я сократил текст',
    'Письмо готово.\n\nХотите, чтобы я приехал завтра?', 'Письмо готово.\n\nМогу помочь с оплатой.',
    'Письмо готово.\n\nХотите, чтобы я сократил текст для [Имя]?',
    'Письмо готово.\n\nХотите, чтобы я сократил текст до 12 декабря?',
    'Письмо готово.\n\nХотите, чтобы я сократил текст до 200 знаков?',
    'Письмо готово.\n\nХотите, чтобы я сократил текст, если будет время?',
    ...[' Сроки не меняются.', ' Могу сделать перевод завтра.', '\nАнна', '\n\nПримечание для редактора:', '\n\n[Дата]'].map(tail => 'Заказ готов.\n\n' + shortOffer + tail),
  ]) {
    const s = create(text);
    assert.ok(s.queue.some(f => f.name === 'предложение доработки' || f.kind === 'wrapper'), text);
    assert.ok(!s.queue.some(f => f.proposal?.type === 'offer'), text);
  }
  const both = create('Заказ готов.\n\nХотите, чтобы я сократил текст для [Имя] — к понедельнику?');
  assert.deepEqual(kinds(both), ['placeholder', 'ban', 'mk']);
  assert.equal(fragment(both, both.queue[2]), 'Хотите, чтобы я');
});

test('Цитаты, код и прямая речь защищены от новых предложений', () => {
  for (const body of ['Заказ готов. Важно отметить, что всё в порядке.', 'Заказ готов. На данный момент всё готово.', 'Заказ готов.\n\n' + shortOffer]) {
    for (const quoted of ['Он сказал: «' + body, '<pre>' + body, '~~~\n' + body, '— ' + body.replace('\n\n', '\n'), '    ' + body.replace('\n\n', '\n\n    ')]) {
      assert.ok(!create(quoted).queue.some(f => f.proposal), quoted);
    }
  }
});

test('«Данный» в пяти сочетаниях из корпуса. Правка затрагивает только указательное слово', () => {
  for (const [file, phrase, after] of [
    ['modern/sonnet_uni_intro.txt', 'данного исследования', 'этого'],
    ['raw/business_claude_05.txt', 'данный подход', 'этот'],
    ['raw/business_gemini_06.txt', 'Данное решение', 'Это'],
    ['raw/business_gemini_06.txt', 'данную технологию', 'эту'],
    ['raw/docs_gpt_07.txt', 'Данное руководство', 'Это'],
  ]) {
    const s = create(fixture(file));
    const a = s.text.indexOf(phrase);
    assert.ok(a >= 0);
    assert.ok(s.select(s.queue.findIndex(f => f.a === a)));
    const before = phrase.split(' ')[0];
    const b = a + before.length;
    assert.deepEqual(s.current.proposal, {type: 'plain', a, b, before, after}, phrase);
    assert.equal(fragment(s, s.current), before);
    assert.equal(s.text, s.original);
    assert.equal(fragment(s, s.accept(s.current)), after);
    assert.equal(s.text, s.original.slice(0, a) + after + s.original.slice(b));
    assert.ok(s.undo());
    assert.equal(s.text, s.original);
    assert.equal(s.current.a, a);
  }
});

test('Регистр «этот» пересчитывается после удаления вводной', () => {
  const s = create('Важно отметить, что данный подход работает.');
  assert.equal(s.queue[1].proposal?.after, 'этот');
  assert.ok(s.accept(s.current));
  assert.equal(s.current.proposal?.after, 'Этот');
  assert.ok(s.accept(s.current));
  assert.equal(s.text, 'Этот подход работает.');
});

test('Безопасная замена «данный» требует совпадения контекста, формы и границы существительного', () => {
  for (const text of [
    'Данный мне ответ верен.', 'Данное слово нужно сдержать.', 'Данное нам решение принято.',
    'Данный комплексный подход работает.', 'Согласовали данную технологию.', 'Решили внедрить данную технологию.',
    'Данное руководство2.', 'Данный подход_новый.', 'Данное решение/приказ.', 'Данное решение-то согласовали.',
    'Данный подход̆ учтён.', 'Данное руководствоМ.', 'Данное Решение одобрили.', 'ДАННЫЙ подход.',
    'Тест-данный подход.', 'Данного исследованиями не докажешь.', 'Она сказала: "Данный подход работает."',
    '— Данное решение принято.', '<code>Данный подход</code>', 'В Данный подход вложили деньги.',
    'По этому вопросу ранее данное решение отменяется.', 'Данное\nрешение принято.',
  ]) {
    const s = create(text);
    assert.ok(s.queue.some(f => f.name === 'Данный/Данная/Данное'), text);
    assert.ok(!s.queue.some(f => f.proposal?.type === 'plain'), text);
  }
});

test('Решение о месте сохраняется при изменении границы подсветки после заполнения поля', () => {
  for (const tail of [' Важно отметить, что пора.', ' На данный момент заказ готов.', '\n\n' + shortOffer]) {
    const s = create('У [Имя] письмо.' + tail);
    assert.ok(s.select(1));
    assert.ok(s.current.proposal);
    assert.ok(s.keep(s.current));
    assert.ok(s.accept(s.current, '«Маши 📨'));
    assert.equal(s.kept.length, 1, tail);
    assert.equal(s.kept[0].proposal, undefined);
    assert.equal(s.current, null);
    assert.ok(s.revisit(s.kept[0]));
    assert.equal(s.current.proposal, undefined);
    assert.equal(s.current.a, create(s.text).current.a);
  }
});

test('«Сейчас» исключает указание на конкретный момент и прошедшее время', () => {
  const unsafe = [
    'На данный момент в договоре обратил внимание юрист.',
    'На данный момент я обратил внимание ещё вчера.',
    'В данный момент мы смотрели на экран.',
    'На данный момент заказ был уже готов.',
    'В данный момент мы будем ждать гостей.',
  ];
  assert.deepEqual(unsafe.filter(text => create(text).queue.some(f => f.proposal?.type === 'now')), []);
  const s = create('На данный момент мы ждём от вас список гостей.');
  assert.equal(s.current.proposal?.type, 'now');
  assert.ok(s.accept(s.current));
  assert.equal(s.text, 'Сейчас мы ждём от вас список гостей.');
});

test('«Сейчас» с кратким сказуемым требует конца предложения', () => {
  const unsafe = [
    'На данный момент заказ отправлен не был.',
    'В данный момент доступ открыт не был.',
    'В данный момент заказ готов был лишь у меня.',
    'На данный момент заказ готов будет завтра.',
    'В данный момент посылка отправлена\nне была.',
    'На данный момент письмо готово, как мне кажется, не было.',
  ];
  assert.deepEqual(unsafe.filter(text => create(text).queue.some(f => f.proposal?.type === 'now')), []);
  for (const clause of ['заказ готов.', 'доставка завершена! Ждём подтверждения.', 'письмо отправлено', 'мы ждём от вас список гостей.']) {
    const s = create('На данный момент ' + clause);
    assert.equal(s.current.proposal?.type, 'now', clause);
    assert.ok(s.accept(s.current));
    assert.equal(s.text, 'Сейчас ' + clause);
  }
});

test('«Данное решение» с зависимыми словами сохраняет смысл причастия при разных пробелах', () => {
  const unsafe = [
    'Мы обсудили только что данное решение.',
    'Мы обсудили уже данное решение.',
    'Мы обсудили ранее  данное решение.',
    'Мы обсудили ранее\u00a0данное решение.',
    'Мы обсудили ранее\u202fданное решение.',
    'Мы обсудили недавно данное решение.',
    'Мы обсудили министром данное решение.',
  ];
  assert.deepEqual(unsafe.filter(text => create(text).queue.some(f => f.proposal?.type === 'plain')), []);
  for (const space of [' ', '  ', '\u00a0', '\u202f']) {
    const s = create('Актуальность' + space + 'данного исследования очевидна.');
    assert.equal(s.current.proposal?.after, 'этого');
  }
});
