"""Let an agent use the pages of its own project in an offline browser."""

import logging
import threading
import uuid
from typing import Literal

from langchain.tools import tool
from langchain_core.messages import ToolMessage
from pydantic import BaseModel, Field

from vassilflow.config.paths import VIRTUAL_PATH_PREFIX, get_paths
from vassilflow.constants import TOOL_RESULTS_DIRNAME
from vassilflow.runtime.context_keys import PROJECT_CHECKS_CONTEXT_KEY
from vassilflow.runtime.user_context import resolve_runtime_user_id
from vassilflow.sandbox.exceptions import SandboxAuthorizationError
from vassilflow.sandbox.lease import run_sync_lifecycle_operation
from vassilflow.sandbox.local.local_sandbox import LocalSandbox
from vassilflow.sandbox.project_browser import MAX_STEPS, BrowserUnavailableError, ProgramError, Step, Trial, browser_installed, try_steps
from vassilflow.sandbox.project_checks import find_program, is_project, named_program, static_folder
from vassilflow.sandbox.project_service import validate_entry
from vassilflow.sandbox.project_tools import _app_config, _directory, _prepare, _project_image
from vassilflow.sandbox.tools import _sandbox_failure, _sandbox_result, ensure_sandbox_initialized_async
from vassilflow.tools.types import Runtime

logger = logging.getLogger(__name__)
_NAME = "try_project_page"


class PageStep(BaseModel):
    """One step on the page."""

    action: Literal["open", "fill", "click", "select", "press", "wait"] = Field(description="open a path, fill a field, click, select an option, press a key, or wait until a text shows")
    target: str = Field(default="", max_length=300, description="What a person reads there: a path for open, else the label of a field or the text of a button or link. A CSS selector works too: #id, .class, [name=x] or css=...")
    value: str = Field(default="", max_length=2000, description="Text to fill in, option to select, key to press such as Enter, or text to wait for")


def page_browser(app_config) -> str | None:
    """The browser that the operator lets projects' pages open in, when the package that drives it is there."""
    channel = getattr(getattr(app_config, "project_checks", None), "browser", None)
    return channel if channel and browser_installed() else None


def _capture(runtime: Runtime, sandbox: LocalSandbox, path: str, start: str | None) -> tuple[bytes, str, str]:
    """The program below a folder of the thread: its files, its virtual folder and how it starts."""
    # Checks the path and refuses links before anything below it is read.
    data, *_ = _prepare(runtime, sandbox, path, export=False, allow_area=True)
    user_data = get_paths().sandbox_user_data_dir(runtime.context["thread_id"], user_id=resolve_runtime_user_id(runtime))
    root = user_data / path.removeprefix(f"{VIRTUAL_PATH_PREFIX}/")
    if start:
        folder, entry = named_program(root, start), start
    elif found := find_program(root, is_project(root)):
        folder, entry = found
    else:
        folder, entry = static_folder(root), "static"
    if folder is None:
        raise LookupError
    virtual = f"{VIRTUAL_PATH_PREFIX}/{folder.relative_to(user_data).as_posix()}"
    if folder != root:
        data, *_ = _prepare(runtime, sandbox, virtual, export=False, allow_area=True)
    assert isinstance(data, bytes)
    return data, virtual, entry


def _keep_screenshot(runtime: Runtime, data: bytes) -> str:
    outputs = get_paths().sandbox_user_data_dir(runtime.context["thread_id"], user_id=resolve_runtime_user_id(runtime)) / "outputs"
    folder = outputs / TOOL_RESULTS_DIRNAME
    folder.mkdir(exist_ok=True)
    _directory(outputs, folder)
    name = f"page-{uuid.uuid4().hex[:12]}.png"
    with (folder / name).open("xb") as file:
        file.write(data)
    return f"{VIRTUAL_PATH_PREFIX}/outputs/{TOOL_RESULTS_DIRNAME}/{name}"


def _listed(title: str, lines: list[str]) -> list[str]:
    return [f"{title}:", *(f"- {line}" for line in lines)] if lines else []


def trial_text(trial: Trial, virtual: str, entry: str, steps: int, screenshot: str | None) -> str:
    visit = trial.visit
    lines = [f"Started {entry} in {virtual} on a throwaway copy without a network."]
    lines += [f"{number}. {step}" for number, step in enumerate(trial.done, 1)]
    if trial.failed:
        lines.append(f"FAILED at {trial.failed}. {steps - sum(not done.startswith('(') for done in trial.done) - 1} later steps were not tried.")
    lines += _listed("Errors on the pages", [*visit.errors, *visit.problems])
    lines += _listed("Also seen", visit.notes)
    lines += _listed("Addresses outside the program that were refused", visit.outside)
    if any(" returned 5" in problem for problem in visit.problems) and trial.log.strip():
        lines += ["End of the program's output:", trial.log[-1500:].strip()]
    lines += ["", f"The page is now {trial.page}" + (f" ({trial.title})" if trial.title else "") + ". It shows:", trial.text.strip() or "(no text)"]
    lines += _listed("Fields and buttons", trial.controls)
    if screenshot:
        lines.append(f"Screenshot: {screenshot} (view_image shows it, if you have that tool)")
    return "\n".join(lines)


@tool(_NAME, parse_docstring=True)
async def try_project_page(runtime: Runtime, path: str, steps: list[PageStep], start: str = "", description: str = "") -> str | ToolMessage:
    """Start the project in a fresh offline copy and use its pages in a browser, like a person would.

    Returns the errors, failed requests, the text and fields that show at the end, and a screenshot.
    Nothing is written back, and every call starts with empty data, so do all steps that belong
    together in one call: sign in, create what you need, then check the result.

    Args:
        path: Absolute directory of the program in this chat: /mnt/user-data/workspace, /mnt/user-data/outputs or a directory below them.
        steps: At most 20 steps. Start with open, for example {"action": "open", "target": "/"}.
        start: How the program starts, only needed when it is not found: module:app such as app.main:app, or static for plain HTML files.
        description: Short progress label.
    """
    user_id, context = resolve_runtime_user_id(runtime), runtime.context or {}
    config = await _app_config(context)
    image, channel = _project_image(context, user_id, config, testing=True), page_browser(config)
    if not image or not channel:
        return _sandbox_failure(runtime, _NAME, "Error: No project grant for this run.", category="permission")
    if not 0 < len(steps) <= MAX_STEPS:
        return _sandbox_failure(runtime, _NAME, f"Error: Give 1 to {MAX_STEPS} steps.", category="validation")
    entry = start.strip() or (context.get(PROJECT_CHECKS_CONTEXT_KEY) or {}).get("entry")
    cancelled = threading.Event()
    try:
        if entry:
            validate_entry(entry)
        sandbox = await ensure_sandbox_initialized_async(runtime)
        if not isinstance(sandbox, LocalSandbox) or sandbox.id != f"local:{user_id}:{context['thread_id']}":
            raise PermissionError
        data, virtual, entry = await run_sync_lifecycle_operation(_capture, runtime, sandbox, path.rstrip("/"), entry)
        wanted = [Step(step.action, step.target, step.value) for step in steps]
        trial = await run_sync_lifecycle_operation(try_steps, image, data, entry, wanted, channel=channel, cancelled=cancelled, _on_cancel=cancelled.set)
        screenshot = await run_sync_lifecycle_operation(_keep_screenshot, runtime, trial.screenshot) if trial.screenshot else None
        return _sandbox_result(runtime, _NAME, trial_text(trial, virtual, entry, len(steps), screenshot), status="error" if trial.failed else "success", error_type="unknown" if trial.failed else None)
    except (PermissionError, SandboxAuthorizationError) as error:
        return _sandbox_failure(runtime, _NAME, "Error: Access denied. Select a regular project folder inside this chat's outputs or workspace. Links are unsupported.", error)
    except (FileNotFoundError, NotADirectoryError) as error:
        return _sandbox_failure(runtime, _NAME, "Error: Project directory missing or empty. Check its path with ls.", error, category="not_found")
    except LookupError:
        return _sandbox_failure(runtime, _NAME, "Error: Could not tell which program to start there. Give start as module:app, or static for a folder with index.html.", category="validation")
    except ProgramError as error:
        return _sandbox_failure(runtime, _NAME, f"Error: The program did not start. End of its output:\n{error.log[-3000:].strip()}")
    except OverflowError:
        return _sandbox_failure(runtime, _NAME, "Error: Choose a smaller project. Limits are 1500 entries and 16 MiB of source.")
    except TimeoutError as error:
        return _sandbox_failure(runtime, _NAME, "Error: The pages took too long, or all test runners are busy.", error)
    except ValueError as error:
        return _sandbox_failure(runtime, _NAME, "Error: start must be module:app or static.", error, category="validation")
    except Exception as error:
        kind = "The browser of this server could not be used" if isinstance(error, BrowserUnavailableError) else "Could not start the isolated program"
        logger.warning("Page trial failed type=%s", type(error).__name__)
        return _sandbox_failure(runtime, _NAME, f"Error: {kind}.", error)
