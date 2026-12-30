"""Run the tests and open the pages of a changed project for the host, and compare them with the state before the change.

Agents run tests with ``run_project_tests`` when they think of it. A host
service calls this instead: it finds the projects that a change touched, runs
their tests on copies of both states in the offline runner, and says which tests
the change broke. The same for the pages: it starts the program offline, opens
what it shows and says which errors are new. Nothing here decides what happens
with that.
"""

import ast
import hashlib
import json
import logging
import os
import re
import subprocess
import threading
from collections import OrderedDict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from vassilflow.sandbox.project_browser import BrowserUnavailableError, ProgramError, Visit, browser_installed, inline_scripts, open_pages, script_errors
from vassilflow.sandbox.project_runner import CapacityError, TestReport, run_test_report
from vassilflow.sandbox.project_service import validate_entry
from vassilflow.sandbox.project_tools import _snapshot

logger = logging.getLogger(__name__)

_AREAS = ("workspace", "outputs")
# Agents that share a project name their own folder, such as tests_api. "test-shop" can be a project itself.
_TEST_DIR = re.compile(r"tests?|tests[_-].+")
_MAX_PROJECTS = 3
_MAX_NAMES = 50
_MISSING_MODULE = re.compile(r"ModuleNotFoundError: No module named '([\w.]+)'")
# FastAPI, Starlette, Pydantic and httpx say it in their own words. "SessionMiddleware must be installed" is no package.
_MISSING_PACKAGE = re.compile(r"""\b([a-z][\w.-]*)["'`]?(?: package| library)? (?:must be|to be|is not) installed\b""")
# The container has no network and no other service. Code that calls one fails there, and maybe only there.
_NO_SERVICE = re.compile(r"gaierror|[Nn]ame or service not known|[Nn]ame resolution|[Nn]ame does not resolve|Network is unreachable|Connection refused|All connection attempts failed|Max retries exceeded")
# A program whose tables a separate command makes, such as a migration, starts here without them.
_NO_TABLES = re.compile(r"no such table")
_FRAME = re.compile(r"""^\s*(?:File "([^"]+)", line \d+|(\S+):\d+: in )""", re.MULTILINE)
# What a run of the same files said, so that a step does not repeat the runs of the last one.
_REPORTS: OrderedDict[str, TestReport] = OrderedDict()
_REPORTS_LOCK = threading.Lock()
_MAX_REPORTS = 32


def not_run(why: str, detail: str | None = None) -> dict[str, Any]:
    return {"state": "not_run", "why": why, **({"detail": detail} if detail else {})}


def _has_tests(folder: Path) -> bool:
    return any(True for pattern in ("test_*.py", "*_test.py") for _ in folder.glob(pattern))


def is_project(folder: Path) -> bool:
    if (folder / "pytest.ini").is_file():
        return True
    for name, section in (("pyproject.toml", "[tool.pytest"), ("tox.ini", "[pytest]"), ("setup.cfg", "[tool:pytest]")):
        config = folder / name
        if config.is_file() and section in config.read_text(encoding="utf-8", errors="replace"):
            return True
    if _TEST_DIR.fullmatch(folder.name):
        return False
    tests = [path for path in folder.iterdir() if _TEST_DIR.fullmatch(path.name) and path.is_dir()]
    return _has_tests(folder) or any(_has_tests(path) for path in (*tests, *(inner for path in tests for inner in path.iterdir() if inner.is_dir())))


def project_folders(user_data: Path, changed: Sequence[str], seed: Path | None = None) -> list[str]:
    """The nearest folder with tests above each changed file, as paths like ``workspace/shop``.

    A folder that had tests in ``seed`` counts too: a change can delete them all.
    """
    found: dict[str, None] = {}
    for rel in changed:
        parts = rel.split("/")
        if parts[0] not in _AREAS or any(part.startswith(".") for part in parts):
            continue
        for depth in range(len(parts) - 1, 0, -1):
            folder = "/".join(parts[:depth])
            if folder in found:
                break
            path = user_data / folder
            if path.is_dir() and (is_project(path) or seed is not None and (seed / folder).is_dir() and is_project(seed / folder)):
                found[folder] = None
                break
    return list(found)


def _capture(user_data: Path, folder: str) -> bytes:
    thread_data = {f"{area}_path": str(user_data / area) for area in (*_AREAS, "uploads")}
    return _snapshot((user_data / folder).resolve(), thread_data=thread_data)[0]


def _report(image: str, snapshot: bytes, cancelled: threading.Event) -> TestReport:
    key = f"{image} {hashlib.sha256(snapshot).hexdigest()}"
    with _REPORTS_LOCK:
        if key in _REPORTS:
            _REPORTS.move_to_end(key)
            return _REPORTS[key]
    report = run_test_report(image, snapshot, cancelled)
    with _REPORTS_LOCK:
        _REPORTS[key] = report
        while len(_REPORTS) > _MAX_REPORTS:
            _REPORTS.popitem(last=False)
    return report


def _failures(report: TestReport) -> dict[str, str]:
    """Why each failed test failed. A run that broke off before any test counts as one failure."""
    failed = {name: report.errors.get(name) or "" for name, outcome in report.outcomes.items() if outcome == "failed"}
    if not failed and report.exit_code not in (0, 5):
        return {"(start)": report.output[-1500:].strip()}
    return failed


def _missing_library(error: str, *folders: Path) -> str | None:
    """The library that the image lacks, when that is why a test failed.

    A module of the project itself is not one. ``folders`` are its states now and
    before: one that the change renamed or deleted is only in the older state.
    Tests run inside the project's folder, so its own name can also be missing there.
    """
    for name in _MISSING_MODULE.findall(error):
        top = name.split(".")[0]
        if not any(top == folder.name for folder in folders) and not any(True for folder in folders for pattern in (top, f"{top}.py") for _ in folder.rglob(pattern)):
            return top
    # The same words in the project's own code are the project's own error.
    frames = _FRAME.findall(error)
    named = _MISSING_PACKAGE.search(error) if frames and "/site-packages/" in "".join(frames[-1]) else None
    return named[1] if named else None


def _check_project(image: str, home: Path, seed: Path, folder: str, cancelled: threading.Event) -> dict[str, Any]:
    snapshot = _capture(home, folder)
    after = _report(image, snapshot, cancelled)
    before, unclear = TestReport(5, ""), []
    if (seed / folder).is_dir() and is_project(seed / folder):
        try:
            before = _report(image, _capture(seed, folder), cancelled)
        except InterruptedError:
            raise
        except (OSError, OverflowError, RuntimeError, ValueError, subprocess.SubprocessError):
            # Such as the endless loop that the change repairs. What the new state says still counts.
            before = None
    old, broken, missing, offline, unstable = [], {}, [], [], []
    known = _failures(before) if before else {}
    for test, error in _failures(after).items():
        if test in known:
            old.append(test)
        elif library := _missing_library(error, home / folder, seed / folder):
            missing.append(library)
        elif _NO_SERVICE.search(error):
            offline.append(test)
        elif before is None:
            unclear.append(test)
        else:
            broken[test] = error
    if broken:
        # A test that fails only now and then would cost the agent a run for nothing.
        again = _failures(run_test_report(image, snapshot, cancelled))
        unstable = [test for test in broken if test not in again]
        broken = {test: error for test, error in broken.items() if test in again}
    ended = after.outcomes
    # When a test file could not be read, its tests are not gone.
    unread = {name for name, outcome in ended.items() if outcome == "failed" and "::" not in name}
    started = after.exit_code in (0, 1, 5)
    passed_before = [test for test, outcome in before.outcomes.items() if outcome == "passed"] if before else []
    return {
        "passed": sum(outcome == "passed" for outcome in ended.values()),
        "broken": broken,
        "old": old,
        "missing": missing,
        "offline": offline,
        "unclear": unclear,
        "unstable": unstable,
        "removed": [test for test in passed_before if started and test not in ended and test.split("::")[0] not in unread],
        "skipped": [test for test in passed_before if ended.get(test) == "skipped"],
    }


def _named(folder: str, tests: Sequence[str], several: bool) -> list[str]:
    return [f"{folder.partition('/')[2] or folder}/{test}" if several else test for test in tests][:_MAX_NAMES]


def check_tests(image: str, *, home: Path, seed: Path, changed: Sequence[str], cancelled: threading.Event) -> dict[str, Any]:
    """What the tests say about a change from ``seed`` to ``home``.

    ``state`` is ``failed`` only for tests that the change broke: they passed or
    did not exist before, and failed twice now. Everything that keeps the tests
    from running is ``not_run`` with a reason, and never the change's fault.
    """
    try:
        folders = project_folders(home, changed, seed)
        if not folders:
            return not_run("no_tests")
        parts = [(folder, _check_project(image, home, seed, folder, cancelled)) for folder in folders[:_MAX_PROJECTS]]
    except InterruptedError:
        raise
    except OverflowError:
        return not_run("too_big")
    except CapacityError:
        return not_run("unavailable")
    except TimeoutError:
        return not_run("timeout")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError, json.JSONDecodeError) as error:
        logger.warning("The host could not run a project's tests: %s", type(error).__name__)
        return not_run("unavailable")
    several = len(parts) > 1

    def names(key: str) -> list[str]:
        return [name for folder, part in parts for name in _named(folder, list(part[key]), several)]

    broken = [{"test": name, "error": error} for folder, part in parts for name, error in zip(_named(folder, list(part["broken"]), several), part["broken"].values(), strict=False)]
    missing = sorted({library for _, part in parts for library in part["missing"]})
    passed, failed = sum(part["passed"] for _, part in parts), len(broken)
    found = {
        "folder": ", ".join(folder.partition("/")[2] or folder for folder, _ in parts),
        "passed": passed,
        "failed": failed,
        **{name: values for name, values in (("old_failures", names("old")), *((key, names(key)) for key in ("removed", "skipped", "unstable", "offline", "unclear"))) if values},
    }
    if broken:
        return {"state": "failed", **found, "broken": broken}
    if missing:
        # The rest of the tests may have run all the same.
        found["missing"] = missing
    if missing and not passed:
        return {**not_run("missing_library", ", ".join(missing)), **found}
    if found.get("unclear"):
        return {**not_run("before"), **found}
    if found.get("offline") and not passed:
        return {**not_run("outside"), **found}
    if not passed and not found.get("old_failures"):
        return {**not_run("no_tests"), **found}
    return {"state": "passed", **found}


def error_line(error: str) -> str:
    """The line of a pytest traceback that says what went wrong."""
    marked = [line[1:].strip() for line in error.splitlines() if line.startswith("E ")]
    lines = marked or [line.strip() for line in error.splitlines() if line.strip()]
    return (lines[0] if marked else lines[-1])[:300] if lines else ""


# -- pages -------------------------------------------------------------------

_MAX_PAGES = 6
_MAX_SOURCE = 256 * 1024
_NOT_THE_PROGRAM = re.compile(rf"{_TEST_DIR.pattern}|node_modules|venv|env|site-packages|__pycache__|\\..*")
_APP = re.compile(r"^(\w+)(?:\s*:\s*[\w.]+)?\s*=\s*(?:fastapi\.)?FastAPI\(", re.MULTILINE)
# Where a person picks the program, more frameworks than the one that is looked for on its own.
_ANY_APP = re.compile(r"^(\w+)(?:\s*:\s*[\w.]+)?\s*=\s*(?:\w+\.)?(?:FastAPI|Starlette|Litestar|Quart)\(", re.MULTILINE)
_MAKES_APP = re.compile(r"\b(?:FastAPI|Starlette|Litestar|Quart)\(")
_FACTORY = re.compile(r"^def (create_app|make_app|build_app|get_app|app_factory)\(", re.MULTILINE)
_ROUTE = re.compile(r"""\.get\(\s*["'](/[^"'{}]*)["']""")
_TEMPLATE = re.compile(r"\{\{|\{%")
_ERROR_LINE = re.compile(r"^(?:\w+\.)*\w*(?:Error|Exception)\b.*$", re.MULTILINE)
# Errors of the code itself. A program can also fail to start because it needs something that the container lacks.
_CODE_ERROR = re.compile(r"(?:Syntax|Indentation|Tab|Name|Attribute|Import|ModuleNotFound|Type|UnboundLocal)Error\b")


@dataclass(frozen=True)
class Site:
    """A program or a folder with pages, and how it starts."""

    folder: str
    entry: str
    pages: tuple[str, ...]


def _sources(root: Path, *suffixes: str) -> Iterator[tuple[Path, str]]:
    seen = 0
    for folder, names, files in os.walk(root):
        names[:] = sorted(name for name in names if not _NOT_THE_PROGRAM.fullmatch(name))
        for name in sorted(files):
            path = Path(folder, name)
            seen += 1
            if seen > 2000:
                return
            if path.suffix.lower() in suffixes and not path.is_symlink() and path.stat().st_size <= _MAX_SOURCE:
                yield path, path.read_text(encoding="utf-8", errors="replace")


def _roots(home: Path, changed: Sequence[str], seed: Path) -> list[str]:
    """Where to look for the program of a change: its projects with tests, else its top folders."""
    found = project_folders(home, changed, seed)
    for rel in changed:
        parts = rel.split("/")
        if parts[0] not in _AREAS or any(part.startswith(".") for part in parts):
            continue
        folder = "/".join(parts[:2]) if len(parts) > 2 else parts[0]
        if (home / folder).is_dir() and not any(f"{folder}/".startswith(f"{known}/") for known in found):
            found.append(folder)
    return found


def _run_folder(root: Path, file: Path, text: str) -> Path:
    """The folder that a module is imported from: above its packages, and never above ``root``."""
    folder = file.parent
    while folder != root and ((folder / "__init__.py").is_file() or re.search(rf"^\s*(?:from|import) {re.escape(folder.name)}\b", text, re.MULTILINE)):
        folder = folder.parent
    return folder


def find_program(root: Path, tested: bool) -> tuple[Path, str] | None:
    """The one program below ``root``, as the folder it runs in and its ``module:app``.

    Where ``root`` has tests, it is the folder that the program runs in too.
    """
    files = list(_sources(root, ".py"))
    for pattern in (_APP, _FACTORY):
        found = [(path, text, name) for path, text in files if "FastAPI(" in text for name in pattern.findall(text)]
        if len(found) > 1:
            return None
        if found:
            path, text, name = found[0]
            folder = root if tested else _run_folder(root, path, text)
            parts = path.relative_to(folder).with_suffix("").parts
            module = ".".join(parts[:-1] if parts[-1] == "__init__" and len(parts) > 1 else parts)
            return folder, f"{module}:{name}"
    return None


def _starts(folder: Path, entry: str) -> bool:
    """Whether a folder holds the file that an entry names."""
    module = entry.partition(":")[0].replace(".", "/")
    return any((folder / name).is_file() for name in (("index.html",) if entry == "static" else (f"{module}.py", f"{module}/__init__.py")))


def named_program(root: Path, entry: str) -> Path | None:
    """The folder at or a little below ``root`` that an entry given by the owner fits."""
    below = [path for pattern in ("*", "*/*") for path in sorted(root.glob(pattern)) if path.is_dir() and not _NOT_THE_PROGRAM.fullmatch(path.name)]
    return next((folder for folder in (root, *below) if _starts(folder, entry)), None)


def static_folder(root: Path) -> Path | None:
    """The folder of the plain start page below ``root``, when nothing else has to run for it."""
    if any("FastAPI(" in text for _, text in _sources(root, ".py")):
        return None
    # Next to a package.json a build step makes the real page out of this one.
    whole = [path.parent for path, text in _sources(root, ".html") if path.name == "index.html" and not _TEMPLATE.search(text) and not (path.parent / "package.json").is_file()]
    return min(whole, key=lambda path: len(path.parts), default=None)


def _static_pages(folder: Path) -> list[str]:
    pages = [f"/{path.relative_to(folder).as_posix()}" for path, text in _sources(folder, ".html", ".htm") if not _TEMPLATE.search(text)]
    return sorted(pages, key=lambda page: (page != "/index.html", page.count("/"), page))


def find_site(home: Path, seed: Path, changed: Sequence[str], entry: str | None = None) -> Site | None:
    """What to start and open for a change; None when that is not clear."""
    tested = set(project_folders(home, changed, seed))
    for name in _roots(home, changed, seed):
        root = home / name
        if entry:
            folder, start = named_program(root, entry), entry
        elif program := find_program(root, name in tested):
            folder, start = program
        else:
            folder, start = static_folder(root), "static"
        if folder is None:
            continue
        if start == "static":
            pages = _static_pages(folder)
        else:
            pages = ["/", *dict.fromkeys(route for _, text in _sources(folder, ".py") for route in _ROUTE.findall(text) if route != "/")]
        return Site(folder.relative_to(home).as_posix(), start, tuple(pages[:20]))
    return None


def list_sites(home: Path, entry: str | None = None) -> list[Site]:
    """Every program and every folder of plain pages in a thread's files, the newest first.

    ``find_site`` answers for a change and stays silent when that is not clear.
    Here a person picks, so several programs are several choices. The one
    that fits ``entry``, the project's own setting, comes first.
    """
    programs, pages = [], []
    named = [Site(folder.relative_to(home).as_posix(), entry, ("/",)) for area in _AREAS if entry and entry != "static" and (home / area).is_dir() and (folder := named_program(home / area, entry))]
    for area in _AREAS:
        base = home / area
        if not base.is_dir():
            continue
        for path, text in _sources(base, ".py"):
            found = next((names for pattern in (_ANY_APP, _FACTORY) if _MAKES_APP.search(text) and (names := pattern.findall(text))), [])
            if not found:
                continue
            tested = next((folder for folder in path.parents if folder.is_relative_to(base) and folder != base and is_project(folder)), None)
            folder = tested or _run_folder(base, path, text)
            parts = path.relative_to(folder).with_suffix("").parts
            module = ".".join(parts[:-1] if parts[-1] == "__init__" and len(parts) > 1 else parts)
            try:
                validate_entry(f"{module}:{found[0]}")
            except ValueError:
                continue
            programs.append((path.stat().st_mtime, folder, f"{module}:{found[0]}"))
        for path, text in _sources(base, ".html", ".htm"):
            if not _TEMPLATE.search(text) and not (path.parent / "package.json").is_file():
                pages.append((path.stat().st_mtime, path.parent, path.name))
    # What a program serves is part of it, and a folder's pages include those below it.
    folders = sorted({folder for _, folder, _ in pages}, key=lambda folder: len(folder.parts))
    whole = [folder for folder in folders if not any(folder.is_relative_to(program) for _, program, _ in programs) and not any(folder != other and folder.is_relative_to(other) for other in folders)]
    static = []
    for folder in whole:
        newest = max((changed, name) for changed, parent, name in pages if parent == folder)
        start = "index.html" if (folder / "index.html").is_file() else newest[1]
        static.append((newest[0], folder, start))
    found = [Site(folder.relative_to(home).as_posix(), entry, ("/",)) for _, folder, entry in sorted(programs, key=lambda item: -item[0])]
    plain = [Site(folder.relative_to(home).as_posix(), "static", (f"/{start}",)) for _, folder, start in sorted(static, key=lambda item: -item[0])]
    return list(dict.fromkeys([*named, *found, *plain]))[:20]


def _scripts(path: Path) -> list[str]:
    """The browser code that a file holds, also inside the texts of a Python program."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size > _MAX_SOURCE:
        return []
    text, suffix = path.read_text(encoding="utf-8", errors="replace"), path.suffix.lower()
    if suffix in (".html", ".htm"):
        return inline_scripts(text)
    if suffix == ".js":
        return [] if re.search(r"^\s*(?:import|export)\b", text, re.MULTILINE) or _TEMPLATE.search(text) else [text]
    if suffix != ".py" or "<script" not in text.lower():
        return []
    try:
        texts = [node.value for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    except (SyntaxError, ValueError):
        return []
    # A place that the program fills in is no JavaScript yet.
    return [code for part in texts for code in inline_scripts(part) if not re.search(r"%(?:\(\w+\))?[sdr]", code)]


def _new_script_errors(home: Path, seed: Path, changed: Sequence[str], browser: str, cancelled: threading.Event) -> list[dict[str, str]]:
    new = [(rel, code) for rel in changed for code in _scripts(home / rel) if code not in _scripts(seed / rel)][:50]
    if not new:
        return []
    errors = script_errors([code for _, code in new], channel=browser, cancelled=cancelled)
    return [{"page": rel, "text": error} for (rel, _), error in zip(new, errors, strict=True) if error]


def _open_site(image: str, root: Path, site: Site, browser: str, cancelled: threading.Event, only: Sequence[str] = ()) -> tuple[dict[str, Visit], str]:
    """Open the pages of a state, or ``only`` some of them: a change of the links must not decide which ones are compared."""
    return open_pages(image, _capture(root, site.folder), site.entry, only or site.pages, limit=len(only) or _MAX_PAGES, channel=browser, cancelled=cancelled, follow=not only)


def _shown(page: str) -> str:
    return unquote(page)[:300]


def _pages(visits: dict[str, Visit], wrong: set[tuple[str, str]]) -> list[str]:
    return [page for page in visits if any(page == where for where, _ in wrong)]


def _wrong(visits: dict[str, Visit]) -> set[tuple[str, str]]:
    return {(page, text) for page, visit in visits.items() for text in (*visit.errors, *visit.problems)}


def _start_failure(image: str, home: Path, seed: Path, site: Site, log: str, browser: str, cancelled: threading.Event) -> dict[str, Any]:
    """A program that does not start is the change's fault when it started before, or when the code itself is wrong."""
    if library := _missing_library(log, home / site.folder, seed / site.folder):
        return not_run("missing_library", library)
    line = (_ERROR_LINE.findall(log) or [error_line(log)])[-1].strip()[:300]
    if _NO_SERVICE.search(log):
        return not_run("no_start", line)
    if _starts(seed / site.folder, site.entry):
        try:
            _open_site(image, seed, site, browser, cancelled)
            ours = True
        except InterruptedError:
            raise
        except (ProgramError, OSError):
            ours = False
    else:
        ours = _CODE_ERROR.search(line) is not None
    if not ours:
        return not_run("no_start", line)
    return {"state": "failed", "opened": [], "problems": [{"page": "(start)", "text": line or "The program does not start", "proof": log[-1500:].strip()}]}


def _check_site(image: str, home: Path, seed: Path, site: Site, browser: str, cancelled: threading.Event) -> dict[str, Any] | None:
    # An error that shows only now and then would cost the agent a run for nothing, so everything has to show twice.
    try:
        visits, log = _open_site(image, home, site, browser, cancelled)
    except ProgramError:
        try:
            visits, log = _open_site(image, home, site, browser, cancelled)
        except ProgramError as error:
            return _start_failure(image, home, seed, site, error.log, browser, cancelled)
    if not visits:
        return None
    wrong, before, compared, is_new = _wrong(visits), set(), True, not _starts(seed / site.folder, site.entry)
    if wrong:
        wrong &= _wrong(_open_site(image, home, site, browser, cancelled, _pages(visits, wrong))[0])
    if wrong and not is_new:
        try:
            before = wrong & _wrong(_open_site(image, seed, site, browser, cancelled, _pages(visits, wrong))[0])
        except InterruptedError:
            raise
        except ProgramError:
            pass
        except OSError:
            compared = False
    found: dict[str, Any] = {"opened": [_shown(page) for page in visits]}
    problems, unsure, old = [], [], []
    library, offline = _missing_library(log, home / site.folder, seed / site.folder), _NO_SERVICE.search(log) is not None
    no_tables = is_new and _NO_TABLES.search(log) is not None
    for page, visit in visits.items():
        for text in (*visit.problems, *visit.errors):
            if (page, text) in wrong:
                crashed = text in visit.problems and " returned 5" in text
                # Without a network a library from elsewhere is missing, and that alone breaks scripts. So does an answer that never came.
                sure = compared and (not library and not offline and not no_tables if crashed else text in visit.problems or not visit.outside and not visit.lost)
                kind = old if (page, text) in before else problems if sure else unsure
                kind.append({"page": _shown(page), "text": text, **({"proof": log[-1500:].strip()} if crashed else {})})
    if outside := sorted({url for visit in visits.values() for url in visit.outside}):
        found["outside"] = outside[:10]
    if old:
        found["old"] = old[:10]
    if unsure:
        found["unsure"] = unsure[:10]
    if problems:
        return {"state": "failed", **found, "problems": problems[:20]}
    if lost := next((text for visit in visits.values() for text in visit.lost), None):
        return {**not_run("timeout", lost), **found}
    if unsure:
        why = "outside" if offline or outside else "no_tables" if no_tables else "before"
        return {**(not_run("missing_library", library) if library else not_run(why)), **found}
    return {"state": "passed", **found}


def check_pages(image: str, *, home: Path, seed: Path, changed: Sequence[str], entry: str | None, browser: str, cancelled: threading.Event) -> dict[str, Any] | None:
    """What the pages say about a change from ``seed`` to ``home``; None when the change has no pages.

    ``failed`` means errors that the state before did not have, seen twice.
    Without a way to start the program only the scripts' syntax is read.
    """
    if not browser_installed():
        return not_run("unavailable")
    try:
        site = find_site(home, seed, changed, entry)
        if site is not None:
            return _check_site(image, home, seed, site, browser, cancelled)
        if not any(_scripts(home / rel) or rel.lower().endswith((".html", ".htm")) for rel in changed):
            return None
        errors = _new_script_errors(home, seed, changed, browser, cancelled)
        return {"state": "failed", "opened": [], "problems": errors[:20]} if errors else not_run("no_entry")
    except InterruptedError:
        raise
    except OverflowError:
        return not_run("too_big")
    except CapacityError:
        return not_run("unavailable")
    except TimeoutError as error:
        return not_run("timeout", str(error))
    except BrowserUnavailableError as error:
        logger.warning("The host's browser could not start: %s", error)
        return not_run("unavailable")
    except Exception as error:
        # The tests have run by now, and what they said must not get lost.
        logger.warning("The host could not open a project's pages: %s", type(error).__name__)
        return not_run("unavailable")
