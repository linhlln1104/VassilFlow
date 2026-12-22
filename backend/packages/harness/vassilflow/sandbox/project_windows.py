"""One human decision for one immutable Windows project operation."""

import asyncio
import ctypes
import hashlib
import io
import json
import logging
import os
import re
import stat
import subprocess
import tempfile
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from langchain.tools import tool
from langchain_core.messages import ToolMessage

from vassilflow.approvals.policy import digest
from vassilflow.approvals.runtime import ApprovalRuntime
from vassilflow.approvals.store import ApprovalConflict
from vassilflow.config.hitl_approval_config import windows_project_owner
from vassilflow.runtime.user_context import resolve_runtime_user_id
from vassilflow.sandbox import project_service
from vassilflow.sandbox.env_policy import build_sandbox_env
from vassilflow.sandbox.exceptions import SandboxAuthorizationError, SandboxCapacityExceededError
from vassilflow.sandbox.lease import run_sync_lifecycle_operation
from vassilflow.sandbox.local.local_sandbox import LocalSandbox
from vassilflow.sandbox.project_tools import _check_segment, _directory, _interactive_project, _plain, _prepare
from vassilflow.sandbox.tools import _sandbox_capacity_result, _sandbox_failure, _sandbox_result, ensure_sandbox_initialized_async
from vassilflow.tools.types import Runtime

logger = logging.getLogger(__name__)
_EXPORT_ROOT = ("VassilFlow", "temp", "Projects")
_FILES = "Get-ChildItem -LiteralPath . -Recurse -File -Force | Select-Object -First 100"
_COMMANDS = {
    "list": _FILES + " | ForEach-Object { $_.FullName.Substring($base) + ' (' + $_.Length + ' bytes)' }",
    "sha256": _FILES + " | ForEach-Object { (Get-FileHash -Algorithm SHA256 -LiteralPath $_.FullName).Hash + '  ' + $_.FullName.Substring($base) }",
}


def _commands() -> dict[str, str]:
    """Trusted deployment configuration, never extended from model or project data."""
    try:
        custom = json.loads(os.environ.get("VASSILFLOW_WINDOWS_PROJECT_COMMANDS", "{}"))
    except ValueError:
        return _COMMANDS
    if not isinstance(custom, dict) or len(custom) > 32:
        return _COMMANDS
    for name, script in custom.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", name) or name in _COMMANDS:
            return _COMMANDS
        # One visible line per approval. No templating, argument substitution
        # or dynamic script path is provided by the agent.
        if not isinstance(script, str) or not re.fullmatch(r"[ -~]{1,2048}", script) or not script.strip():
            return _COMMANDS
    return {**_COMMANDS, **custom}


def _image():
    value = os.environ.get("VASSILFLOW_WINDOWS_SERVICE_IMAGE", "")
    return value if re.fullmatch(r"sha256:[a-f0-9]{64}", value) else None


def windows_tools():
    command_tool = windows_project_command
    extra = sorted(_commands().keys() - _COMMANDS.keys())
    if extra:
        command_tool = command_tool.model_copy(update={"description": command_tool.description + " Operator-defined command names: " + ", ".join(extra) + "."})
    result = [publish_to_desktop, command_tool]
    if _image():
        result.extend([deploy_project_service, stop_project_service])
    return result


def _scope(runtime):
    context = runtime.context or {}
    uid = resolve_runtime_user_id(runtime)
    project = _interactive_project(context, uid)
    bridge = context.get("__tool_approval_runtime")
    call_id = getattr(runtime, "tool_call_id", None)
    if not windows_project_owner(uid) or not isinstance(project, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,96}", project):
        raise PermissionError
    if (
        not isinstance(bridge, ApprovalRuntime)
        or not bridge.interactive
        or bridge.scope[:2] != (uid, context["thread_id"])
        or not bridge.run_id
        or bridge.run_id != context.get("run_id")
        or not isinstance(call_id, str)
        or not call_id.strip()
    ):
        raise PermissionError
    bridge._check_active()
    return bridge, (*bridge.scope, project), call_id


async def _approve(runtime, scope_info, name, args, reason):
    bridge, scope, call_id = scope_info
    rid = f"tool_approval:{uuid.uuid4().hex}"
    # The live answer is bound to the archive digest and destination. Text,
    # cached thread grants, edits and generic automatic review cannot approve it.
    source = {"kind": "windows_project"}
    action = {
        "request_id": rid,
        "tool_call_id": call_id,
        "tool_name": name,
        "args": args,
        "reason": reason,
        "fingerprint": digest([scope, bridge.run_id, call_id, name, args]),
        "grant_allowed": False,
        "source": source,
        "args_summary": args,
        "args_schema": {"type": "object"},
    }
    payload = {"version": 2, "kind": "hitl_approval", "request_id": rid, "actions": [action], "allowed_decisions": ["approve", "reject"], "pending_tool_call_ids": [call_id]}
    plan = {**action, "mode": "ask", "descriptor": {"source": source}}
    response = await bridge.wait_for_decision(plan, payload)
    answers = response.get("responses") if isinstance(response, dict) else None
    item = answers[0] if isinstance(answers, list) and len(answers) == 1 else None
    allow = isinstance(item, dict) and item.get("request_id") == rid and item.get("tool_call_id") == call_id and item.get("option_id") == "approve" and "args" not in item
    await bridge.record_decision(plan, "approve" if allow else "reject")
    if _scope(runtime) != scope_info:
        raise PermissionError
    return allow


def _copy(data, target, cancelled, *, desktop=False):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for entry in archive.infolist():
            if cancelled.is_set():
                raise InterruptedError
            parts = entry.filename.split("/")
            for part in parts:
                _check_segment(part)
            if desktop and parts[-1].lower().endswith((".lnk", ".url", ".scf", ".library-ms", ".search-ms", ".settingcontent-ms")):
                raise PermissionError
            dest = target.joinpath(*parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            _directory(target, dest.parent)
            with dest.open("xb") as handle:
                handle.write(archive.read(entry))


def _desktop():
    # Use the signed-in user's Desktop even when Windows redirected the folder.
    buf = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf) != 0:
        raise PermissionError
    path = Path(buf.value)
    if not path.is_absolute() or not re.fullmatch("[A-Za-z]:", path.drive) or not stat.S_ISDIR(_plain(path).st_mode) or path.resolve(strict=True) != path:
        raise PermissionError
    return path


def _publish(data, relative, cancelled):
    desktop = _desktop()
    parent = desktop
    for segment in relative[:-1]:
        _check_segment(segment)
        parent = parent / segment
        parent.mkdir(exist_ok=True)
        _directory(desktop, parent)
    _check_segment(relative[-1])
    target = parent / relative[-1]
    with tempfile.TemporaryDirectory(dir=parent, prefix=".vf-") as staging:
        staged = Path(staging) / "source"
        staged.mkdir()
        _copy(data, staged, cancelled, desktop=True)
        _directory(desktop, staged)
        if cancelled.is_set() or os.path.lexists(target):
            raise FileExistsError
        # Windows rename fails atomically if another export won this name.
        staged.rename(target)
    return "New copy created at Desktop/" + "/".join(relative)


def _powershell(data, command, approved, cancelled):
    if _commands().get(command) != approved:
        raise PermissionError
    env = {k.upper(): v for k, v in build_sandbox_env().items() if k.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP"}}
    system = Path(env["SYSTEMROOT"]) / "System32"
    shell = system / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    env.update(PATH=str(system), PSModulePath=str(shell.parent / "Modules"))
    script = "$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; $base=(Get-Location).Path.Length+1; " + approved
    with tempfile.TemporaryDirectory(prefix="vf-windows-") as folder:
        _copy(data, Path(folder), cancelled)
        if cancelled.is_set():
            raise InterruptedError
        with (
            subprocess.Popen(
                [str(shell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
                cwd=folder,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ) as process,
            ThreadPoolExecutor(max_workers=1) as reader,
        ):
            assert process.stdout is not None
            try:
                output = reader.submit(process.stdout.read, 65537)
                deadline = time.monotonic() + 30
                while process.poll() is None:
                    if cancelled.wait(0.1):
                        raise InterruptedError
                    if time.monotonic() > deadline:
                        raise TimeoutError
                    if output.done() and len(output.result()) > 65536:
                        raise OverflowError
                data = output.result(timeout=3)
                if len(data) > 65536:
                    raise OverflowError
                if process.returncode:
                    raise subprocess.CalledProcessError(process.returncode, "PowerShell")
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait(timeout=5)
        suffix = " (first 100 files)" if command in _COMMANDS else ""
        return f"PowerShell exit_code=0{suffix}:\n" + data.decode("utf-8-sig", "replace").replace(folder, ".")


async def _invoke(runtime, name, path="", *, command="", entry="", token=""):
    try:
        scope_info = _scope(runtime)
        _, scope, _ = scope_info
        uid, tid, _, project = scope
        sandbox = await ensure_sandbox_initialized_async(runtime)
        if not isinstance(sandbox, LocalSandbox) or sandbox.id != f"local:{uid}:{tid}":
            raise PermissionError
        args = {"project": project}
        image = _image()
        cancelled = threading.Event()
        if name == "stop_project_service":
            if not re.fullmatch("[a-f0-9]{16}", token):
                raise PermissionError
            args.update(service_id=token)
            reason = "Dừng dịch vụ cục bộ và xóa container tạm của cuộc trò chuyện này."
            operation = (project_service.stop_service, scope, token)
        else:
            path = path.rstrip("/")
            data, count, excluded = await run_sync_lifecycle_operation(_prepare, runtime, sandbox, path, export=False, allow_file=name != "deploy_project_service")
            assert isinstance(data, bytes)
            args.update(source=path, files=count, excluded=excluded, snapshot_zip_sha256=hashlib.sha256(data).hexdigest())
            if name == "publish_to_desktop":
                label = re.sub("[^a-zA-Z0-9._-]", "_", path.split("/")[-1])[:50]
                relative = (*_EXPORT_ROOT, "project-" + project, label + "-" + uuid.uuid4().hex[:12])
                args.update(destination="Desktop/" + "/".join(relative))
                reason = "Tạo một bản sao mới trên Desktop. Không ghi đè tệp cũ."
                operation = (_publish, data, relative, cancelled)
            elif name == "windows_project_command":
                script = _commands().get(command)
                if not script:
                    raise PermissionError
                args.update(command=command, powershell=script)
                reason = "Chạy PowerShell một lần trên bản sao tạm. Chỉ đọc tối đa 100 tệp." if command in _COMMANDS else "Chạy lệnh do quản trị viên cấu hình với quyền Windows của Gateway. Xem kỹ toàn bộ lệnh trước khi duyệt."
                operation = (_powershell, data, command, script, cancelled)
            elif name == "deploy_project_service" and image:
                project_service.validate_entry(entry)
                token = uuid.uuid4().hex[:16]
                args.update(entry=entry, image=image, service_id=token, listen="127.0.0.1 (dynamic port)", seconds=project_service.LIFETIME)
                reason = "Chạy dịch vụ thử trong Docker tối đa một giờ. Chỉ mở trên máy này, tắt mạng container, không gắn thư mục máy."
                operation = (project_service.start_service, image, data, entry, scope, token, cancelled)
            else:
                raise PermissionError
        if not await _approve(runtime, scope_info, name, args, reason):
            return _sandbox_failure(runtime, name, "Error: Approval rejected or expired. Nothing executed. Do not retry.", category="permission")
        if name == "deploy_project_service" and _image() != image:
            raise PermissionError
        try:
            result = await run_sync_lifecycle_operation(*operation, _on_cancel=cancelled.set)
        except asyncio.CancelledError:
            if name == "deploy_project_service":
                await run_sync_lifecycle_operation(project_service._expire, scope, token)
            raise
        if "files" in args:
            result += f"\nSnapshot: {args['files']} files, {args['excluded']} excluded entries."
        return _sandbox_result(runtime, name, result, exit_code=0 if name == "windows_project_command" else None)
    except subprocess.CalledProcessError as error:
        if name == "windows_project_command":
            return _sandbox_result(runtime, name, f"PowerShell exit_code={error.returncode}.", status="error", error_type="unknown", exit_code=error.returncode)
        return _sandbox_failure(runtime, name, "Error: Docker could not complete the operation. Check the local engine, image and service dependencies.", error)
    except SandboxCapacityExceededError as error:
        return _sandbox_capacity_result(runtime, error, name)
    except (PermissionError, SandboxAuthorizationError, ApprovalConflict) as error:
        return _sandbox_failure(runtime, name, "Error: Permission denied or approval inactive. Check this project's scope and operation. Do not retry.", error, category="permission")
    except (FileNotFoundError, NotADirectoryError) as error:
        return _sandbox_failure(runtime, name, "Error: Missing project files or local execution dependency.", error)
    except Exception as error:
        logger.warning("Windows project operation failed tool=%s type=%s", name, type(error).__name__)
        return _sandbox_failure(runtime, name, "Error: Operation failed. Check file limits, local dependencies, app entry point and service availability.", error)


@tool("publish_to_desktop", parse_docstring=True)
async def publish_to_desktop(runtime: Runtime, path: str, description: str = "") -> str | ToolMessage:
    """Ask once to copy a project file or folder to a fresh Windows Desktop folder. Never overwrite. Excludes secrets, caches, databases and archives.

    Args:
        path: Absolute source under /mnt/user-data/workspace/ or /mnt/user-data/outputs/ in this chat.
        description: Short progress label.
    """
    return await _invoke(runtime, "publish_to_desktop", path)


@tool("windows_project_command", parse_docstring=True)
async def windows_project_command(runtime: Runtime, path: str, command: str, description: str = "") -> str | ToolMessage:
    """Ask once to run Windows PowerShell on a temporary copy. SHA256 also lists filenames. No free-form script input.

    Args:
        path: Project file or folder under /mnt/user-data/workspace/ or /mnt/user-data/outputs/.
        command: list for filenames and sizes, sha256 for hashes, or a registered command name. Never supply a script.
        description: Short progress label.
    """
    return await _invoke(runtime, "windows_project_command", path, command=command)


@tool("deploy_project_service", parse_docstring=True)
async def deploy_project_service(runtime: Runtime, path: str, entry: str = "app.main:app", description: str = "") -> str | ToolMessage:
    """Ask once to serve a project snapshot locally for up to one hour. Offline temporary Docker container, no external dependencies or persistent data.

    Args:
        path: App root under /mnt/user-data/workspace/ or /mnt/user-data/outputs/, e.g. a project's backend folder.
        entry: Python ASGI module:attribute or static for a static website.
        description: Short progress label.
    """
    return await _invoke(runtime, "deploy_project_service", path, entry=entry)


@tool("stop_project_service", parse_docstring=True)
async def stop_project_service(runtime: Runtime, service_id: str, description: str = "") -> str | ToolMessage:
    """Ask once to stop and remove a temporary service started in this project chat.

    Args:
        service_id: Exact service ID returned by deploy_project_service.
        description: Short progress label.
    """
    return await _invoke(runtime, "stop_project_service", token=service_id)
