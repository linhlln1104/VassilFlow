"""A failed discard must not replace the outcome of a skill publication.

``replace_main`` publishes ``SKILL.md`` through a ``.host-mutation-*`` sibling and
discards it on exit. That discard only tolerated ``FileNotFoundError``, so any
other ``OSError`` replaced the publish error — or turned a decided outcome into a
cleanup failure. A leftover temp is still caught later by
``assert_temporary_absent``, so reporting is enough here.
"""

from __future__ import annotations

import os

import pytest
from support.symlinks import link_directory


def _make_skill_dir(tmp_path):
    root = tmp_path / "skills" / "example"
    root.mkdir(parents=True)
    (root / "SKILL.md").write_text("original\n", encoding="utf-8")
    return root


def test_replace_main_keeps_the_publish_error_when_cleanup_fails(tmp_path, monkeypatch, caplog):
    from vassilflow.skills.mutations import publication

    root = _make_skill_dir(tmp_path)
    real_unlink = publication.os.unlink

    def failing_fsync(_fd):
        raise OSError("disk error")

    def failing_unlink(path, *args, **kwargs):
        if os.path.basename(path).startswith(".host-mutation-"):
            raise PermissionError("temporary is still open")
        return real_unlink(path, *args, **kwargs)

    monkeypatch.setattr(publication.os, "fsync", failing_fsync)
    monkeypatch.setattr(publication.os, "unlink", failing_unlink)

    with caplog.at_level("WARNING", logger="vassilflow.skills.mutations.publication"):
        with pytest.raises(OSError, match="disk error"):
            publication.replace_main(root, b"replacement\n", operation_id="cleanup")

    assert (root / "SKILL.md").read_text(encoding="utf-8") == "original\n"
    assert "Failed to remove skill mutation temporary" in caplog.text


def test_replace_main_still_publishes_and_removes_the_temporary(tmp_path):
    from vassilflow.skills.mutations import publication

    root = _make_skill_dir(tmp_path)

    publication.replace_main(root, b"replacement\n", operation_id="clean")

    assert (root / "SKILL.md").read_text(encoding="utf-8") == "replacement\n"
    assert [p.name for p in root.parent.iterdir() if p.name.startswith(".host-mutation-")] == []


def test_replace_main_refuses_a_redirected_directory(tmp_path):
    from vassilflow.skills.mutations import publication

    root = _make_skill_dir(tmp_path)
    link_directory(tmp_path / "alias", root.parent)

    with pytest.raises((OSError, ValueError)):
        publication.replace_main(tmp_path / "alias" / "example", b"replacement\n", operation_id="linked")

    assert (root / "SKILL.md").read_text(encoding="utf-8") == "original\n"


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses to replace an open file")
def test_replace_main_waits_for_a_reader_to_close(tmp_path):
    import threading

    from vassilflow.skills.mutations import publication

    root = _make_skill_dir(tmp_path)
    reader = (root / "SKILL.md").open("rb")
    timer = threading.Timer(0.2, reader.close)
    timer.start()
    try:
        publication.replace_main(root, b"replacement\n", operation_id="busy")
    finally:
        timer.join()

    assert (root / "SKILL.md").read_bytes() == b"replacement\n"
