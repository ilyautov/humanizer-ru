"""Проверить разметку и вывести замеры по исходникам. Запросов к модели нет."""
from __future__ import annotations

import json
from pathlib import Path

from probe_installed_skill import build_jobs

HERE = Path(__file__).resolve().parent / "review-2026-12-12"
ARMS = {"skill": "3.32.3", "candidate": "Кандидат", "control": "Без скилла"}


def load_data():
    cases = json.loads((HERE / "pilot.json").read_text(encoding="utf-8"))
    jobs = build_jobs(cases, 2, 12122026, True)
    rows = [json.loads(line) for line in (HERE / "ratings.jsonl").read_text(encoding="utf-8").splitlines()]
    if len(rows) != len(jobs) or {r["id"] for r in rows} != {j["id"] for j in jobs}:
        raise ValueError("Неполная или повторная разметка")
    by_id = {r["id"]: r for r in rows}
    for job in jobs:
        r = by_id[job["id"]]
        if any(r[k] != v for k, v in job.items()):
            raise ValueError(f"Неверный вариант {r['id']}")
        for judge in (r["a"], r["b"]):
            if judge["semantic_fail"] or judge["voice_fail"]:
                if judge["ready"] or not judge["evidence"]:
                    raise ValueError(f"Нет обоснования для {r['id']}")
    return cases, rows


def ready(row):
    return row["a"]["ready"] and row["b"]["ready"]


def flags(row, key):
    return row["a"][key] and row["b"][key]


def main():
    cases, rows = load_data()
    print(f"{len(cases)} исходников, {len(rows)} ответов")
    for arm, name in ARMS.items():
        group = [r for r in rows if r["arm"] == arm]
        good = {key for key in cases if all(ready(r) for r in group if r["case"] == key)}
        controls = {key for key, item in cases.items() if item.get("keep")}
        failures = [r for r in group if cases[r["case"]].get("check") and flags(r, "semantic_fail")]
        print(name, "готовы в обоих", len(good), "контроль с отказом", len(controls - good),
              "потери смысла среди защищённых", len(failures), "исходников", len({r["case"] for r in failures}),
              "обрывы", sum(r["stop"] == "length" for r in group),
              "одинаковых повторов", len(group) - len({(r["case"], r["output"]) for r in group}),
              "готовы A/B/оба", sum(r["a"]["ready"] for r in group), sum(r["b"]["ready"] for r in group),
              sum(map(ready, group)), "потеря голоса", sum(flags(r, "voice_fail") for r in group),
              "добавили тире", sum(r["output"].count("—") > cases[r["case"]]["text"].count("—") for r in group))
    print("Расхождения оценщиков", {key: sum(r["a"][key] != r["b"][key] for r in rows)
                                    for key in ("semantic_fail", "voice_fail", "ready")})
    print()
    print("| Исходник | 3.32.3 | Кандидат | Без скилла |")
    print("|---|---|---|---|")
    lookup = {(r["case"], r["arm"], r["repeat"]): r for r in rows}
    for key in cases:
        cells = []
        for arm in ARMS:
            revisions = [lookup[key, arm, i] for i in (1, 2)]
            cells.append(" · ".join(r["id"][-3:] + (" ✓" if ready(r) else " ×") for r in revisions))
        print("| " + " | ".join([key, *cells]) + " |")


if __name__ == "__main__":
    main()
