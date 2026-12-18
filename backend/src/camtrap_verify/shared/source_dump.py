# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/camtrap-verify
"""The app's source code in text files — to read it whole, or to hand it to something that takes
files of a limited size. Only what hangs from the package (`backend/src/camtrap_verify`)."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

RULE = "=" * 80
SKIPPED_DIRS = {"__pycache__"}


def source_files(root: Path) -> list[Path]:
    """The text files under `root`, in path order: the compiled and the binary ones are left out."""
    found = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or SKIPPED_DIRS & set(path.relative_to(root).parts) or path.suffix == ".pyc":
            continue
        found.append(path)
    return found


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None  # not text


def _header(name: str, part: int | None = None) -> str:
    label = name if part is None else f"{name} (part {part})"
    return f"{RULE}\nFILE: {label}\n{RULE}\n"


def _size(text: str) -> int:
    return len(text.encode("utf-8"))


def _blocks(root: Path) -> Iterator[tuple[str, str]]:
    """(name, text) of every file, named from the package's parent: camtrap_verify/….py."""
    for path in source_files(root):
        text = _read(path)
        if text is not None:
            yield f"{root.name}/{path.relative_to(root).as_posix()}", text


def _pieces(name: str, text: str, max_bytes: int | None) -> list[str]:
    """A file as one block — or, if it alone is over the limit, as several cut at line ends."""
    whole = _header(name) + text + ("" if text.endswith("\n") else "\n") + "\n"
    if max_bytes is None or _size(whole) <= max_bytes:
        return [whole]
    pieces: list[str] = []
    current = ""
    for line in text.splitlines(keepends=True):
        head = _header(name, len(pieces) + 1)
        if current and _size(head + current + line) + 2 > max_bytes:  # 2: the blank line that ends a piece
            pieces.append(head + current + "\n")
            current = ""
        # a line longer than the limit goes alone, cut where it must be
        while _size(_header(name, len(pieces) + 1) + line) + 2 > max_bytes:
            room = max(1, max_bytes - _size(_header(name, len(pieces) + 1)) - 2)
            cut = max(1, len(line.encode("utf-8")[:room].decode("utf-8", errors="ignore")))
            pieces.append(_header(name, len(pieces) + 1) + line[:cut] + "\n\n")
            line = line[cut:]
        current += line
    if current:
        pieces.append(_header(name, len(pieces) + 1) + current + "\n")
    return pieces


def build_parts(root: Path, max_bytes: int | None = None) -> list[str]:
    """The source as texts: one, or — with a limit — as many as the limit needs, none over it. A file goes whole into a
    part when it fits; the next one starts a new part rather than being cut."""
    parts: list[str] = []
    current = ""
    for name, text in _blocks(root):
        for piece in _pieces(name, text, max_bytes):
            if current and max_bytes is not None and _size(current + piece) > max_bytes:
                parts.append(current)
                current = ""
            current += piece
    if current or not parts:
        parts.append(current)
    return parts


def part_names(output: Path, count: int) -> list[Path]:
    """Where the parts go: `output` itself for one, `name-001.txt`, `name-002.txt`… for several."""
    if count == 1:
        return [output]
    return [output.with_name(f"{output.stem}-{n:03d}{output.suffix}") for n in range(1, count + 1)]
