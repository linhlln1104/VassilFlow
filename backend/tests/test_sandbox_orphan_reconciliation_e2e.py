"""Docker-backed sandbox container lifecycle and cleanup tests.

This test module requires Docker to be running. It exercises the container
backend behavior behind sandbox lifecycle management and verifies that test
containers are created, observed, and explicitly cleaned up correctly.

The coverage here is limited to direct backend/container operations used by
the reconciliation flow. It does not simulate a process restart by creating
a new ``AioSandboxProvider`` instance or assert provider startup orphan
reconciliation end-to-end — that logic is covered by unit tests in
``test_sandbox_orphan_reconciliation.py``.

Run with: PYTHONPATH=. uv run pytest tests/test_sandbox_orphan_reconciliation_e2e.py -v -s
Requires: Docker running locally with busybox:latest already available.
"""

import json
import re
import subprocess
import uuid
from pathlib import Path

import pytest

E2E_TEST_IMAGE = "busybox:latest"
# Exit promptly on docker stop, and bound the lifetime if the test runner dies.
_SLEEP_CMD = ["sh", "-c", "trap 'exit 0' TERM; sleep 300 & wait"]


def _docker_available() -> bool:
    """Docker runs and already has the image; the tests never download it."""
    try:
        result = subprocess.run(["docker", "image", "inspect", E2E_TEST_IMAGE], capture_output=True, timeout=5)
        return result.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _container_exists(container_id: str) -> bool:
    # A Docker error is not proof of removal. Include stopped containers.
    found = subprocess.check_output(
        ["docker", "ps", "-aq", "--no-trunc", "--filter", f"id={container_id}"],
        text=True,
        timeout=10,
    ).strip()
    assert found in ("", container_id)
    return bool(found)


def _container_id(receipt: Path) -> str:
    container_id = receipt.read_text(encoding="ascii").strip()
    if not re.fullmatch(r"[0-9a-f]{64}", container_id):
        raise ValueError(f"Invalid Docker container ID in {receipt}")
    return container_id


def _cleanup_container(receipt: Path) -> None:
    if not receipt.exists():
        return
    container_id = _container_id(receipt)
    if _container_exists(container_id):
        subprocess.run(["docker", "rm", "-f", container_id], capture_output=True, check=True, timeout=15)
        assert not _container_exists(container_id)


@pytest.fixture
def start_container(tmp_path, request):
    def start(name: str) -> str:
        # Docker writes a host-side receipt even if the CLI fails after creation.
        # Register one finalizer per receipt so a partial setup also gets cleaned.
        receipt = tmp_path / f"{name}.cid"
        request.addfinalizer(lambda: _cleanup_container(receipt))
        result = subprocess.run(
            ["docker", "run", "--pull=never", "--network", "none", "--rm", "-d", "--cidfile", str(receipt), "--name", name, "--label", f"vassilflow.test={name}", E2E_TEST_IMAGE, *_SLEEP_CMD],
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, f"Failed to start {name}: {result.stderr}"
        container_id = _container_id(receipt)
        assert result.stdout.strip() == container_id
        (entry,) = json.loads(subprocess.check_output(["docker", "container", "inspect", container_id], timeout=10))
        assert entry["Id"] == container_id and entry["Name"] == f"/{name}"
        assert entry["Config"]["Labels"]["vassilflow.test"] == name
        assert entry["State"]["Running"]
        assert entry["HostConfig"]["NetworkMode"] == "none"
        assert not entry["HostConfig"].get("PortBindings")
        assert not entry.get("Mounts")
        return container_id

    return start


@pytest.fixture
def prefix():
    return f"vf-orphan-e2e-{uuid.uuid4().hex}"


def _make_backend(prefix: str):
    from vassilflow.community.aio_sandbox.local_backend import LocalContainerBackend

    return LocalContainerBackend(
        image=E2E_TEST_IMAGE,
        base_port=9990,
        container_prefix=prefix,
        config_mounts=[],
        environment={},
    )


def _destroy_orphan(backend, info, expected_id: str) -> None:
    from vassilflow.community.aio_sandbox.quarantine import DockerTeardownTarget

    # BusyBox has no published sandbox API port. Use the provider's generation
    # fence so replacement never cleans up a proxy or network by logical name.
    assert info.requires_replacement and not info.sandbox_url
    assert info.container_id == expected_id
    target = backend.capture_docker_resources(DockerTeardownTarget(info.sandbox_id, expected_id))
    assert target == DockerTeardownTarget(info.sandbox_id, expected_id, resources_captured=True)
    backend.destroy_generation(target)
    assert not _container_exists(expected_id)


@pytest.mark.skipif(not _docker_available(), reason="Docker or its busybox image not available")
class TestOrphanReconciliationE2E:
    """E2E tests for orphan container reconciliation."""

    def test_orphan_container_destroyed_on_startup(self, prefix, start_container):
        """Discover a previously started container and remove its exact generation."""
        container_id = start_container(f"{prefix}-orphan01")
        backend = _make_backend(prefix)
        (orphan,) = backend.list_running()
        assert orphan.sandbox_id == "orphan01"
        assert orphan.created_at > 0, "created_at should be parsed from docker inspect"
        _destroy_orphan(backend, orphan, container_id)

    def test_multiple_orphans_all_cleaned(self, prefix, start_container):
        """Multiple orphaned containers are all found and can be cleaned up."""
        created = {f"multi{i:02d}": start_container(f"{prefix}-multi{i:02d}") for i in range(3)}
        backend = _make_backend(prefix)
        running = backend.list_running()
        assert len(running) == len(created)
        assert {info.sandbox_id: info.container_id for info in running} == created
        for info in running:
            _destroy_orphan(backend, info, created[info.sandbox_id])

    def test_list_running_ignores_unrelated_containers(self, prefix, start_container):
        """Docker's name filter matches substrings, but the backend requires the exact prefix."""
        unrelated = start_container(f"unrelated-{prefix}-other")
        ours = start_container(f"{prefix}-ours001")
        backend = _make_backend(prefix)
        (found,) = backend.list_running()
        assert found.sandbox_id == "ours001"
        assert found.container_id == ours
        assert _container_exists(unrelated)
