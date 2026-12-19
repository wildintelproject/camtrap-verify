# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/camtrap-verify
"""The skills for coding agents that the installed libraries ship (`<package>/.agents/skills/<name>/SKILL.md`, with
its references), and their copy into the project's `.claude/skills/`. A development tool: it is what `uv run cli skills`
does, with no dependency of its own and nothing written outside the project."""
from __future__ import annotations

import filecmp
import importlib.metadata
import json
import os
import re
import shutil
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# names Windows cannot create as a folder, with or without an extension
RESERVED = re.compile(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?")
CURRENT, OUTDATED, MISSING, CONFLICT = "current", "outdated", "missing", "conflict"
MARKER = ".library-skill.json"      # in every copy this command writes: what is not marked is somebody's own and is not replaced


@dataclass(frozen=True)
class Skill:
    name: str
    package: str
    version: str
    source: Path          # the folder that holds SKILL.md


def _python_of(folder: Path) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", folder.parent.name))


def site_packages_of(venv: Path) -> Path | None:
    """The folder of the libraries of a virtual environment (POSIX or Windows layout), or None. When there are several (a folder left
    by an older Python) it is the one of the Python the environment says it has, else the newest."""
    found = [p for pattern in ("lib/python*/site-packages", "Lib/site-packages") for p in sorted(venv.glob(pattern))]
    if not found:
        return None
    try:
        said = re.search(r"(?m)^version(?:_info)?\s*=\s*(\d+)\.(\d+)", (venv / "pyvenv.cfg").read_text(encoding="utf-8"))
    except OSError:
        said = None
    if said:
        exact = [p for p in found if _python_of(p) == (int(said.group(1)), int(said.group(2)))]
        if exact:
            return exact[0]
    return max(found, key=_python_of)


def _linked(path: Path) -> bool:
    """A symbolic link, or a junction (Windows): neither is followed, written through or taken for a folder of the project."""
    return path.is_symlink() or path.is_junction()


def _problem(package: str, name: str, source: Path, root: Path) -> str | None:
    """Why a skill that a library declares cannot be used, or None."""
    if not NAME.fullmatch(name) or RESERVED.fullmatch(name):
        return f"{package}: «{name}» no es un nombre válido de habilidad; se omite"
    if not source.resolve().is_relative_to(root):
        return f"{package}/{name}: está fuera de la carpeta de librerías; se omite"
    if not source.is_dir() or not (source / "SKILL.md").is_file():
        return f"{package}/{name}: está declarada pero no está en disco; se omite"
    if any(_linked(p) for p in [source, *source.rglob("*")]):
        return f"{package}/{name}: contiene un enlace; se omite"
    return None


def discover(site_packages: Path) -> tuple[list[Skill], list[str]]:
    """Every skill the libraries installed in `site_packages` ship, by name, and what was skipped and why. It reads what each
    distribution declares it installed, so a skill is found with the name and version of the library it comes from."""
    root = site_packages.resolve()
    found: dict[str, Skill] = {}
    warnings: list[str] = []
    for dist in sorted(importlib.metadata.distributions(path=[str(site_packages)]), key=lambda d: (d.metadata["Name"] or "").lower()):
        package = dist.metadata["Name"] or "?"
        for entry in dist.files or []:
            parts = entry.parts
            if entry.name != "SKILL.md" or len(parts) < 4 or parts[-3] != "skills" or parts[-4] != ".agents":
                continue
            name = parts[-2]
            if ".." in parts:
                warnings.append(f"{package}/{name}: su ruta sale de la carpeta de librerías; se omite")
                continue
            source = Path(str(dist.locate_file(entry))).parent
            key = name.lower()              # Foo and foo are one folder on Windows and macOS
            problem = _problem(package, name, source, root)
            if problem is None and key in found:
                problem = f"{package}/{name}: {found[key].package} ya trae una habilidad con ese nombre; se omite"
            if problem:
                warnings.append(problem)
            else:
                found[key] = Skill(name, package, dist.version or "", source)
    return [found[k] for k in sorted(found)], warnings


def _entries(folder: Path) -> dict[str, bool]:
    """Everything under a folder by relative path, true for a file: folders count too, an empty one is a difference. The marker
    of a copy is not part of the skill."""
    return {p.relative_to(folder).as_posix(): p.is_file() and not _linked(p)
            for p in folder.rglob("*") if p.relative_to(folder).as_posix() != MARKER}


def _same(left: Path, right: Path) -> bool:
    """The same entries, and the files byte for byte (read in chunks, so a big file does not fill the memory)."""
    if any(_linked(p) for p in [right, *right.rglob("*")]):
        return False
    entries = _entries(left)
    if entries != _entries(right):
        return False
    return all(filecmp.cmp(left / rel, right / rel, shallow=False) for rel, is_file in entries.items() if is_file)


def status(skill: Skill, dest: Path) -> str:
    """What is in `dest` for this skill: nothing (`missing`), the copy the library ships now (`current`), an older copy of this command
    (`outdated`), or something that is not this command's (`conflict`: a folder without its marker that differs, a file, a link):
    somebody's own skill of that name, which is not replaced unless it is asked for."""
    copy = dest / skill.name
    if not copy.exists() and not _linked(copy):
        return MISSING
    if _linked(copy) or not copy.is_dir():
        return CONFLICT
    if _same(skill.source, copy):
        return CURRENT
    return OUTDATED if (copy / MARKER).is_file() else CONFLICT


def ensure_inside(dest: Path, root: Path) -> None:
    """Nothing is written outside the project, however `dest` was reached. No part of the path from the project down is a link
    (a link inside the project would be followed by the copy and by the delete, and could be swapped meanwhile)."""
    if not dest.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"{dest} está fuera de {root}: no se escribe nada ahí")
    probe = dest
    while probe != root and probe != probe.parent:
        if _linked(probe):
            raise ValueError(f"{probe} es un enlace: no se escribe a través de él")
        probe = probe.parent


def _remove(path: Path) -> None:
    """Removes a file, a link (the link itself, never what it points to) or a folder."""
    if path.is_junction():
        os.rmdir(path)                  # the junction itself: what it points to stays
    elif path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def install(skills: list[Skill], dest: Path, root: Path, force: bool = False) -> dict[str, str]:
    """Copies the skills that are missing or outdated into `dest`, replacing the old copy whole (a file the library dropped does
    not stay). The new copy is made apart and swapped in, and the old one is put back if the swap fails, so an interruption
    does not leave the skill missing. A skill of that name that is not this command's (`conflict`) is left as it is unless
    `force`. Every copy gets a marker that says where it came from. Returns what each one was before: `missing`, `outdated`,
    `current` (not touched, but marked if it was not) or `conflict`."""
    ensure_inside(dest, root)
    before = {s.name: status(s, dest) for s in skills}
    for skill in skills:
        state = before[skill.name]
        if state == CONFLICT and not force:
            continue
        if state == CURRENT:
            _mark(dest / skill.name, skill)       # a copy made by hand that is the same is adopted; a new version of the library, noted
            continue
        dest.mkdir(parents=True, exist_ok=True)
        ensure_inside(dest, root)
        target = dest / skill.name
        staging = Path(tempfile.mkdtemp(dir=dest, prefix=f".{skill.name}.copying-"))     # a name of its own: two runs do not meet
        backup = dest / f".{skill.name}.old-{uuid.uuid4().hex[:8]}"
        moved = False
        kept = False
        try:
            shutil.copytree(skill.source, staging, dirs_exist_ok=True)
            (staging / MARKER).write_text(_marker(skill), encoding="utf-8")
            if target.exists() or _linked(target):
                os.replace(target, backup)
                moved = True
            os.replace(staging, target)
        except BaseException:
            if moved and not (target.exists() or _linked(target)):
                try:
                    os.replace(backup, target)          # the old copy is back
                except OSError as again:
                    kept = True                         # it could not be put back: it is the only one left, so it is not deleted
                    raise OSError(f"No se pudo devolver la copia anterior de «{skill.name}»; se conserva en {backup}") from again
            raise
        finally:
            for leftover in (staging,) if kept else (staging, backup):
                try:
                    _remove(leftover)
                except OSError:
                    pass
    return before


def _mark(copy: Path, skill: Skill) -> None:
    """Writes the marker of a copy that is already the library's, when it has none or says another version. Never through a link."""
    if _linked(copy) or not copy.is_dir():
        return
    marker = copy / MARKER
    text = _marker(skill)
    try:
        if marker.is_file() and marker.read_text(encoding="utf-8") == text:
            return
    except OSError:
        pass
    marker.write_text(text, encoding="utf-8")


def retired(skills: list[Skill], dest: Path) -> list[str]:
    """The copies in `dest` that this command wrote (they have its marker) and that no installed library ships any more: they are not
    deleted, but they are not an up-to-date set either."""
    if not dest.is_dir() or _linked(dest):
        return []
    names = {s.name.lower() for s in skills}
    return [c.name for c in sorted(dest.iterdir())
            if not c.name.startswith(".") and c.name.lower() not in names and not _linked(c) and c.is_dir() and (c / MARKER).is_file()]


def _marker(skill: Skill) -> str:
    return json.dumps({"package": skill.package, "version": skill.version, "by": "uv run cli skills"})
