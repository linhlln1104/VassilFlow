"""Single-use offline Python test execution. Never run project commands on the host."""

import os
import re
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from vassilflow.sandbox.env_policy import build_sandbox_env
from vassilflow.sandbox.sandbox import CommandOutput

_IMAGE = re.compile(r"sha256:[0-9a-f]{64}")
_MAX_OUTPUT = 64 * 1024
_TIMEOUT = 90
# Board steps that run in parallel test at the same time. Queue briefly instead
# of telling an agent that its tests could not run.
_SLOT_WAIT = 60
_SLOTS = threading.BoundedSemaphore(2)

# Only the harness produces the ZIP. The interpreter first imports stdlib
# modules in isolated mode, then starts pytest inside the disposable copy.
_PYTEST = """
import io, os, sys, zipfile
with zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as archive:
    archive.extractall('/tmp/project')
os.chdir('/tmp/project')
os.execv(sys.executable, [sys.executable, '-B', '-m', 'pytest', '-q', '--tb=short', '-p', 'no:cacheprovider'])
"""


def _docker() -> list[str]:
    # Project data must never go to a remote Docker context.
    endpoint = "npipe:////./pipe/docker_engine" if os.name == "nt" else "unix:///var/run/docker.sock"
    return ["docker", "--host", endpoint]


def _command(image: str, cidfile: Path, *, service: bool = False) -> list[str]:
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
        str(_TIMEOUT),
        "/usr/local/bin/python",
        "-I",
        "-c",
        _PYTEST,
    ]


def _stop(cidfile: Path, env: dict[str, str]) -> None:
    # Only a private, per-invocation file created by the local Docker CLI
    # can identify a container to remove. Never match on a shared name.
    if cidfile.is_file():
        cid = cidfile.read_text(encoding="ascii").strip()
        if re.fullmatch(r"[0-9a-f]{64}", cid):
            subprocess.run([*_docker(), "rm", "-f", "-v", cid], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False)


def run_pytest(image: str, snapshot: bytes, cancelled: threading.Event) -> CommandOutput:
    """Bound host buffers even when a test writes unbounded output."""
    deadline = time.monotonic() + _SLOT_WAIT
    while not _SLOTS.acquire(timeout=0.2):
        if cancelled.is_set():
            raise InterruptedError
        if time.monotonic() >= deadline:
            raise TimeoutError("Project test capacity exhausted")
    try:
        return _execute(image, snapshot, cancelled)
    finally:
        _SLOTS.release()


def _docker_env() -> dict[str, str]:
    return {k: v for k, v in build_sandbox_env().items() if k.upper() in {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "PROGRAMDATA"}}


def _execute(image: str, snapshot: bytes, cancelled: threading.Event) -> CommandOutput:
    env = _docker_env()
    with tempfile.TemporaryDirectory(prefix="vf-pytest-") as directory, tempfile.TemporaryFile() as source:
        cidfile = Path(directory) / "container.id"
        source.write(snapshot)
        source.seek(0)
        if cancelled.is_set():
            raise InterruptedError
        with (
            subprocess.Popen(_command(image, cidfile), env=env, stdin=source, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process,
            ThreadPoolExecutor(max_workers=1) as reader,
        ):
            assert process.stdout is not None
            deadline = time.monotonic() + _TIMEOUT + 15
            try:
                output = reader.submit(process.stdout.read, _MAX_OUTPUT + 1)
                while process.poll() is None:
                    if cancelled.wait(0.1):
                        raise InterruptedError
                    if time.monotonic() >= deadline:
                        raise TimeoutError
                    if output.done() and len(output.result()) > _MAX_OUTPUT:
                        raise OverflowError
                data = output.result(timeout=5)
                if len(data) > _MAX_OUTPUT:
                    raise OverflowError
                if process.returncode in (125, 126, 127) or not cidfile.exists():
                    # Docker diagnostics can include host paths. Never return them.
                    raise RuntimeError("Isolated test environment unavailable")
                return CommandOutput(data.decode("utf-8", "replace"), process.returncode)
            except BaseException:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)
                _stop(cidfile, env)
                raise
