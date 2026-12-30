"""Best-of-N plain runs against Harness², through the product's own Gateway. See README.md.

python scripts/benchmark/harness_search/bench.py run TRIAL --work DIR [--fake]
python scripts/benchmark/harness_search/bench.py grade TRIAL --work DIR
python scripts/benchmark/harness_search/bench.py report TRIAL --work DIR [--out DIR]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[2]
sys.path.insert(0, str(HERE))
import analysis  # noqa: E402
import h2q  # noqa: E402

RUNNING = ("queued", "running")
SETTLE_SECONDS = 4  # The host stores a run's token total shortly after its status.


# -- the plan ------------------------------------------------------------------


def load_trial(path: str) -> dict[str, Any]:
    """A trial file with every default filled in; it is refused when the frozen tasks are not the pinned ones."""
    file = Path(path) if Path(path).is_file() else HERE / "trials" / f"{path}.json"
    trial = json.loads(file.read_text(encoding="utf-8"))
    pinned = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    sha = hashlib.sha256((HERE / "h2q.py").read_bytes()).hexdigest()
    if sha != pinned["h2q_sha256"]:
        raise SystemExit("h2q.py is not the pinned version; see manifest.json")
    for key in trial["tasks"]:
        if h2q.digest(h2q.task(key)) != pinned["tasks"][key]["digest"]:
            raise SystemExit(f"Task {key} is not the pinned version")
    if trial["set"] == "evaluation" and any(pinned["tasks"][key]["set"] != "evaluation" for key in trial["tasks"]):
        raise SystemExit("An evaluation trial may use evaluation tasks only")
    return trial


def schedule(trial: dict[str, Any]) -> list[dict[str, Any]]:
    """Balanced blocks of one task and one repeat with every arm, in an order drawn from the seed."""
    draw = random.Random(trial["seed"])
    blocks = [{"task": task, "repeat": repeat} for repeat in range(1, trial["repeats"] + 1) for task in draw.sample(trial["tasks"], len(trial["tasks"]))]
    for block in blocks:
        block["arms"] = draw.sample(sorted(trial["arms"]), len(trial["arms"]))
    return blocks


def request_body(trial: dict[str, Any], arm: dict[str, Any], *, thread_id: str, task: str) -> dict[str, Any]:
    body = {"source_thread_id": thread_id, "task": task, "context": trial["context"], **arm["request"]}
    if not arm.get("legacy") and trial.get("limits"):
        limits = dict(trial["limits"])
        if arm.get("best_of") and "experiment_tokens" in limits:
            # Every run and the choice get an equal share, so all of them can happen.
            limits["run_tokens"] = limits["experiment_tokens"] // (arm["best_of"] + 1)
        body["limits"] = limits
    return body


# -- the Gateway of an arm -----------------------------------------------------


class Gateway:
    def __init__(self, trial: dict[str, Any], name: str, work: Path, *, fake: bool) -> None:
        self.trial, self.name, self.fake = trial, name, fake
        self.arm = trial["arms"][name]
        self.root = work / "arms" / name
        self.home = self.root / "home"
        self.port = trial["base_port"] + sorted(trial["arms"]).index(name)
        self.process: subprocess.Popen | None = None

    @property
    def code(self) -> Path:
        return Path(os.path.expandvars(self.arm.get("code") or str(BACKEND)))

    def configure(self) -> Path:
        config = yaml.safe_load((HERE / "gateway.yaml").read_text(encoding="utf-8"))
        config["models"] = [{"name": self.trial["models"][0]["name"], "use": "fake_model:ScriptedModel", "model": "scripted", "locality": "local"}] if self.fake else self.trial["models"]
        for key, value in {**self.trial.get("gateway", {}), **self.arm.get("gateway", {})}.items():
            config[key] = {**config.get(key, {}), **value} if isinstance(value, dict) else value
        if self.arm.get("legacy"):
            known = {"enabled", "max_k", "max_parallel", "editor_model", "rollout_timeout_seconds", "max_experiment_seconds", "rollout_recursion_limit", "session_recursion_limit"}
            config["harness_search"] = {key: value for key, value in config["harness_search"].items() if key in known} | {"max_k": 4}
        config["database"] = {"backend": "sqlite", "sqlite_dir": (self.home / "data").as_posix()}
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / "config.yaml"
        path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False), encoding="utf-8", newline="\n")
        (self.root / "extensions_config.json").write_text('{"mcpServers":{},"skills":{}}', encoding="utf-8")
        return path

    def environment(self, config: Path) -> dict[str, str]:
        keep = {name: value for name, value in os.environ.items() if not name.startswith(("VASSILFLOW_", "ANTHROPIC_", "OPENAI_", "LANGSMITH", "LANGCHAIN"))}
        code = self.code
        paths = [HERE, code, code / "packages/harness", code / "packages/extension-api", code / "packages/core"]
        own = {
            "PYTHONPATH": os.pathsep.join(map(str, paths)),
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "VASSILFLOW_AUTH_DISABLED": "1",
            "VASSILFLOW_HOME": str(self.home),
            "VASSILFLOW_CONFIG_PATH": str(config),
            "VASSILFLOW_EXTENSIONS_CONFIG_PATH": str(self.root / "extensions_config.json"),
            "VASSILFLOW_PROJECT_ROOT": str(self.root),
            "VASSILFLOW_ENV_FILE": "" if self.fake else os.environ.get("H2_BENCH_ENV_FILE", ""),
            "H2_BENCH_ARM": "best_of_n" if self.arm.get("best_of") else "",
            "H2_BENCH_N": str(self.arm.get("best_of") or 4),
        }
        if self.fake or not own["VASSILFLOW_ENV_FILE"]:
            own["VASSILFLOW_ENV_FILE"] = str(self.root / "empty.env")
            Path(own["VASSILFLOW_ENV_FILE"]).touch()
        if not self.fake and "OPENAI_API_KEY" in os.environ:
            own["OPENAI_API_KEY"] = os.environ["OPENAI_API_KEY"]
        return {**keep, **own}

    def start(self) -> None:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", self.port))
        config = self.configure()
        app = "boot:application" if not self.arm.get("legacy") else "app.gateway.app:app"
        command = [sys.executable, "-m", "uvicorn", app, "--host", "127.0.0.1", "--port", str(self.port), "--log-level", "warning"]
        if os.name == "nt":
            command += ["--loop", "asyncio:ProactorEventLoop"]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        with open(self.root / "gateway.log", "ab") as log:
            self.process = subprocess.Popen(command, cwd=self.root, env=self.environment(config), stdout=log, stderr=log, stdin=subprocess.DEVNULL, creationflags=flags)
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise SystemExit(f"The Gateway of arm {self.name} ended with {self.process.returncode}; see {self.root / 'gateway.log'}")
            try:
                if self.call("GET", "/health")[0] == 200:
                    return
            except OSError:
                time.sleep(1)
        raise SystemExit(f"The Gateway of arm {self.name} did not start")

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            self.process.wait(30)

    def call(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method=method, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=60) as reply:
                text, status = reply.read(), reply.status
        except urllib.error.HTTPError as exc:
            text, status = exc.read(), exc.code
        try:
            return status, json.loads(text or b"null")
        except ValueError:
            return status, text.decode("utf-8", "replace")

    # -- what the arm left

    def database(self) -> sqlite3.Connection:
        return sqlite3.connect(f"file:{(self.home / 'data/vassilflow.db').as_posix()}?mode=ro", uri=True)

    def host_usage(self, since: set[str]) -> tuple[dict[str, dict[str, Any]], int]:
        """Every run that the host stored beyond ``since``, whoever started it, and the sum of its tokens."""
        with self.database() as db:
            rows = db.execute("select run_id, status, total_tokens, llm_call_count from runs").fetchall()
        runs = {run: {"status": status, "tokens": tokens or 0, "calls": calls or 0} for run, status, tokens, calls in rows if run not in since}
        return runs, sum(run["tokens"] for run in runs.values())

    def run_ids(self) -> set[str]:
        with self.database() as db:
            return {run for (run,) in db.execute("select run_id from runs")}

    def experiment_dir(self, experiment_id: str) -> Path:
        return next(self.home.rglob(f"{experiment_id}/seed")).parent


# -- one experiment ------------------------------------------------------------


def one(gateway: Gateway, block: dict[str, Any], work: Path, attempt: int) -> dict[str, Any]:
    trial, task = gateway.trial, h2q.task(block["task"])
    before = gateway.run_ids()
    metadata = {}
    if gateway.arm.get("chain"):
        metadata = {"project_id": chain_project(gateway)}
    status, thread = gateway.call("POST", "/api/threads", {"metadata": {}, **metadata})
    if status != 200:
        raise RuntimeError(f"no thread: {status} {thread}")
    folder = gateway.home / "users/default/threads" / thread["thread_id"] / "user-data"
    h2q.lay(task.files, folder)
    started = time.time()
    status, record = gateway.call("POST", "/api/harness-search/experiments", request_body(trial, gateway.arm, thread_id=thread["thread_id"], task=task.prompt))
    if status != 202:
        raise RuntimeError(f"no experiment: {status} {record}")
    experiment_id, step = record["experiment_id"], None
    while record["state"] in RUNNING:
        time.sleep(0.5 if gateway.fake else 5)
        try:
            status, reply = gateway.call("GET", f"/api/harness-search/experiments/{experiment_id}")
        except OSError:
            if gateway.process and gateway.process.poll() is not None:
                raise RuntimeError("the Gateway ended") from None
            continue
        record = reply if status == 200 else record
        now = (record.get("result") or {}).get("step")
        if now != step:
            step = now
            print(f"  {gateway.name} {block['task']}.{block['repeat']} {record['state']} {step} {int(time.time() - started)} s", flush=True)
    time.sleep(0.5 if gateway.fake else SETTLE_SECONDS)
    seconds = round(time.time() - started, 1)
    runs, host_tokens = gateway.host_usage(before)
    row = summarise(gateway.name, block, record, runs, host_tokens, seconds) | {"attempt": attempt}
    raw = work / "raw" / f"{block['task']}-{block['repeat']}-{gateway.name}-{attempt}.json"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    freeze(gateway.experiment_dir(experiment_id), row, work)
    return row


def chain_project(gateway: Gateway) -> str:
    """One project for the whole arm, so that a later task can read the lessons of an earlier one."""
    marker = gateway.root / "project.txt"
    if not marker.exists():
        status, project = gateway.call("POST", "/api/projects", {"name": "chain"})
        if status not in (200, 201):
            raise RuntimeError(f"no project: {status} {project}")
        marker.write_text(project["id"], encoding="utf-8")
    return marker.read_text(encoding="utf-8")


def summarise(arm: str, block: dict[str, Any], record: dict[str, Any], runs: dict[str, dict[str, Any]], host_tokens: int, seconds: float) -> dict[str, Any]:
    """One line without any text of the task or of a reply."""
    result = record.get("result") or {}
    cost, choice = result.get("cost") or {}, result.get("selection") or {}
    rollouts = result.get("rollouts") or {}
    total, ready = cost.get("total") or {}, cost.get("to_result") or {}
    logged = total.get("total_tokens")
    after = sum(run["seconds"] for run in cost.get("runs") or [] if run["role"] == "reflect")
    return {
        "arm": arm,
        "task": block["task"],
        "repeat": block["repeat"],
        "experiment_id": record["experiment_id"],
        "state": record["state"],
        "outcome": result.get("outcome"),
        "chosen": result.get("chosen"),
        "method": choice.get("method"),
        "compared": choice.get("compared"),
        "rollouts": {label: {"status": view.get("status"), "product": view.get("product"), "verified": view.get("verified"), "tokens": view.get("tokens"), "seconds": view.get("seconds")} for label, view in rollouts.items()},
        "kept_base": {label: stage.get("kept_base") for label, stage in (result.get("stages") or {}).items()},
        # The host's own sum over every run in the interval is the one that counts; the ledger must agree.
        "tokens": host_tokens,
        "ledger_tokens": logged,
        "tokens_to_result": host_tokens - (logged - ready["total_tokens"]) if logged is not None else host_tokens,
        "complete": cost.get("complete"),
        "roles": {
            role: {name: own[name] for name in ("runs", "calls", "failed_calls", "total_tokens", "input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "reasoning_tokens", "seconds")}
            for role, own in (cost.get("roles") or {}).items()
        },
        "fallbacks": len(cost.get("fallbacks") or []),
        "runs": len(runs),
        "calls": total.get("calls") if total else sum(run["calls"] for run in runs.values()),
        "seconds": seconds,
        "seconds_to_result": round(seconds - after, 1),
        "error": (record.get("error") or result.get("error") or "")[:200] if not result.get("chosen") else "",
    }


def is_void(row: dict[str, Any]) -> bool:
    """No run of the agent did any work, so the item says nothing about an arm. Decided without a score."""
    return row["chosen"] is None and row["outcome"] in (None, "running", "base_failed") and not any(view["status"] == "success" for view in row["rollouts"].values())


def freeze(experiment: Path, row: dict[str, Any], work: Path) -> None:
    """Copy every result under a name that tells the grader nothing, before anything is graded."""
    row["frozen"] = {}
    for label in row["rollouts"]:
        source = experiment / "results" / label
        blind = hashlib.sha256(f"{row['experiment_id']}|{label}".encode()).hexdigest()[:16]
        target = work / "frozen" / f"{row['task']}-{blind}"
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True)
        else:
            target.mkdir(parents=True, exist_ok=True)
        row["frozen"][label] = {"id": target.name, "sha256": tree_sha(target)}


def tree_sha(folder: Path) -> str:
    total = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        total.update(path.relative_to(folder).as_posix().encode() + b"\0" + path.read_bytes())
    return total.hexdigest()


# -- commands ------------------------------------------------------------------


def revision(code: Path) -> dict[str, Any]:
    """What ran: the commit, and a hash of the package files because the tree may hold uncommitted work."""
    total = hashlib.sha256()
    for part in ("app", "packages/harness/vassilflow"):
        for path in sorted((code / part).rglob("*.py")):
            total.update(path.relative_to(code).as_posix().encode() + path.read_bytes())
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True, check=False).stdout.strip()
    return {"git_head": head, "code_sha256": total.hexdigest()}


def rows_of(work: Path) -> list[dict[str, Any]]:
    path = work / "rows.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def run(trial: dict[str, Any], work: Path, *, fake: bool) -> None:
    if not fake and not trial.get("approved_tokens"):
        raise SystemExit("This trial has no approved budget. Set approved_tokens in the trial file after the owner agreed to it, or use --fake.")
    work.mkdir(parents=True, exist_ok=True)
    stamp = {"trial": trial, "fake": fake, "schedule": schedule(trial), "arms": {name: revision(Path(os.path.expandvars(arm.get("code") or str(BACKEND)))) for name, arm in trial["arms"].items()}, "python": sys.version.split()[0]}
    lock = work / "manifest.json"
    if lock.exists():
        if json.loads(lock.read_text(encoding="utf-8")) != stamp:
            raise SystemExit(f"{work} holds a trial with another plan or other code; use a new folder")
    else:
        lock.write_text(json.dumps(stamp, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
    if (work / "scores.jsonl").exists():
        raise SystemExit("This trial was graded; nothing may be added to it")
    writing = threading.Lock()
    gateways = {name: Gateway(trial, name, work, fake=fake) for name in trial["arms"]}

    def item(name: str, block: dict[str, Any]) -> None:
        tried = [row for row in rows_of(work) if (row["arm"], row["task"], row["repeat"]) == (name, block["task"], block["repeat"])]
        if any(not row["void"] for row in tried) or len(tried) >= 2:
            return
        for attempt in range(len(tried) + 1, 3):
            row = one(gateways[name], block, work, attempt)
            row["void"] = is_void(row)
            with writing, (work / "rows.jsonl").open("a", encoding="utf-8", newline="\n") as file:
                file.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"{name} {block['task']}.{block['repeat']} {row['outcome']} {row['tokens']} tokens {row['seconds']} s{' VOID' if row['void'] else ''}", flush=True)
            if not row["void"]:
                return

    try:
        for gateway in gateways.values():
            gateway.start()
        for block in stamp["schedule"]:
            spent = sum(row["tokens"] for row in rows_of(work))
            blocks = {(row["task"], row["repeat"]) for row in rows_of(work)}
            expected = max(trial["expected_block_tokens"], 1.2 * spent / len(blocks) if blocks else 0)
            finished = {row["arm"] for row in rows_of(work) if (row["task"], row["repeat"]) == (block["task"], block["repeat"])} == set(trial["arms"])
            if not fake and not finished and spent + expected > trial["approved_tokens"]:
                print(f"Stopped before {block['task']}.{block['repeat']}: {spent} tokens spent, a block may take {int(expected)}, approved are {trial['approved_tokens']}")
                break
            with ThreadPoolExecutor(len(gateways)) as pool:
                list(pool.map(lambda name, block=block: item(name, block), block["arms"]))
    finally:
        for gateway in gateways.values():
            gateway.stop()
    print("spent", sum(row["tokens"] for row in rows_of(work)))


def grade(trial: dict[str, Any], work: Path) -> None:
    """Score the frozen files. The grader gets a task and a folder, and no arm, label or cost."""
    target = work / "scores.jsonl"
    if target.exists():
        raise SystemExit("Already graded")
    frozen = {entry["id"]: entry["sha256"] for row in rows_of(work) for entry in row["frozen"].values()}
    order = sorted(frozen)
    random.Random(trial["seed"]).shuffle(order)
    lines = []
    for name in order:
        folder = work / "frozen" / name
        if tree_sha(folder) != frozen[name]:
            raise SystemExit(f"{name} changed after it was frozen")
        card = h2q.task(name.rsplit("-", 1)[0]).score(folder)
        lines.append(json.dumps({"id": name, "score": card.score, "lost": card.lost()}, ensure_ascii=False))
    target.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"graded {len(lines)} results")


def report(trial: dict[str, Any], work: Path, out: Path | None) -> None:
    scores = {line["id"]: line for line in map(json.loads, (work / "scores.jsonl").read_text(encoding="utf-8").splitlines())}
    data = analysis.collect(trial, rows_of(work), scores)
    target = out or work / "report"
    target.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((work / "manifest.json").read_text(encoding="utf-8"))
    # Code of an arm may lie in a private folder; only its hash is published.
    for arm in manifest["trial"]["arms"].values():
        arm.pop("code", None)
    analysis.write(target, data, manifest)
    print((target / "report.md").read_text(encoding="utf-8"))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("run", "grade", "report"))
    parser.add_argument("trial", help="Name of a file in trials/, or a path")
    parser.add_argument("--work", required=True, type=Path, help="Folder outside the repository for homes, records and outputs; keep its path short on Windows")
    parser.add_argument("--fake", action="store_true", help="Use the scripted model: no network and no cost")
    parser.add_argument("--out", type=Path, help="report: where the publishable files go")
    args = parser.parse_args()
    trial = load_trial(args.trial)
    if not re.fullmatch(r"[a-z0-9-]+", trial["name"]):
        raise SystemExit("A trial's name uses lowercase letters, digits and dashes")
    work = args.work.resolve() / (trial["name"] + ("-fake" if args.fake else ""))
    if args.command == "run":
        run(trial, work, fake=args.fake)
    elif args.command == "grade":
        grade(trial, work)
    else:
        report(trial, work, args.out)


if __name__ == "__main__":
    main()
