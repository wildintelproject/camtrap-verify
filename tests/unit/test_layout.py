# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/camtrap-verify
"""The layout of the repository: the package is the one setuptools installs, and nothing names a folder that is gone (#175)."""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# What the repository was before it was flattened (backend/src -> src), and what its builds still took from there.
GONE = ('"backend" / "src"', "working-directory: backend", "../frontend/dist", "cd backend")
FILES = ("manage.py", ".github/workflows/release.yml", "examples/simulate_random_example.py", "tools/screenshots/capture.py",
         "Dockerfile.build", "setup.sh", "setup.ps1")


def test_setuptools_installs_the_package_that_is_in_src():
    """Without it, ``uv run cli`` runs in an environment that does not have ``camtrap_verify``."""
    tool = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]
    assert tool["packages"]["find"]["where"] == ["src"]
    # manage.py (the module of ``uv run cli``) stays at the root, so the package is mapped to its folder on its own
    assert tool["package-dir"] == {"": ".", "camtrap_verify": "src/camtrap_verify"} and tool["py-modules"] == ["manage"]
    assert (ROOT / "src" / "camtrap_verify" / "__init__.py").is_file()


def test_nothing_that_builds_or_runs_the_app_names_the_folder_that_is_gone():
    wrong = {f: [g for g in GONE if g in (ROOT / f).read_text(encoding="utf-8")] for f in FILES if (ROOT / f).is_file()}
    assert not {f: g for f, g in wrong.items() if g}, wrong
