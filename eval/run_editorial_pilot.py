"""Локальный опыт без инструментов. По умолчанию только сборка слепого пакета."""
from __future__ import annotations

import argparse
import json
import urllib.request
from pathlib import Path

from probe_installed_skill import SYSTEM, TASK, build_jobs, write_json
from skill_prompts import load_edit_prompt

ROOT = Path(__file__).resolve().parent
CASES = ROOT / "review-2026-12-12/pilot.json"
MODEL = "qwen2.5:7b"
OPTIONS = dict(num_ctx=16384, num_predict=180, temperature=0.3)


def generate(prompt: str, repeat: int) -> dict:
    body = dict(model=MODEL, system=SYSTEM, prompt=prompt, stream=False,
                options=dict(OPTIONS, seed=1212 + repeat))
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=260) as response:
        result = json.load(response)
    return dict(output=result["response"].strip(), reason=result.get("done_reason"),
                nt=result.get("prompt_eval_count"), generated=result.get("eval_count"))


def run(out: Path, cases: dict, jobs: list, prompts: dict) -> None:
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "key.json", jobs)
    write_json(out / "prompts.json", prompts)
    for arm in ("candidate", "skill", "control"):
        prefix = prompts[arm] + "\n\n" if prompts[arm] else ""
        for job in jobs:
            if job["arm"] != arm:
                continue
            source = cases[job["case"]]["text"]
            answer = generate(prefix + TASK + source, job["repeat"])
            write_json(out / (job["id"] + ".json"), dict(id=job["id"], source=source, **answer))


def blind(out: Path, cases: dict, jobs: list) -> list:
    """Собираем в порядке случайных ID. Одинаковые ответы можно оценить вместе."""
    if jobs != json.loads((out / "key.json").read_text(encoding="utf-8")):
        raise ValueError("Таблица вариантов не совпадает с планом")
    groups = {}
    for job in jobs:
        sample = json.loads((out / (job["id"] + ".json")).read_text(encoding="utf-8"))
        source = cases[job["case"]]["text"]
        if sample["id"] != job["id"] or sample["source"] != source:
            raise ValueError(job["id"])
        key = (source, sample["output"])
        groups.setdefault(key, []).append(job["id"])
    return [dict(ids=ids, source=source, output=output) for (source, output), ids in groups.items()]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--generate", action="store_true", help="запустить 240 запросов к локальной Ollama")
    ap.add_argument("--base", type=Path, help="каталог с SKILL.md 3.32.3")
    ap.add_argument("--candidate", type=Path, help="каталог с SKILL.md кандидата")
    args = ap.parse_args()
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    jobs = build_jobs(cases, 2, 12122026, True)
    if args.generate:
        if not args.base or not args.candidate:
            ap.error("для генерации нужны --base и --candidate")
        prompts = dict(skill=load_edit_prompt(args.base), candidate=load_edit_prompt(args.candidate),
                       control="")
        run(args.out, cases, jobs, prompts)
    groups = blind(args.out, cases, jobs)
    with (args.out / "blind.jsonl").open("w", encoding="utf-8") as file:
        for group in groups:
            print(json.dumps(group, ensure_ascii=False), file=file)
    print(f"{len(jobs)} запусков, {len(groups)} разных пар")


if __name__ == "__main__":
    main()
