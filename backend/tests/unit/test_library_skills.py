# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/camtrap-verify
"""The skills the libraries ship, and `uv run cli skills` that copies them into the project (#159)."""
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from camtrap_verify.shared import library_skills as ls
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # manage.py is in the root
import manage  # noqa: E402

runner = CliRunner()


def _library(site: Path, package: str, version: str, skills: dict[str, dict[str, str]]) -> None:
    """A library as pip leaves it: its folder, its dist-info and the RECORD that says what it installed."""
    record = []
    for name, files in skills.items():
        for relative, text in files.items():
            path = site / package / ".agents" / "skills" / name / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            record.append(f"{package}/.agents/skills/{name}/{relative},,")
    info = site / f"{package}-{version}.dist-info"
    info.mkdir(parents=True)
    (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {package}\nVersion: {version}\n", encoding="utf-8")
    (info / "RECORD").write_text("\n".join(record) + ("\n" if record else ""), encoding="utf-8")


@pytest.fixture
def site(tmp_path) -> Path:
    path = tmp_path / "venv" / "lib" / "python3.13" / "site-packages"
    path.mkdir(parents=True)
    _library(path, "alpha", "1.2.3", {"alpha": {"SKILL.md": "---\nname: alpha\n---\nuse alpha\n", "references/up.md": "upgrade"}})
    _library(path, "beta", "0.4", {"beta": {"SKILL.md": "---\nname: beta\n---\n"}})
    _library(path, "plain", "9", {})
    return path


def test_it_finds_the_skills_the_libraries_ship_with_their_name_and_version(site):
    found, warnings = ls.discover(site)
    assert [(s.name, s.package, s.version) for s in found] == [("alpha", "alpha", "1.2.3"), ("beta", "beta", "0.4")]
    assert warnings == []
    assert (found[0].source / "references" / "up.md").is_file()


def test_the_libraries_folder_of_an_environment_is_found_on_either_layout(tmp_path):
    (tmp_path / "posix" / "lib" / "python3.13" / "site-packages").mkdir(parents=True)
    (tmp_path / "windows" / "Lib" / "site-packages").mkdir(parents=True)
    assert ls.site_packages_of(tmp_path / "posix") == tmp_path / "posix" / "lib" / "python3.13" / "site-packages"
    assert ls.site_packages_of(tmp_path / "windows") == tmp_path / "windows" / "Lib" / "site-packages"
    assert ls.site_packages_of(tmp_path / "nothing") is None


def test_it_copies_what_is_missing_and_says_what_each_was(site, tmp_path):
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    found, _ = ls.discover(site)
    assert ls.install(found, dest, root) == {"alpha": ls.MISSING, "beta": ls.MISSING}
    assert (dest / "alpha" / "references" / "up.md").read_text() == "upgrade"
    assert ls.install(found, dest, root) == {"alpha": ls.CURRENT, "beta": ls.CURRENT}      # a second time touches nothing


def test_a_copy_that_differs_is_replaced_whole_and_a_file_the_library_dropped_does_not_stay(site, tmp_path):
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    found, _ = ls.discover(site)
    ls.install(found, dest, root)
    (dest / "alpha" / "SKILL.md").write_text("edited by hand")
    (dest / "alpha" / "old-file.md").write_text("from an older version")
    assert ls.status(found[0], dest) == ls.OUTDATED
    assert ls.install(found, dest, root)["alpha"] == ls.OUTDATED
    assert ls.status(found[0], dest) == ls.CURRENT
    assert not (dest / "alpha" / "old-file.md").exists()
    assert [p.name for p in dest.iterdir() if p.name.startswith(".")] == []                  # no staging folder left


def test_it_never_writes_outside_the_project_not_even_through_a_link(site, tmp_path):
    root = tmp_path / "project"
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (root / ".claude").mkdir(parents=True)
    (root / ".claude" / "skills").symlink_to(outside, target_is_directory=True)
    found, _ = ls.discover(site)
    with pytest.raises(ValueError, match="outside"):
        ls.install(found, root / ".claude" / "skills", root)
    with pytest.raises(ValueError):
        ls.install(found, root / ".." / "elsewhere", root)
    assert list(outside.iterdir()) == []


def test_a_skill_with_a_link_or_a_bad_name_or_a_name_taken_is_skipped_with_the_reason(tmp_path):
    site = tmp_path / "site-packages"
    site.mkdir()
    _library(site, "linked", "1", {"linked": {"SKILL.md": "x"}})
    secret = tmp_path / "secret.txt"
    secret.write_text("password")
    (site / "linked" / ".agents" / "skills" / "linked" / "leak.md").symlink_to(secret)
    (site / "linked-1.dist-info" / "RECORD").write_text("linked/.agents/skills/linked/SKILL.md,,\n")
    _library(site, "weird", "1", {"bad name": {"SKILL.md": "x"}})
    _library(site, "first", "1", {"shared": {"SKILL.md": "from first"}})
    _library(site, "second", "1", {"shared": {"SKILL.md": "from second"}})
    found, warnings = ls.discover(site)
    assert [(s.name, s.package) for s in found] == [("shared", "first")]
    joined = "\n".join(warnings)
    assert "holds a link" in joined and "not a valid skill name" in joined and "ships a skill of that name already" in joined


def test_a_record_that_points_out_of_the_libraries_folder_is_not_followed(tmp_path):
    site = tmp_path / "site-packages"
    site.mkdir()
    (tmp_path / "evil" / ".agents" / "skills" / "evil").mkdir(parents=True)
    (tmp_path / "evil" / ".agents" / "skills" / "evil" / "SKILL.md").write_text("x")
    info = site / "evil-1.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: evil\nVersion: 1\n")
    (info / "RECORD").write_text("../evil/.agents/skills/evil/SKILL.md,,\n")
    assert ls.discover(site) == ([], [])


# ── The command ──────────────────────────────────────────────────────────

@pytest.fixture
def project(tmp_path, monkeypatch) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    monkeypatch.setattr(manage, "ROOT_DIR", root)
    return root


def test_the_command_copies_the_skills_of_an_environment_into_the_project(site, project):
    answer = runner.invoke(manage.app, ["skills", "--venv", str(site.parents[2])])
    assert answer.exit_code == 0, answer.output
    assert "alpha" in answer.output and "copiada" in answer.output
    assert (project / ".claude" / "skills" / "alpha" / "SKILL.md").is_file()
    assert (project / ".claude" / "skills" / "beta" / "SKILL.md").is_file()


def test_check_changes_nothing_and_fails_while_a_skill_is_missing_or_outdated(site, project):
    venv = str(site.parents[2])
    answer = runner.invoke(manage.app, ["skills", "--check", "--venv", venv])
    assert answer.exit_code == 1 and "falta" in answer.output
    assert not (project / ".claude").exists()                                  # checking writes nothing
    runner.invoke(manage.app, ["skills", "--venv", venv])
    assert runner.invoke(manage.app, ["skills", "--check", "--venv", venv]).exit_code == 0
    (project / ".claude" / "skills" / "beta" / "SKILL.md").write_text("changed")
    answer = runner.invoke(manage.app, ["skills", "--check", "--venv", venv])
    assert answer.exit_code == 1 and "desactualizada" in answer.output


def test_the_command_says_so_when_no_library_ships_a_skill_or_the_environment_is_not_one(tmp_path, project):
    (tmp_path / "empty" / "lib" / "python3.13" / "site-packages").mkdir(parents=True)
    answer = runner.invoke(manage.app, ["skills", "--venv", str(tmp_path / "empty")])
    assert answer.exit_code == 0 and "Ninguna librería" in answer.output
    assert runner.invoke(manage.app, ["skills", "--venv", str(tmp_path / "nothing")]).exit_code == 1


def test_the_command_refuses_a_destination_that_leaves_the_project(site, project, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (project / ".claude").mkdir()
    (project / ".claude" / "skills").symlink_to(outside, target_is_directory=True)
    answer = runner.invoke(manage.app, ["skills", "--venv", str(site.parents[2])])
    assert answer.exit_code == 1 and "outside" in answer.output
    assert list(outside.iterdir()) == []
