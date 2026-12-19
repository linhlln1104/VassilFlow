"""Path-confined file access, used where ``dir_fd`` is missing."""

import os

import pytest

from vassilflow.utils.confined_files import ConfinedPathError, read_confined_file, write_new_confined_file


def _directory_link(link, target):
    if os.name == "nt":
        import _winapi

        # Junctions need no privilege, unlike symbolic links.
        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_write_creates_directories_and_keeps_an_existing_file(tmp_path):
    parts = ("a", "b", "report.txt")
    write_new_confined_file(tmp_path, parts, b"first")
    assert read_confined_file(tmp_path, parts, max_bytes=5) == b"first"

    with pytest.raises(FileExistsError):
        write_new_confined_file(tmp_path, parts, b"second")

    assert [entry.name for entry in (tmp_path / "a" / "b").iterdir()] == ["report.txt"]
    assert read_confined_file(tmp_path, parts, max_bytes=5) == b"first"


def test_linked_directories_are_refused(tmp_path):
    root, outside = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    (outside / "key.txt").write_bytes(b"secret")
    _directory_link(root / "link", outside)

    with pytest.raises(ConfinedPathError):
        read_confined_file(root, ("link", "key.txt"), max_bytes=100)
    with pytest.raises(ConfinedPathError):
        write_new_confined_file(root, ("link", "nested", "new.txt"), b"escape")

    assert [entry.name for entry in outside.iterdir()] == ["key.txt"]


def test_oversized_and_hard_linked_files_are_refused(tmp_path):
    (tmp_path / "report.txt").write_bytes(b"content")
    with pytest.raises(ConfinedPathError):
        read_confined_file(tmp_path, ("report.txt",), max_bytes=6)

    os.link(tmp_path / "report.txt", tmp_path / "alias.txt")
    with pytest.raises(ConfinedPathError):
        read_confined_file(tmp_path, ("alias.txt",), max_bytes=100)


@pytest.mark.parametrize("name", ["", ".", "..", "a\\b", "a/b", "C:", "report.txt:stream", "report.txt.", "report.txt ", "NUL", "com1.txt", "a\x00b"])
def test_names_that_windows_resolves_elsewhere_are_refused(tmp_path, name):
    with pytest.raises(ConfinedPathError):
        read_confined_file(tmp_path, (name,), max_bytes=100)
    with pytest.raises(ConfinedPathError):
        write_new_confined_file(tmp_path, (name,), b"content")
    assert list(tmp_path.iterdir()) == []
