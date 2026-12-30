"""Numbers and tables of a graded trial. Every rule here is fixed in criterion.md before a run."""

from __future__ import annotations

import csv
import json
import math
import random
import statistics as st
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any

MIN_GAIN, ALPHA = 5.0, 0.05
TIE = 1.0  # points between two task means that count as a draw
DRAWS = 10_000

Pairs = dict[str, tuple[list[float], list[float]]]


def permutation(pairs: Pairs) -> tuple[float, float, float]:
    """Mean over tasks of (first - second), and the chance of one this high and this low if the arm made no difference.

    Exact: all ways to exchange the two arms among the results of one task,
    for all tasks together, by convolution of the tasks' distributions.
    """
    total: Counter[int] = Counter({0: 1})
    observed = 0
    for first, second in pairs.values():
        pool, n = first + second, len(first)
        whole, own = sum(pool), Counter()
        for picked in combinations(range(len(pool)), n):
            part = sum(pool[i] for i in picked)
            own[round(1e6 * (part / n - (whole - part) / (len(pool) - n)))] += 1
        observed += round(1e6 * (st.mean(first) - st.mean(second)))
        mixed: Counter[int] = Counter()
        for a, ways in total.items():
            for b, more in own.items():
                mixed[a + b] += ways * more
        total = mixed
    count, slack = sum(total.values()), 10 * len(pairs)
    up = sum(ways for value, ways in total.items() if value >= observed - slack)
    down = sum(ways for value, ways in total.items() if value <= observed + slack)
    return observed / 1e6 / len(pairs), up / count, down / count


def interval(pairs: Pairs, seed: int) -> tuple[float, float]:
    """95 % bootstrap interval of the mean difference: tasks are drawn first, then results within a task."""
    draw, tasks = random.Random(seed), list(pairs)
    means = []
    for _ in range(DRAWS):
        picked = draw.choices(tasks, k=len(tasks))
        means.append(st.mean(st.mean(draw.choices(pairs[t][0], k=len(pairs[t][0]))) - st.mean(draw.choices(pairs[t][1], k=len(pairs[t][1]))) for t in picked))
    means.sort()
    return means[int(0.025 * DRAWS)], means[int(0.975 * DRAWS) - 1]


def decide(pairs: Pairs, seed: int = 1) -> dict[str, Any]:
    difference, up, down = permutation(pairs)
    word = "better" if difference >= MIN_GAIN and up <= ALPHA else "worse" if difference <= -MIN_GAIN and down <= ALPHA else "no difference shown"
    by_task = {task: st.mean(first) - st.mean(second) for task, (first, second) in pairs.items()}
    low, high = interval(pairs, seed)
    return {
        "difference": round(difference, 2),
        "interval_95": [round(low, 2), round(high, 2)],
        "p_better": round(up, 4),
        "p_worse": round(down, 4),
        "win": sum(value > TIE for value in by_task.values()),
        "tie": sum(abs(value) <= TIE for value in by_task.values()),
        "loss": sum(value < -TIE for value in by_task.values()),
        "by_task": {task: round(value, 1) for task, value in by_task.items()},
        "decision": word,
    }


def quantile(values: list[float], share: float) -> float:
    """Nearest rank."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def collect(trial: dict[str, Any], rows: list[dict[str, Any]], scores: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Scores joined to the rows again, whole blocks only, and the numbers per arm and per comparison."""
    arms = sorted(trial["arms"])
    counted = {(row["arm"], row["task"], row["repeat"]): row for row in rows if not row["void"]}
    blocks = sorted({(task, repeat) for _, task, repeat in counted})
    whole = [block for block in blocks if all((arm, *block) in counted for arm in arms)]
    lines = []
    for block in whole:
        for arm in arms:
            row = counted[(arm, *block)]
            own = {label: scores[entry["id"]]["score"] for label, entry in row["frozen"].items()}
            base = [score for label, score in own.items() if label.startswith("base")]
            delivered = row["chosen"] is not None
            lines.append(
                {
                    **{key: row[key] for key in ("arm", "task", "repeat", "outcome", "method", "compared", "runs", "calls", "tokens", "ledger_tokens", "tokens_to_result", "seconds", "seconds_to_result", "complete", "fallbacks")},
                    # Nothing offered is worth nothing to the user, whatever lies in the copies.
                    "score": own[row["chosen"]] if delivered else 0.0,
                    "delivered": delivered,
                    "passed": delivered and own[row["chosen"]] >= trial["pass_score"],
                    "lost": scores[row["frozen"][row["chosen"]]["id"]]["lost"] if delivered else [],
                    "chosen_kind": "base" if delivered and row["chosen"].startswith("base") else "edited" if delivered else None,
                    "base_mean": round(st.mean(base), 2) if base else None,
                    "best_of_all_runs": max(own.values(), default=0.0),
                    "roles": row["roles"],
                }
            )
    summary = {arm: _arm([line for line in lines if line["arm"] == arm], trial) for arm in arms}
    comparisons = {}
    for first, second in trial["comparisons"]:
        pairs = {task: tuple([line["score"] for line in lines if line["arm"] == arm and line["task"] == task] for arm in (first, second)) for task in trial["tasks"]}
        pairs = {task: pair for task, pair in pairs.items() if pair[0]}
        if pairs:
            comparisons[f"{first}-{second}"] = decide(pairs, trial["seed"]) | {"token_ratio": _ratio(summary, first, second, "tokens"), "token_ratio_to_result": _ratio(summary, first, second, "tokens_to_result")}
    void = [row for row in rows if row["void"]]
    return {
        "lines": lines,
        "arms": summary,
        "comparisons": comparisons,
        "planned_blocks": len(trial["tasks"]) * trial["repeats"],
        "whole_blocks": len(whole),
        "left_out": sorted(set(blocks) - set(whole)),
        "void": [{key: row[key] for key in ("arm", "task", "repeat", "attempt", "tokens", "error")} for row in void],
        "all_tokens": sum(row["tokens"] for row in rows),
    }


def _ratio(summary: dict[str, Any], first: str, second: str, key: str) -> float | None:
    return round(summary[first][key] / summary[second][key], 3) if summary[second].get(key) else None


def _arm(lines: list[dict[str, Any]], trial: dict[str, Any]) -> dict[str, Any]:
    if not lines:
        return {"results": 0}
    n, passed = len(lines), sum(line["passed"] for line in lines)
    whole = sum(line["tokens"] for line in lines)
    price = trial.get("price_per_million")
    roles = {
        role: {name: sum((line["roles"].get(role) or {}).get(name) or 0 for line in lines) / n for name in ("runs", "calls", "total_tokens", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")}
        for role in sorted({role for line in lines for role in line["roles"]})
    }
    cost = None
    if price and roles and all(line["complete"] for line in lines):
        plain = {role: own["input_tokens"] - own["cache_read_tokens"] - own["cache_write_tokens"] for role, own in roles.items()}
        cost = sum(plain[role] * price["input"] + sum(own[f"{kind}_tokens"] * price[kind] for kind in ("cache_read", "cache_write", "output")) for role, own in roles.items()) / 1e6
    return {
        "results": n,
        "score": round(st.mean(st.mean(line["score"] for line in lines if line["task"] == task) for task in {line["task"] for line in lines}), 2),
        "delivered_rate": sum(line["delivered"] for line in lines) / n,
        "pass_rate": passed / n,
        "tokens": whole / n,
        "tokens_to_result": sum(line["tokens_to_result"] for line in lines) / n,
        "tokens_per_pass": whole / passed if passed else None,
        "calls": sum(line["calls"] or 0 for line in lines) / n,
        "runs": sum(line["runs"] for line in lines) / n,
        "seconds_median": st.median(line["seconds_to_result"] for line in lines),
        "seconds_p95": quantile([line["seconds_to_result"] for line in lines], 0.95),
        "cost_usd": round(cost, 4) if cost is not None else None,
        "roles": roles,
        "methods": dict(Counter(str(line["method"]) for line in lines)),
        "chosen": dict(Counter(str(line["chosen_kind"]) for line in lines)),
        "base_mean": round(st.mean(line["base_mean"] for line in lines if line["base_mean"] is not None), 2) if any(line["base_mean"] is not None for line in lines) else None,
        "best_of_all_runs": round(st.mean(line["best_of_all_runs"] for line in lines), 2),
        "ledger_differs": sum(line["ledger_tokens"] is not None and line["ledger_tokens"] != line["tokens"] for line in lines),
        "incomplete": sum(line["complete"] is False for line in lines),
        "fallbacks": sum(line["fallbacks"] for line in lines),
    }


# -- the report, in Vietnamese for its reader -----------------------------------

WORDS = {"better": "tốt hơn", "worse": "kém hơn", "no difference shown": "chưa thấy khác biệt"}


def number(value: float | None, digits: int = 0) -> str:
    if value is None:
        return "không có số liệu"
    return f"{value:,.{digits}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def percent(value: float | None) -> str:
    return "không có số liệu" if value is None else f"{number(100 * value)}%"


def markdown(data: dict[str, Any], manifest: dict[str, Any]) -> str:
    trial, arms = manifest["trial"], data["arms"]
    first = trial["comparisons"][0][1] if trial["comparisons"] else sorted(arms)[0]
    out = [f"# {trial['title']}", ""]
    if manifest["fake"]:
        out += ["**Lượt chạy khô với model kịch bản. Điểm và token ở đây không nói gì về chất lượng thật.**", ""]
    out += [
        f"Model `{trial['models'][0]['name']}`, mức suy luận `{trial['context'].get('reasoning_effort', 'mặc định')}`. {len(trial['tasks'])} bài, "
        f"{data['whole_blocks']}/{data['planned_blocks']} khối đủ mọi nhánh, seed {trial['seed']}. Tổng token đã dùng: {number(data['all_tokens'])}.",
        "",
        "| Nhánh | " + " | ".join(arms) + " |",
        "| --- |" + " ---: |" * len(arms),
    ]

    def row(name: str, show: Any) -> None:
        out.append(f"| {name} | " + " | ".join(show(arm) if arms[arm]["results"] else "chưa có" for arm in arms) + " |")

    def against(arm: str, key: str, digits: int) -> str:
        entry = data["comparisons"].get(f"{arm}-{first}")
        return "mốc" if arm == first else "không so" if entry is None else number(entry[key], digits)

    row("Mô tả", lambda arm: trial["arms"][arm]["title"])
    row("Số kết quả", lambda arm: str(arms[arm]["results"]))
    row("Điểm trung bình", lambda arm: number(arms[arm]["score"], 2))
    row(f"Chênh so với {first}", lambda arm: against(arm, "difference", 2))
    games = {arm: "{win}, {tie}, {loss}".format(**entry) for arm in arms if (entry := data["comparisons"].get(f"{arm}-{first}"))}
    row("Thắng, hòa, thua theo bài", lambda arm: "mốc" if arm == first else games.get(arm, "không so"))
    row("Tỷ lệ có sản phẩm hợp lệ", lambda arm: percent(arms[arm]["delivered_rate"]))
    row(f"Tỷ lệ đạt từ {trial['pass_score']} điểm", lambda arm: percent(arms[arm]["pass_rate"]))
    row("Token đến khi có sản phẩm", lambda arm: number(arms[arm]["tokens_to_result"]))
    row("Token toàn vòng", lambda arm: number(arms[arm]["tokens"]))
    row(f"Tỷ lệ token so với {first}", lambda arm: against(arm, "token_ratio", 2))
    row("Token cho mỗi kết quả đạt", lambda arm: number(arms[arm]["tokens_per_pass"]) if arms[arm]["tokens_per_pass"] else "không có kết quả đạt")
    row("Lượt gọi model", lambda arm: number(arms[arm]["calls"], 1))
    row("Thời gian trung vị, giây", lambda arm: number(arms[arm]["seconds_median"]))
    row("Thời gian p95, giây", lambda arm: number(arms[arm]["seconds_p95"]))
    row("Chi phí USD", lambda arm: number(arms[arm]["cost_usd"], 3))
    row("Điểm trung bình các lượt gốc", lambda arm: number(arms[arm]["base_mean"], 2))
    row("Lượt tốt nhất biết sau khi chấm (giới hạn lý thuyết)", lambda arm: number(arms[arm]["best_of_all_runs"], 2))
    out += ["", "## So sánh từng cặp", "", "| Cặp | Chênh điểm | Khoảng 95% | p tốt hơn | p kém hơn | Kết luận theo quy tắc | Tỷ lệ token |", "| --- | ---: | --- | ---: | ---: | --- | ---: |"]
    for name, entry in data["comparisons"].items():
        low, high = entry["interval_95"]
        out.append(f"| {name} | {number(entry['difference'], 2)} | {number(low, 1)} đến {number(high, 1)} | {number(entry['p_better'], 4)} | {number(entry['p_worse'], 4)} | {WORDS[entry['decision']]} | {number(entry['token_ratio'], 2)} |")
    out += [
        "",
        f"Quy tắc: chênh từ {number(MIN_GAIN)} điểm và p không quá {number(ALPHA, 2)}. “Chưa thấy khác biệt” không chứng minh hai bên bằng nhau.",
        "",
        "## Điểm từng bài",
        "",
        "| Bài | " + " | ".join(arms) + " |",
        "| --- |" + " --- |" * len(arms),
    ]
    for task in trial["tasks"]:
        out.append(
            f"| {task} | " + " | ".join("; ".join(number(line["score"], 1) + ("" if line["delivered"] else " (không giao)") for line in data["lines"] if line["arm"] == arm and line["task"] == task) or "chưa có" for arm in arms) + " |"
        )
    out += ["", "## Token theo vai trò, trung bình một yêu cầu", "", "| Nhánh | Vai trò | Phiên | Lượt gọi | Token | Đọc từ bộ nhớ đệm |", "| --- | --- | ---: | ---: | ---: | ---: |"]
    for arm, own in arms.items():
        for role, use in (own.get("roles") or {}).items():
            out.append(f"| {arm} | {role} | {number(use['runs'], 1)} | {number(use['calls'], 1)} | {number(use['total_tokens'])} | {number(use['cache_read_tokens'])} |")
    out += ["", "## Độ tin cậy của số liệu", ""]
    for arm, own in arms.items():
        if own["results"]:
            out.append(
                f"- {arm}: cách chọn {own['methods']}, nguồn được chọn {own['chosen']}; {own['ledger_differs']} kết quả có sổ token lệch với máy chủ, {own['incomplete']} thiếu số liệu, {own['fallbacks']} lần đổi model hoặc mức suy luận."
            )
    out.append(f"- Lượt hỏng do hạ tầng, đã chạy lại theo quy tắc: {len(data['void'])}. Khối thiếu nhánh nên không tính: {len(data['left_out'])}.")
    return "\n".join(out) + "\n"


def write(target: Path, data: dict[str, Any], manifest: dict[str, Any]) -> None:
    """The publishable files: no text of a task, a reply or a harness."""
    fields = [key for key in data["lines"][0] if key not in ("roles", "lost")] if data["lines"] else []
    with (target / "results.csv").open("w", encoding="utf-8", newline="") as file:
        table = csv.DictWriter(file, fields, extrasaction="ignore", lineterminator="\n")
        table.writeheader()
        table.writerows(data["lines"])
    with (target / "roles.csv").open("w", encoding="utf-8", newline="") as file:
        names = ("runs", "calls", "failed_calls", "total_tokens", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "reasoning_tokens", "seconds")
        table = csv.writer(file, lineterminator="\n")
        table.writerow(("arm", "task", "repeat", "role", *names))
        table.writerows([line["arm"], line["task"], line["repeat"], role, *(own[name] for name in names)] for line in data["lines"] for role, own in line["roles"].items())
    (target / "summary.json").write_text(json.dumps({key: value for key, value in data.items() if key != "lines"}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    (target / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    (target / "report.md").write_text(markdown(data, manifest), encoding="utf-8", newline="\n")
