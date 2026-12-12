"""Опциональный опыт с авторской пунктуацией. Требует локальную Ollama."""
import json
import re

from run_editorial_pilot import CASES, ROOT, TASK, generate, load_edit_prompt, write_json

PRESERVE = ("Сохрани авторские тире и осмысленное противопоставление. "
            "Не добавляй их от себя. Не сглаживай паузы.\n\n")
CONTRAST = re.compile(r"\bне (?:просто|только)\b|\bне\b[^.!?\n]{1,55}, а\b", re.I)


def markers(text):
    return {"dash": text.count("—"), "contrast": len(CONTRAST.findall(text))}


def main():
    pilot = json.loads(CASES.read_text(encoding="utf-8"))
    cases = {"voice07": pilot["voice07"]["text"],
             "delivery": "Нам нужен не отчёт о задержке, а дата следующей поставки.",
             "workshop": "Ремонт — это вам не выходной, а неделя на стремянке.",
             "plain": "Прошу осуществить проверку адреса до среды. Если всё верно, отвечать не нужно."}
    base = load_edit_prompt(ROOT.parent / "skills/humanizer-ru")
    results = []
    for key, source in cases.items():
        for instruction in ("", PRESERVE):
            for repeat in (1, 2):
                answer = generate(base + "\n\n" + instruction + TASK + source, repeat)
                results.append(dict(case=key, repeat=repeat, preserve=bool(instruction), source=source,
                                    before=markers(source), after=markers(answer["output"]), **answer))
    path = ROOT / "out/dash-probe.json"
    path.parent.mkdir(exist_ok=True, parents=True)
    write_json(path, results)
    print(path)


if __name__ == "__main__":
    main()
