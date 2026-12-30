"""Single-use offline Python test execution. Never run project commands on the host."""

import json
import logging
import os
import re
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from vassilflow.sandbox.env_policy import build_sandbox_env
from vassilflow.sandbox.sandbox import CommandOutput

logger = logging.getLogger(__name__)

_IMAGE = re.compile(r"sha256:[0-9a-f]{64}")
_MAX_OUTPUT = 64 * 1024
# A report also names every test, for the host to compare two states of a project.
_MAX_REPORT = 1024 * 1024
_MAX_TESTS, _MAX_NAME, _MAX_ERROR = 5000, 300, 1500
_TIMEOUT = 90
# Board steps that run in parallel test at the same time. Queue briefly instead
# of telling an agent that its tests could not run.
_SLOT_WAIT = 60
_SLOTS = threading.BoundedSemaphore(2)

# Only the harness produces the ZIP. The interpreter first imports stdlib
# modules in isolated mode, then starts pytest inside the disposable copy.
_UNPACK = """
import io, os, sys, zipfile
with zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as archive:
    archive.extractall('/tmp/project')
os.chdir('/tmp/project')
"""
_PYTEST = _UNPACK + "os.execv(sys.executable, [sys.executable, '-B', '-m', 'pytest', '-q', '--tb=short', '-p', 'no:cacheprovider'])\n"
_REPORT_MARK = "vassilflow-test-report:"
_RECORD = f"""
import json, sys
import pytest
class Recorder:
    def __init__(self):
        self.outcomes, self.errors = {{}}, {{}}
    def keep(self, report):
        name = report.nodeid or '(collection)'
        if self.outcomes.get(name) != 'failed':
            self.outcomes[name] = report.outcome
            if report.failed:
                self.errors[name] = report.longreprtext[-{_MAX_ERROR}:]
    def pytest_collectreport(self, report):
        if report.failed:
            self.keep(report)
    def pytest_runtest_logreport(self, report):
        if report.when == 'call' or not report.passed:
            self.keep(report)
recorder = Recorder()
code = pytest.main(['-q', '--tb=short', '-p', 'no:cacheprovider', '--continue-on-collection-errors'], plugins=[recorder])
sys.stdout.write('\\n{_REPORT_MARK}' + json.dumps([recorder.outcomes, recorder.errors]) + '\\n')
sys.stdout.flush()
sys.exit(int(code))
"""
_SCRIPT_MARK = "vassilflow-script-output:"
# Agents write absolute virtual paths into scripts, so those lead to the copy too.
_SCRIPT = f"""
import json, pathlib, subprocess, sys
script, args = json.loads(ARGUMENTS)
for source in pathlib.Path('/tmp/project').rglob('*.py'):
    data = source.read_bytes()
    if b'/mnt/user-data/' in data:
        source.write_bytes(data.replace(b'/mnt/user-data/', b'/tmp/project/'))
done = subprocess.run([sys.executable, '-B', script, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
text = [part.decode('utf-8', 'replace') for part in (done.stdout, done.stderr[-20000:])]
sys.stdout.write('{_SCRIPT_MARK}' + json.dumps(text))
sys.stdout.flush()
sys.exit(done.returncode if 0 <= done.returncode < 125 else 1)
"""
_PYTEST_REPORT = _UNPACK + f"os.execv(sys.executable, [sys.executable, '-B', '-c', {_RECORD!r}])\n"


@dataclass(frozen=True)
class TestReport:
    """One pytest run: how each test ended (``passed``, ``failed``, ``skipped``) and why the failed ones did."""

    __test__ = False

    exit_code: int
    output: str
    outcomes: dict[str, str] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class ScriptResult:
    """What one script printed, and how it ended."""

    exit_code: int
    stdout: str
    stderr: str


def _docker() -> list[str]:
    # Project data must never go to a remote Docker context.
    endpoint = "npipe:////./pipe/docker_engine" if os.name == "nt" else "unix:///var/run/docker.sock"
    return ["docker", "--host", endpoint]


def _command(image: str, cidfile: Path, *, service: bool = False, script: str = _PYTEST, limit: int = _TIMEOUT) -> list[str]:
    if not _IMAGE.fullmatch(image):
        raise ValueError("Expected a local image ID")
    base = [
        *_docker(),
        "run",
        "--pull=never",
        "--rm",
        "--detach" if service else "--interactive",
        "--cidfile",
        str(cidfile),
        "--label",
        "vassilflow.project-service=1" if service else "vassilflow.project-tests=1",
        "--network=none",
        "--read-only",
        "--user=65534:65534",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=64",
        "--cpus=1",
        "--memory=512m",
        "--memory-swap=512m",
        "--ulimit",
        "nofile=256:256",
        "--log-driver=none",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,noexec,size=128m,mode=1777",
        "--workdir=/tmp",
        "--no-healthcheck",
        "--env",
        "HOME=/tmp",
        "--env",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
        "--entrypoint=/usr/bin/timeout",
        image,
        "-s",
        "KILL",
    ]
    if service:
        return base
    return [
        *base,
        str(limit),
        "/usr/local/bin/python",
        "-I",
        "-c",
        script,
    ]


def _stop(cidfile: Path, env: dict[str, str]) -> None:
    # Only a private, per-invocation file created by the local Docker CLI
    # can identify a container to remove. Never match on a shared name.
    if cidfile.is_file():
        cid = cidfile.read_text(encoding="ascii").strip()
        if re.fullmatch(r"[0-9a-f]{64}", cid):
            subprocess.run([*_docker(), "rm", "-f", "-v", cid], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False)


def _end(process: subprocess.Popen, cidfile: Path, env: dict[str, str]) -> None:
    """Stop a run that nobody waits for any more and remove its container.

    On a busy machine Docker can take longer than this waits. That must not
    replace what the run said, and the container ends itself at its limit.
    """
    if process.poll() is None:
        process.kill()
    for step in (lambda: process.wait(timeout=5), lambda: _stop(cidfile, env)):
        try:
            step()
        except (OSError, subprocess.SubprocessError) as error:
            logger.warning("Docker did not remove a project's container in time: %s", type(error).__name__)


class CapacityError(TimeoutError):
    """All containers of this process stayed busy. That says nothing about the code that waited for one."""


def _in_slot[T](cancelled: threading.Event, run: Callable[[], T]) -> T:
    deadline = time.monotonic() + _SLOT_WAIT
    while not _SLOTS.acquire(timeout=0.2):
        if cancelled.is_set():
            raise InterruptedError
        if time.monotonic() >= deadline:
            raise CapacityError("Project test capacity exhausted")
    try:
        return run()
    finally:
        _SLOTS.release()


def run_pytest(image: str, snapshot: bytes, cancelled: threading.Event) -> CommandOutput:
    """Bound host buffers even when a test writes unbounded output."""
    return _in_slot(cancelled, lambda: _execute(image, snapshot, cancelled))


def run_test_report(image: str, snapshot: bytes, cancelled: threading.Event) -> TestReport:
    """Run pytest like ``run_pytest`` and also say how each test ended.

    Raises TimeoutError when the container was killed at its limit, and
    RuntimeError when the tests ended the interpreter before it could report.
    """
    result = _in_slot(cancelled, lambda: _execute(image, snapshot, cancelled, _PYTEST_REPORT, _MAX_REPORT))
    output, mark, found = result.rpartition(f"\n{_REPORT_MARK}")
    if not mark:
        raise TimeoutError if result.exit_code == 137 else RuntimeError("The test run ended without a report")
    # The report comes out of the process that ran an agent's code.
    try:
        outcomes, errors = json.loads(found.split("\n", 1)[0])
        outcomes = {str(name)[:_MAX_NAME]: str(outcome) for name, outcome in list(outcomes.items())[:_MAX_TESTS]}
        errors = {str(name)[:_MAX_NAME]: str(error)[-_MAX_ERROR:] for name, error in list(errors.items())[:_MAX_TESTS]}
    except (AttributeError, TypeError, ValueError, RecursionError) as error:
        raise RuntimeError("The test run ended without a readable report") from error
    return TestReport(result.exit_code, output, outcomes, errors)


def run_script(image: str, snapshot: bytes, cancelled: threading.Event, script: str, args: list[str]) -> ScriptResult:
    """Run one Python file of the snapshot. Its copy of the files is thrown away.

    Raises TimeoutError when the container was killed at its limit, and
    OverflowError when the script printed more than the host keeps.
    """
    code = _UNPACK + _SCRIPT.replace("ARGUMENTS", repr(json.dumps([script, args])))
    result = _in_slot(cancelled, lambda: _execute(image, snapshot, cancelled, code, _MAX_REPORT))
    # What the script printed comes after the mark, inside the JSON.
    _, mark, found = result.partition(_SCRIPT_MARK)
    if not mark:
        raise TimeoutError if result.exit_code == 137 else RuntimeError("The script ended without a report")
    try:
        stdout, stderr = json.loads(found)
    except ValueError as error:
        raise RuntimeError("The script ended without a readable report") from error
    return ScriptResult(result.exit_code, str(stdout), str(stderr))


def _docker_env() -> dict[str, str]:
    return {k: v for k, v in build_sandbox_env().items() if k.upper() in {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PROGRAMDATA"}}


def _execute(image: str, snapshot: bytes, cancelled: threading.Event, script: str = _PYTEST, limit: int = _MAX_OUTPUT) -> CommandOutput:
    env = _docker_env()
    with tempfile.TemporaryDirectory(prefix="vf-pytest-") as directory, tempfile.TemporaryFile() as source:
        cidfile = Path(directory) / "container.id"
        source.write(snapshot)
        source.seek(0)
        if cancelled.is_set():
            raise InterruptedError
        with (
            subprocess.Popen(_command(image, cidfile, script=script), env=env, stdin=source, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process,
            ThreadPoolExecutor(max_workers=1) as reader,
        ):
            assert process.stdout is not None
            deadline = time.monotonic() + _TIMEOUT + 15
            try:
                output = reader.submit(process.stdout.read, limit + 1)
                while process.poll() is None:
                    if cancelled.wait(0.1):
                        raise InterruptedError
                    if time.monotonic() >= deadline:
                        raise TimeoutError
                    if output.done() and len(output.result()) > limit:
                        raise OverflowError
                data = output.result(timeout=5)
                if len(data) > limit:
                    raise OverflowError
                if process.returncode in (125, 126, 127) or not cidfile.exists():
                    # Docker diagnostics can include host paths. Never return them.
                    raise RuntimeError("Isolated test environment unavailable")
                return CommandOutput(data.decode("utf-8", "replace"), process.returncode)
            except BaseException:
                _end(process, cidfile, env)
                raise
