#!/usr/bin/env python3
"""Тесты самих гейтов честности: check_examples.py и self_scan.py.

Гейт, который ничего не ловит, хуже отсутствия гейта: он создаёт ложное
чувство защиты. Здесь проверяется, что каждый гейт срабатывает на заведомо
плохом материале и молчит на заведомо чистом.

Запуск:  python scripts/test_gates.py
"""

from __future__ import annotations

import json
import re
import sys
from unittest.mock import patch
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import check_examples as ce  # noqa: E402
import self_scan as ss  # noqa: E402
import bump_release as br  # noqa: E402
import check_live_distribution as cld  # noqa: E402
from humanizer_metrics.markers import scan_hard_bans  # noqa: E402

failures: list[str] = []
passed = 0


def check(name: str, ok: bool, detail: str = "") -> None:
    global passed
    if ok:
        passed += 1
    else:
        failures.append(f"{name}{': ' + detail if detail else ''}")


def facts_of(text: str) -> set[str]:
    return ce.facts(text)[0]


# Версия в каталоге независима от опубликованных байтов.
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / "SKILL.md").write_text("тест", encoding="utf-8")
    sha = cld.skill_manifest(root)["SKILL.md"]
    def response(value):
        return 200, json.dumps(value).encode()
    for tag, digest, expected in [("1.0.0", sha, ["DRIFT", "OK"]), ("3.32.3", "0"*64, ["OK", "DRIFT"])]:
        card = {"owner": {"handle": "ilyautov"}, "skill": {"slug": "humanizer-ru", "tags": {"latest": tag}}}
        data = {"version": {"version": tag, "files": [{"path": "SKILL.md", "sha256": digest}]}}
        with patch.object(cld, "fetch", side_effect=[response(card), response(data)]) as http:
            check("ClawHub сверяет версию и содержимое раздельно",
                  [x.status for x in cld.check_clawhub("3.32.3", root)] == expected)
            check("запрошен тот же тег", http.call_args.args[0].endswith("/versions/" + tag))
    with patch.object(cld, "fetch", side_effect=TimeoutError):
        check("нет ложного успеха при сбое сети",
              [x.status for x in cld.check_clawhub("3.32.3", root)] == ["UNAVAILABLE"] * 2)

lock = '{"name":"humanizer-ru","version":"1.0","packages":{"":{"name":"humanizer-ru","version":"2.0"},"node_modules/x":{"version":"3.0"}}}'
check("учитываются обе версии lockfile и только они",
      [v for rel, rx in br.VERSION_TARGETS if rel == "package-lock.json" for v in re.findall(rx, lock)] == ["1.0", "2.0"])


# --- check_examples: извлечение фактов -----------------------------------
check("цифра ловится", "число:13" in facts_of("выросло на 13%"))
check("год ловится", "число:2023" in facts_of("вышел в 2023-м"))
check("месяц ловится", "месяц:март" in facts_of("в марте выкатили"))
check("имя вне словаря ловится", "имя:стэнфорд" in facts_of("Стэнфорд гонял эксперимент"))
check("латиница ловится", "имя:excel" in facts_of("работали в Excel-таблицах"))
check("организация ловится", "имя:яндекс" in facts_of("Это сделал Яндекс"))
check("число словами ловится", "число словами:сорок" in facts_of("экономит сорок минут"))
check("обычное слово не имя", not any(f.startswith("имя:") for f in facts_of("Команда выросла вдвое")),
      str(facts_of("Команда выросла вдвое")))
check("мелкие количества мягкие", "два" in ce.facts("сделали два подхода")[1])

# --- check_examples: сравнение пары ---------------------------------------
dirty = ce.Pair(path=Path("x.md"), line=1,
                before="Исследования показывают, что удалёнка работает.",
                after="Стэнфорд мерил два года: на 13% продуктивнее.")
hard, _ = ce.check(dirty)
check("выдуманные факты валят пару", bool(hard), str(hard))

clean = ce.Pair(path=Path("x.md"), line=1,
                before="Осуществление процесса оптимизации способствует повышению эффективности.",
                after="Навели порядок в процессах, стало быстрее работать.")
check("честная пара проходит", not ce.check(clean)[0], str(ce.check(clean)[0]))

morph = ce.Pair(path=Path("x.md"), line=1,
                before="В Стэнфорде мерили продуктивность.",
                after="Стэнфорд мерил продуктивность.")
check("словоформа имени не считается новым фактом", not ce.check(morph)[0])

alias = ce.Pair(path=Path("x.md"), line=1,
                before="Искусственный интеллект внедряют повсеместно.",
                after="AI внедряют повсеместно.")
check("алиас сущности не считается новым фактом", not ce.check(alias)[0])

# --- check_examples: разбор разметки --------------------------------------
sample = ROOT.parent / "skills" / "humanizer-ru" / "references" / "catalog.md"
pairs = ce.collect_pairs(sample)
check("пары в каталоге находятся", len(pairs) >= 5, f"найдено {len(pairs)}")
check("метка «факты автора» распознаётся", any(p.author_facts for p in pairs))

# --- self_scan: вырезание цитат -------------------------------------------
check("ёлочки вырезаются", "является" not in ss.strip_quotes("Слово «является» под баном"))
check("код вырезается", "является" not in ss.strip_markdown("Слово `является` под баном"))
check("плохая половина примера вырезается",
      "современном" not in ss.strip_bad_examples("До: В современном мире всё меняется."))
check("хорошая половина примера остаётся",
      "порядок" in ss.strip_bad_examples("После: Навели порядок в процессах."))
check("html-теги вырезаются", "<b>" not in ss.strip_html("<b>Текст</b>"))
check("номера строк не съезжают",
      ss.strip_quotes("а\n«б»\nв").count("\n") == 2)
with tempfile.TemporaryDirectory() as tmp:
    fixture = Path(tmp) / "fixture.md"
    fixture.write_text(
        "Слово является маркером. <!-- self-scan: ok — цитируем сам бан -->\n"
        "## Быстрый сканер\nявляется, стоит отметить\n"
        "## Дальше\nЗдесь текст является плохим.\n",
        encoding="utf-8",
    )
    prose = ss.prose_of(fixture)
    check("пометка снимает строку", "маркером" not in prose, prose[:60])
    check("раздел словаря маркеров снимается", "стоит отметить" not in prose)
    check("остальная проза проверяется", bool(scan_hard_bans(prose)), prose)

# --- self_scan: сам бан ловится -------------------------------------------
check("бан в прозе ловится", bool(scan_hard_bans("Данный подход является ключевым.")))
check("чистая проза не ловится", not scan_hard_bans("Навели порядок в процессах, стало быстрее."))

# --- check_examples: количества без источника -----------------------------
_pair = lambda b, a: ce.Pair(path=Path("x"), line=1, before=b, after=a)  # noqa: E731
_h, _s = ce.check(_pair("В современном мире AI меняет бизнес.",
                        "Я внедрил AI в три проекта. Два ускорились вдвое."))
check("два и больше количеств без числа в исходнике: ошибка", bool(_h), str((_h, _s)))
_h, _s = ce.check(_pair("Проекты шли по-разному.", "Я запустил три проекта. Два окупились."))
check("«три проекта, два окупились» без источника: ошибка, не заметка", bool(_h), str((_h, _s)))
_h, _s = ce.check(_pair("Это важно.", "Во-первых, это один из ключевых пунктов. В первую очередь для новичков."))
check("идиомы «один из», «в первую очередь» не факты", not _h, str((_h, _s)))
_h, _s = ce.check(_pair("Задача сложная, но решение есть.",
                        "С одной стороны, задача сложная. С другой, решить её можно в два счёта."))
check("пара идиом с числительными не считается фактами", not _h, str((_h, _s)))
_h, _s = ce.check(_pair("Скорость выросла на 50%.", "Скорость выросла вдвое."))
check("пересказ числа из исходника остаётся заметкой", not _h and _s, str((_h, _s)))
_h, _s = ce.check(_pair("Команда росла.", "Команда выросла вдвое."))
check("одно количество без источника остаётся заметкой", not _h and _s, str((_h, _s)))

# --- check_examples: балл из JSON сканера в обоих форматах ----------------
check("балл-словарь", ce.extract_score({"score": {"score": 34, "band": "x"}}) == 34)
check("балл-число", ce.extract_score({"score": 34, "band": "x"}) == 34)
for _bad in ({}, {"score": {}}, {"score": "34"}, {"score": None}):
    try:
        ce.extract_score(_bad)
        check(f"нет балла падает: {_bad}", False)
    except ValueError:
        check(f"нет балла падает: {_bad}", True)

# --- bump_release: счётчики видят числа сквозь HTML-теги -------------------
check("счётчик паттернов сквозь <b></b><span>",
      br.RE_PATTERN_COUNT.findall('<b>54</b><span>признака AI-текста</span>') == ["54"])
check("счётчик банов сквозь теги",
      br.RE_BAN_COUNT.findall('<b>20</b><span>жёстких запретов</span>') == ["20"])
check("обычный текст считается как прежде",
      br.RE_PATTERN_COUNT.findall("каталог из 64 признаков") == ["64"])
check("штраф сканера «-27  маркеры: 14» не принимается за размер каталога",
      br.RE_PATTERN_COUNT.findall("  -27  маркеры: 14 (13.5/100 слов)") == [])
check("год перед тегом без существительного не ловится",
      br.RE_PATTERN_COUNT.findall("<b>2026</b><span>год</span>") == [])

# --- bump_release: категории сканера не путаются с категориями каталога ----
check("«правил в 23 категориях» не считается категориями каталога",
      br.RE_CATEGORY_COUNT.findall("сканер проверяет 170+ правил в 23 категориях") == [])
check("«правил в 23 категориях» сверяется с числом категорий сканера",
      br.RE_SCANNER_CATEGORY_COUNT.findall("сканер проверяет 170+ правил в 23 категориях") == ["23"])
check("«67 признаков в 16 категориях» по-прежнему каталог",
      br.RE_CATEGORY_COUNT.findall("67 признаков в 16 категориях") == ["16"])

# --- self_scan: длинное тире в строковых литералах JS ----------------------
D = "\u2014"
check("тире в шаблонной строке ловится",
      ss.js_string_dashes("const a = 1;\nconst s = `${g.name} " + D + " до ${n}`;") == [2])
check("тире в кавычках ловится", ss.js_string_dashes("x('" + D + "')") == [1])
check("тире в комментарии не ловится",
      ss.js_string_dashes("// a " + D + " b\n/* " + D + " */ const x = 1;") == [])
check("тире в регулярке не ловится, кавычка внутри класса не ломает разбор",
      ss.js_string_dashes("const r = /[\"" + D + "]/g; const ok = 'да';") == [])
check("escape \\u2014 в строке не ловится", ss.js_string_dashes('const e = "\\u2014";') == [])
check("«23 категории быстрого сканера» считаются как категории сканера",
      br.RE_SCANNER_CATEGORY_COUNT.findall("23 категории быстрого сканера") == ["23"]
      and br.RE_CATEGORY_COUNT.findall("23 категории быстрого сканера") == [])
check("категории каталога не путаются со сканерными",
      br.RE_CATEGORY_COUNT.findall("67 паттернов в 16 категориях") == ["16"])
check("«21 жёсткий запрет» и «21 запрещённая конструкция» это счётчики банов",
      br.RE_BAN_COUNT.findall("21 жёсткий запрет, 21 запрещённая конструкция") == ["21", "21"])
check("китайская витрина: признаки, баны, категории",
      br.RE_ZH_PATTERN_COUNT.findall("**67 个俄语 AI 特征**") == ["67"]
      and br.RE_ZH_BAN_COUNT.findall("**21 条硬性禁用结构**") == ["21"]
      and br.RE_ZH_CATEGORY_COUNT.findall("（分 16 类）") == ["16"])

# --- check_live_distribution: разбор живых страниц без сети ---------------
check("версия сайта берётся из подвала",
      cld.parse_site_version('<ul class="foot-meta"><li>humanizer-ru</li><li>v3.20</li><li>MIT</li></ul>') == "3.20")
check("подвал без версии даёт пустую строку", cld.parse_site_version("<li>MIT</li>") == "")
check("версия карточки skills.sh из экранированного заголовка SKILL.md",
      cld.parse_skills_sh_version(r'Tb05,\u003ch1\u003eHumanizer-RU v3.17.0\u003c/h1\u003e') == "3.17.0")
check("чужая версия Next.js на карточке не принимается за нашу",
      cld.parse_skills_sh_version('"next":"3.97.75"') == "")
check("совпадение даёт OK", cld.compare("x", "3.20.0", "3.20.0", True).status == "OK")
check("расхождение даёт DRIFT", cld.compare("x", "3.20.0", "3.19.2", True).status == "DRIFT")

check("версия PyPI берётся из info.version",
      cld.parse_pypi_version(b'{"info": {"version": "3.31.5"}}') == "3.31.5")
_reg = (b'{"servers": ['
        b'{"server": {"name": "io.github.other/humanizer-ru", "version": "9.9.9"},'
        b' "_meta": {"io.modelcontextprotocol.registry/official": {"isLatest": true}}},'
        b'{"server": {"name": "io.github.ilyautov/humanizer-ru", "version": "3.31.4"},'
        b' "_meta": {"io.modelcontextprotocol.registry/official": {"isLatest": false}}},'
        b'{"server": {"name": "io.github.ilyautov/humanizer-ru", "version": "3.31.5"},'
        b' "_meta": {"io.modelcontextprotocol.registry/official": {"isLatest": true}}}]}')
check("реестр MCP: берётся наша карточка с isLatest, чужая тёзка пропускается",
      cld.parse_mcp_registry_version(_reg) == "3.31.5")
check("реестр MCP: нашей карточки нет, версия пустая",
      cld.parse_mcp_registry_version(b'{"servers": []}') == "")

print("=== test_gates ===")
if failures:
    print(f"  прошло {passed}, упало {len(failures)}:")
    for f in failures:
        print("  ✗", f)
    raise SystemExit(1)
print(f"OK — {passed} проверок прошли.")
