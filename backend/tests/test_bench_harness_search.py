"""Offline tests of scripts/benchmark/harness_search: tasks, plan, accounting and decision rule."""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.benchmark
HERE = Path(__file__).resolve().parents[1] / "scripts/benchmark/harness_search"


@pytest.fixture(scope="module")
def modules():
    sys.path.insert(0, str(HERE))
    names = ("h2q", "analysis", "bench")
    try:
        yield {name: importlib.import_module(name) for name in names}
    finally:
        sys.path.remove(str(HERE))
        for name in names:
            sys.modules.pop(name, None)


def test_the_grader_takes_right_answers_and_refuses_wrong_missing_and_untouched_ones(modules, tmp_path):
    h2q = modules["h2q"]
    for number, key in enumerate(h2q.BUILD):
        task = h2q.task(key)

        def score(name, *layers, task=task, number=number):
            folder = tmp_path / f"{number}-{name}"
            folder.mkdir()
            for files in layers:
                h2q.lay(files, folder)
            return task.score(folder).score

        assert score("right", task.files, task.reference) == 100, key
        assert score("missing") == 0 and score("untouched", task.files) <= 30, key
        for name, (files, (low, high)) in task.mistakes.items():
            assert low <= score(name.replace(" ", "-"), task.files, files) <= high, (key, name)


def test_every_trial_is_pinned_balanced_and_waits_for_a_budget(modules, monkeypatch, tmp_path):
    bench = modules["bench"]
    for path in sorted((HERE / "trials").glob("*.json")):
        trial = bench.load_trial(path.stem)
        blocks = bench.schedule(trial)
        assert blocks == bench.schedule(trial) and len(blocks) == len(trial["tasks"]) * trial["repeats"]
        assert all(sorted(block["arms"]) == sorted(trial["arms"]) for block in blocks)
        assert "sk-" not in path.read_text(encoding="utf-8") and all(model["api_key"].startswith("$") for model in trial["models"])
        if not trial["approved_tokens"]:
            with pytest.raises(SystemExit, match="no approved budget"):
                bench.run(trial, tmp_path / "work", fake=False)
    trial["limits"] = {"experiment_tokens": 500_000}
    best = {"best_of": 4, "request": {"k": 1}}
    assert bench.request_body(trial, best, thread_id="t", task="x")["limits"] == {"experiment_tokens": 500_000, "run_tokens": 100_000}
    assert "run_tokens" not in bench.request_body(trial, {"request": {}}, thread_id="t", task="x")["limits"]
    # Tuning on the tasks that decide is refused.
    mixed = tmp_path / "mixed.json"
    mixed.write_text(json.dumps({**trial, "set": "evaluation", "tasks": ["audit", "recon"]}), encoding="utf-8")
    with pytest.raises(SystemExit, match="evaluation tasks only"):
        bench.load_trial(str(mixed))


def test_the_decision_needs_both_a_gain_and_evidence(modules):
    decide = modules["analysis"].decide
    five = "abcde"
    better = decide({t: ([60.0], [50.0]) for t in five})
    assert (better["difference"], better["p_better"], better["p_worse"], better["decision"]) == (10.0, 0.0312, 1.0, "better") and better["win"] == 5
    assert decide({t: ([50.0], [60.0]) for t in five})["decision"] == "worse"
    assert decide({t: ([54.0], [50.0]) for t in five})["decision"] == "no difference shown"
    assert decide({**{t: ([60.0], [50.0]) for t in "abcd"}, "e": ([49.0], [50.0])})["p_better"] == 0.0625
    repeated = decide({t: ([60.0, 62.0, 61.0], [50.0, 51.0, 49.0]) for t in five})
    assert repeated["p_better"] == round(1 / 20**5, 4) and repeated["interval_95"][0] > 5


def test_a_result_that_was_not_offered_scores_nothing_and_every_token_counts(modules):
    analysis = modules["analysis"]
    trial = {"arms": {"A": {"title": "a"}, "B": {"title": "b"}}, "tasks": ["x"], "repeats": 2, "seed": 1, "pass_score": 80, "comparisons": [["B", "A"]], "price_per_million": {"input": 1, "cache_read": 0.1, "cache_write": 1.25, "output": 5}}
    use = {"runs": 1, "calls": 2, "failed_calls": 0, "total_tokens": 1_100, "input_tokens": 1_000, "output_tokens": 100, "cache_read_tokens": 400, "cache_write_tokens": 100, "reasoning_tokens": 0, "seconds": 1}

    def row(arm, repeat, chosen, *, void=False, tokens=1_100):
        frozen = {"base1": {"id": "x-good", "sha256": ""}, "agg1": {"id": "x-poor", "sha256": ""}}
        own = {"outcome": "completed" if chosen else "no_result", "method": "selector", "compared": True, "runs": 1, "calls": 2, "error": ""}
        return {
            "arm": arm,
            "task": "x",
            "repeat": repeat,
            "attempt": 1,
            "void": void,
            "chosen": chosen,
            "frozen": frozen,
            "tokens": tokens,
            "ledger_tokens": 1_100,
            "tokens_to_result": tokens,
            "seconds": 9,
            "seconds_to_result": 8,
            "complete": True,
            "fallbacks": 0,
            "roles": {"executor": use},
            **own,
        }

    scores = {"x-good": {"score": 90.0, "lost": []}, "x-poor": {"score": 40.0, "lost": ["y"]}}
    rows = [row("A", 1, "base1"), row("B", 1, None), row("B", 2, None, void=True, tokens=70), row("A", 2, "agg1")]
    data = analysis.collect(trial, rows, scores)
    # Repeat 2 has no counted result of B, so A's is left out too, and all tokens stay on the bill.
    assert data["whole_blocks"] == 1 and data["left_out"] == [("x", 2)] and data["all_tokens"] == 3_370 and data["void"][0]["tokens"] == 70
    a, b = data["arms"]["A"], data["arms"]["B"]
    assert (a["score"], a["pass_rate"], b["score"], b["delivered_rate"], b["tokens_per_pass"], b["best_of_all_runs"]) == (90, 1, 0, 0, None, 90)
    # 500 plain, 400 from the cache, 100 written to it and 100 out.
    assert a["cost_usd"] == round((500 + 40 + 125 + 500) / 1e6, 4)
    assert data["comparisons"]["B-A"]["difference"] == -90
