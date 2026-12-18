# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/camtrap-verify
"""The skills for coding agents that the installed libraries ship (`<package>/.agents/skills/<name>/SKILL.md`, with
its references), and their copy into the project's `.claude/skills/`. A development tool: it is what `uv run cli skills`
does, with no dependency of its own and nothing written outside the project."""
from __future__ import annotations

import importlib.metadata
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
CURRENT, OUTDATED, MISSING = "current", "outdated", "missing"


@dataclass(frozen=True)
class Skill:
    name: str
    package: str
    version: str
    source: Path          # the folder that holds SKILL.md


def site_packages_of(venv: Path) -> Path | None:
    """The folder of the libraries of a virtual environment (POSIX or Windows layout), or None."""
    for pattern in ("lib/python*/site-packages", "Lib/site-packages"):
        found = sorted(venv.glob(pattern))
        if found:
            return found[0]
    return None


def discover(site_packages: Path) -> tuple[list[Skill], list[str]]:
    """Every skill the libraries installed in `site_packages` ship, by name, and what was skipped and why. It reads what each
    distribution declares it installed, so a skill is found with the name and version of the library it comes from."""
    root = site_packages.resolve()
    found: dict[str, Skill] = {}
    warnings: list[str] = []
    for dist in sorted(importlib.metadata.distributions(path=[str(site_packages)]), key=lambda d: (d.metadata["Name"] or "").lower()):
        for entry in dist.files or []:
            parts = entry.parts
            if entry.name != "SKILL.md" or len(parts) < 4 or parts[-3] != "skills" or parts[-4] != ".agents" or ".." in parts:
                continue
            package, name = dist.metadata["Name"] or "?", parts[-2]
            source = Path(dist.locate_file(entry)).parent
            if not NAME.fullmatch(name):
                warnings.append(f"{package}: the name {name!r} is not a valid skill name, skipped")
            elif not source.resolve().is_relative_to(root):
                warnings.append(f"{package}/{name}: it is outside the libraries folder, skipped")
            elif any(p.is_symlink() for p in [source, *source.rglob("*")]):
                warnings.append(f"{package}/{name}: it holds a link, skipped")
            elif name in found:
                warnings.append(f"{package}/{name}: {found[name].package} ships a skill of that name already, skipped")
            else:
                found[name] = Skill(name, package, dist.version or "", source)
    return [found[n] for n in sorted(found)], warnings


def _tree(folder: Path) -> dict[str, bytes]:
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def status(skill: Skill, dest: Path) -> str:
    """Whether the copy in `dest` is there and is what the library ships now."""
    copy = dest / skill.name
    if not copy.is_dir():
        return MISSING
    return CURRENT if _tree(copy) == _tree(skill.source) else OUTDATED


def ensure_inside(dest: Path, root: Path) -> None:
    """Nothing is written outside the project, however `dest` was reached (a link, `..`)."""
    if not dest.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"{dest} is outside of {root}: nothing is written there")


def install(skills: list[Skill], dest: Path, root: Path) -> dict[str, str]:
    """Copies the skills that are missing or outdated into `dest` (replacing the old copy whole, so a file the library dropped does
    not stay). Returns what each one was: `missing`, `outdated` or `current` (not touched)."""
    ensure_inside(dest, root)
    before = {s.name: status(s, dest) for s in skills}
    for skill in skills:
        if before[skill.name] == CURRENT:
            continue
        dest.mkdir(parents=True, exist_ok=True)
        staging = dest / f".{skill.name}.copying"
        shutil.rmtree(staging, ignore_errors=True)
        shutil.copytree(skill.source, staging)
        shutil.rmtree(dest / skill.name, ignore_errors=True)
        staging.rename(dest / skill.name)
    return before
