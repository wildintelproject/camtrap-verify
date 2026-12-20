# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/camtrap-verify
"""The skills the libraries ship, and `uv run cli skills` that copies them into the project (#159)."""
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from camtrap_verify.entrypoints.cli import library_skills as ls
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # manage.py is in the root
import manage  # noqa: E402

runner = CliRunner()


def _link(link: Path, target: Path, directory: bool = False) -> None:
    try:
        link.symlink_to(target, target_is_directory=directory)
    except OSError:
        pytest.skip("this system does not allow symbolic links")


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
    _link(root / ".claude" / "skills", outside, True)
    found, _ = ls.discover(site)
    with pytest.raises(ValueError, match="fuera de"):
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
    _link(site / "linked" / ".agents" / "skills" / "linked" / "leak.md", secret)
    (site / "linked-1.dist-info" / "RECORD").write_text("linked/.agents/skills/linked/SKILL.md,,\n")
    _library(site, "weird", "1", {"bad name": {"SKILL.md": "x"}})
    _library(site, "first", "1", {"shared": {"SKILL.md": "from first"}})
    _library(site, "second", "1", {"shared": {"SKILL.md": "from second"}})
    found, warnings = ls.discover(site)
    assert [(s.name, s.package) for s in found] == [("shared", "first")]
    joined = "\n".join(warnings)
    assert "contiene un enlace" in joined and "nombre válido" in joined and "ya trae una habilidad" in joined


def test_a_record_that_points_out_of_the_libraries_folder_is_not_followed(tmp_path):
    site = tmp_path / "site-packages"
    site.mkdir()
    (tmp_path / "evil" / ".agents" / "skills" / "evil").mkdir(parents=True)
    (tmp_path / "evil" / ".agents" / "skills" / "evil" / "SKILL.md").write_text("x")
    info = site / "evil-1.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: evil\nVersion: 1\n")
    (info / "RECORD").write_text("../evil/.agents/skills/evil/SKILL.md,,\n")
    found, warnings = ls.discover(site)
    assert found == [] and len(warnings) == 1 and "sale de la carpeta" in warnings[0]


def test_a_file_or_a_link_where_the_copy_goes_is_somebodys_own_and_is_left_unless_forced_and_never_followed(site, tmp_path):
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    dest.mkdir(parents=True)
    secret = tmp_path / "secret"
    secret.mkdir()
    (secret / "keep.txt").write_text("keep")
    (dest / "alpha").write_text("a file where the folder goes")
    _link(dest / "beta", secret, True)                                       # e.g. a skill kept in a dotfiles repository
    found, _ = ls.discover(site)
    assert {s.name: ls.status(s, dest) for s in found} == {"alpha": ls.CONFLICT, "beta": ls.CONFLICT}
    assert ls.install(found, dest, root) == {"alpha": ls.CONFLICT, "beta": ls.CONFLICT}
    assert (dest / "alpha").read_text() == "a file where the folder goes" and (dest / "beta").is_symlink()    # not touched
    ls.install(found, dest, root, force=True)
    assert (dest / "alpha").is_dir() and (dest / "beta").is_dir() and not (dest / "beta").is_symlink()
    assert (secret / "keep.txt").read_text() == "keep"                         # what the link pointed to is untouched
    assert {s.name: ls.status(s, dest) for s in found} == {"alpha": ls.CURRENT, "beta": ls.CURRENT}


def test_a_skill_of_the_same_name_written_by_hand_is_not_replaced_unless_forced(site, tmp_path):
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    (dest / "alpha").mkdir(parents=True)
    (dest / "alpha" / "SKILL.md").write_text("my own notes")
    (dest / "alpha" / "mine.md").write_text("more of mine")
    found, _ = ls.discover(site)
    assert ls.status(found[0], dest) == ls.CONFLICT
    ls.install(found, dest, root)
    assert (dest / "alpha" / "SKILL.md").read_text() == "my own notes" and (dest / "alpha" / "mine.md").exists()
    assert (dest / "beta" / "SKILL.md").is_file()                              # the others are copied all the same
    ls.install(found, dest, root, force=True)
    assert (dest / "alpha" / "SKILL.md").read_text().startswith("---") and not (dest / "alpha" / "mine.md").exists()


def test_every_copy_says_where_it_came_from_and_a_copy_made_by_hand_that_is_the_same_is_adopted(site, tmp_path):
    import json
    import shutil
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    found, _ = ls.discover(site)
    ls.install(found, dest, root)
    assert json.loads((dest / "alpha" / ls.MARKER).read_text())["package"] == "alpha"
    assert json.loads((dest / "alpha" / ls.MARKER).read_text())["version"] == "1.2.3"
    (dest / "alpha" / ls.MARKER).unlink()                                      # as a copy made by hand: the same, no marker
    shutil.rmtree(dest / "beta")
    shutil.copytree(found[1].source, dest / "beta")
    assert ls.status(found[0], dest) == ls.CURRENT and ls.status(found[1], dest) == ls.CURRENT     # the marker is not part of the skill
    ls.install(found, dest, root)
    assert (dest / "alpha" / ls.MARKER).is_file() and (dest / "beta" / ls.MARKER).is_file()        # adopted
    (found[0].source / "SKILL.md").write_text("the library changed it")
    assert ls.status(found[0], dest) == ls.OUTDATED                            # and now it is replaced without --force
    ls.install(found, dest, root)
    assert (dest / "alpha" / "SKILL.md").read_text() == "the library changed it"


def test_the_libraries_folder_of_a_venv_is_the_one_of_its_python_not_the_first_by_name(tmp_path):
    venv = tmp_path / "venv"
    for version in ("3.12", "3.13", "3.14"):
        (venv / "lib" / f"python{version}" / "site-packages").mkdir(parents=True)
    assert ls.site_packages_of(venv) == venv / "lib" / "python3.14" / "site-packages"       # no cfg: the newest
    (venv / "pyvenv.cfg").write_text("home = /usr/bin\nversion_info = 3.13.5.final.0\n")
    assert ls.site_packages_of(venv) == venv / "lib" / "python3.13" / "site-packages"
    (venv / "pyvenv.cfg").write_text("home = /usr/bin\nversion = 3.12.1\n")
    assert ls.site_packages_of(venv) == venv / "lib" / "python3.12" / "site-packages"
    (venv / "pyvenv.cfg").write_text("version = 3.9.1\n")                   # one it does not have: the newest
    assert ls.site_packages_of(venv) == venv / "lib" / "python3.14" / "site-packages"


def test_a_link_inside_the_copy_makes_it_outdated_and_what_it_points_to_is_not_read(site, tmp_path):
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    found, _ = ls.discover(site)
    ls.install(found, dest, root)
    secret = tmp_path / "secret.txt"
    secret.write_text("password")
    _link(dest / "alpha" / "leak.md", secret)
    assert ls.status(found[0], dest) == ls.OUTDATED
    ls.install(found, dest, root)
    assert not (dest / "alpha" / "leak.md").exists() and secret.read_text() == "password"


def test_a_link_anywhere_in_the_path_to_the_destination_is_refused_even_if_it_stays_inside_the_project(site, tmp_path):
    root = tmp_path / "project"
    (root / "real").mkdir(parents=True)
    _link(root / ".claude", root / "real", True)
    found, _ = ls.discover(site)
    with pytest.raises(ValueError, match="enlace"):
        ls.install(found, root / ".claude" / "skills", root)


def test_an_empty_folder_is_a_difference_too(site, tmp_path):
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    found, _ = ls.discover(site)
    ls.install(found, dest, root)
    (dest / "alpha" / "extra-empty").mkdir()
    assert ls.status(found[0], dest) == ls.OUTDATED
    (site / "alpha" / ".agents" / "skills" / "alpha" / "empty").mkdir()
    ls.install(found, dest, root)
    assert (dest / "alpha" / "empty").is_dir() and not (dest / "alpha" / "extra-empty").exists()
    assert ls.status(found[0], dest) == ls.CURRENT


def test_a_swap_that_fails_puts_the_old_copy_back(site, tmp_path, monkeypatch):
    import os
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    found, _ = ls.discover(site)
    ls.install(found, dest, root)
    (dest / "alpha" / "SKILL.md").write_text("the old copy")
    real = os.replace
    calls = []

    def failing(source, target):
        calls.append(target)
        if len(calls) == 2:                  # the first moves the old copy aside, the second would put the new one in
            raise OSError("disk trouble")
        return real(source, target)
    monkeypatch.setattr(os, "replace", failing)
    with pytest.raises(OSError, match="disk trouble"):
        ls.install([found[0]], dest, root)
    monkeypatch.undo()
    assert (dest / "alpha" / "SKILL.md").read_text() == "the old copy"           # not missing
    assert [p.name for p in dest.iterdir() if p.name.startswith(".")] == []      # no staging or backup left


def test_a_skill_declared_but_not_on_disk_is_never_a_skill(tmp_path):
    site = tmp_path / "site-packages"
    site.mkdir()
    _library(site, "ghost", "1", {"ghost": {"SKILL.md": "x"}})
    (site / "ghost" / ".agents" / "skills" / "ghost" / "SKILL.md").unlink()
    assert ls.discover(site)[0] == []           # importlib.metadata drops the files that are not there; discover checks again anyway
    # and the check of its own, for what the standard library lets through: SKILL.md that is a folder, not a file
    (site / "ghost" / ".agents" / "skills" / "ghost" / "SKILL.md").mkdir()
    found, warnings = ls.discover(site)
    assert found == []


@pytest.mark.parametrize("name", ["CON", "con", "nul.txt", "COM1", "LPT9"])
def test_a_name_that_windows_cannot_create_is_skipped(tmp_path, name):
    # no folder of that name is made (Windows could not): the rule is asked directly
    assert "nombre válido" in ls._problem("win", name, tmp_path / name, tmp_path)


def test_two_names_that_differ_only_in_case_are_one_skill(tmp_path):
    site = tmp_path / "site-packages"
    site.mkdir()
    _library(site, "first", "1", {"Shared": {"SKILL.md": "a"}})
    _library(site, "second", "1", {"shared": {"SKILL.md": "b"}})
    found, warnings = ls.discover(site)
    assert [(s.name, s.package) for s in found] == [("Shared", "first")]
    assert any("ya trae una habilidad" in w for w in warnings)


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


def test_the_command_does_not_touch_a_skill_of_the_same_name_that_is_not_its_own_and_says_so(site, project):
    venv = str(site.parents[2])
    (project / ".claude" / "skills" / "alpha").mkdir(parents=True)
    (project / ".claude" / "skills" / "alpha" / "SKILL.md").write_text("mine")
    answer = runner.invoke(manage.app, ["skills", "--venv", venv])
    assert answer.exit_code == 1 and "no la copió este comando" in answer.output and "--force" in answer.output
    assert (project / ".claude" / "skills" / "alpha" / "SKILL.md").read_text() == "mine"
    assert (project / ".claude" / "skills" / "beta" / "SKILL.md").is_file()
    answer = runner.invoke(manage.app, ["skills", "--check", "--venv", venv])
    assert answer.exit_code == 1
    forced = runner.invoke(manage.app, ["skills", "--force", "--venv", venv])
    assert forced.exit_code == 0 and "sustituida" in forced.output
    assert runner.invoke(manage.app, ["skills", "--check", "--venv", venv]).exit_code == 0


def test_the_command_says_so_when_no_library_ships_a_skill_or_the_environment_is_not_one(tmp_path, project):
    (tmp_path / "empty" / "lib" / "python3.13" / "site-packages").mkdir(parents=True)
    answer = runner.invoke(manage.app, ["skills", "--venv", str(tmp_path / "empty")])
    assert answer.exit_code == 0 and "Ninguna librería" in answer.output
    missing = runner.invoke(manage.app, ["skills", "--venv", str(tmp_path / "nothing")])
    assert missing.exit_code == 1 and "No encuentro las librerías de" in missing.output


def test_check_refuses_a_destination_that_leaves_the_project_too(site, project, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    runner.invoke(manage.app, ["skills", "--venv", str(site.parents[2])])
    import shutil
    shutil.copytree(project / ".claude" / "skills", outside, dirs_exist_ok=True)       # a copy that matches, but outside
    shutil.rmtree(project / ".claude" / "skills")
    _link(project / ".claude" / "skills", outside, True)
    answer = runner.invoke(manage.app, ["skills", "--check", "--venv", str(site.parents[2])])
    assert answer.exit_code == 1 and ("fuera de" in answer.output or "enlace" in answer.output)      # not "current"


def test_the_command_refuses_a_destination_that_leaves_the_project(site, project, tmp_path):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (project / ".claude").mkdir()
    _link(project / ".claude" / "skills", outside, True)
    answer = runner.invoke(manage.app, ["skills", "--venv", str(site.parents[2])])
    assert answer.exit_code == 1 and ("fuera de" in answer.output or "enlace" in answer.output)
    assert list(outside.iterdir()) == []


def test_a_copy_whose_old_version_cannot_be_put_back_is_kept_and_its_place_said(site, tmp_path, monkeypatch):
    import os
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    found, _ = ls.discover(site)
    ls.install(found, dest, root)
    (dest / "alpha" / "SKILL.md").write_text("the old copy")
    (dest / "alpha" / ls.MARKER).write_text("{}")
    real = os.replace
    calls = []

    def failing(source, target):
        calls.append(target)
        if len(calls) >= 2:                 # the new copy does not go in, and the old one cannot come back either
            raise OSError("disk trouble")
        return real(source, target)
    monkeypatch.setattr(os, "replace", failing)
    with pytest.raises(OSError, match="se conserva en"):
        ls.install([found[0]], dest, root)
    monkeypatch.undo()
    kept = [p for p in dest.iterdir() if p.name.startswith(".alpha.old-")]
    assert len(kept) == 1 and (kept[0] / "SKILL.md").read_text() == "the old copy"      # the only copy left is not deleted


def test_a_new_version_of_the_library_with_the_same_files_updates_the_marker(site, tmp_path):
    import json
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    found, _ = ls.discover(site)
    ls.install(found, dest, root)
    newer = [ls.Skill(s.name, s.package, "2.0.0", s.source) for s in found]
    assert [ls.status(s, dest) for s in newer] == [ls.CURRENT, ls.CURRENT]
    ls.install(newer, dest, root)
    assert json.loads((dest / "alpha" / ls.MARKER).read_text())["version"] == "2.0.0"


def test_a_junction_is_a_link_and_is_not_written_through(site, tmp_path, monkeypatch):
    from pathlib import Path
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    found, _ = ls.discover(site)
    ls.install(found, dest, root)
    (dest / "alpha" / ls.MARKER).unlink()                            # as a copy made by hand that is the same
    real = Path.is_junction
    monkeypatch.setattr(Path, "is_junction", lambda self: self == dest / "alpha" or real(self))     # Windows says so of this one
    assert ls.status(found[0], dest) == ls.CONFLICT
    ls.install(found, dest, root)
    assert not (dest / "alpha" / ls.MARKER).exists()                 # nothing was written through it
    with pytest.raises(ValueError, match="enlace"):
        ls.ensure_inside(dest / "alpha", root)


def test_a_copy_that_no_library_ships_any_more_is_said_and_makes_check_fail(site, tmp_path):
    root = tmp_path / "project"
    dest = root / ".claude" / "skills"
    found, _ = ls.discover(site)
    ls.install(found, dest, root)
    (dest / "gone").mkdir()
    (dest / "gone" / "SKILL.md").write_text("x")
    (dest / "gone" / ls.MARKER).write_text("{}")                      # this command wrote it
    (dest / "mine").mkdir()
    (dest / "mine" / "SKILL.md").write_text("mine")                   # somebody's own: not this command's business
    assert ls.retired(found, dest) == ["gone"]
    assert ls.retired([], dest) == ["alpha", "beta", "gone"]          # nothing shipped at all: all of them are
    assert (dest / "gone").is_dir()                                   # and nothing is deleted


def test_the_command_says_a_retired_copy_and_check_fails_while_one_is_left(site, project, tmp_path):
    venv = str(site.parents[2])
    runner.invoke(manage.app, ["skills", "--venv", venv])
    gone = project / ".claude" / "skills" / "gone"
    gone.mkdir()
    (gone / "SKILL.md").write_text("x")
    (gone / ls.MARKER).write_text("{}")
    installed = runner.invoke(manage.app, ["skills", "--venv", venv])
    assert installed.exit_code == 0 and "gone" in installed.output and "ninguna librería instalada la trae ya" in installed.output
    checked = runner.invoke(manage.app, ["skills", "--check", "--venv", venv])
    assert checked.exit_code == 1 and "gone" in checked.output
    (tmp_path / "empty" / "lib" / "python3.13" / "site-packages").mkdir(parents=True)          # nothing shipped: still looks at the copies
    assert runner.invoke(manage.app, ["skills", "--check", "--venv", str(tmp_path / "empty")]).exit_code == 1
    assert gone.is_dir()                                                                        # never deleted
