# SPDX-FileCopyrightText: 2026 WildINTEL Project <https://wildintel.eu/>
# SPDX-License-Identifier: GPL-3.0-or-later
# Project: https://github.com/wildintelproject/camtrap-verify
"""The management CLI (manage.py): the source dump and the package and types commands."""
import sys
from pathlib import Path

from typer.testing import CliRunner

from camtrap_verify.entrypoints.cli import source_dump
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))   # manage.py is in the root
from manage import app  # noqa: E402

runner = CliRunner()


def _package(tmp_path: Path) -> Path:
    root = tmp_path / "pkg"
    (root / "sub" / "__pycache__").mkdir(parents=True)
    (root / "a.py").write_text("print('a')\n", encoding="utf-8")
    (root / "sub" / "b.py").write_text("x = 'ñ'\n", encoding="utf-8")
    (root / "sub" / "README.md").write_text("# Sub\n", encoding="utf-8")
    (root / "sub" / "__pycache__" / "b.cpython-312.pyc").write_bytes(b"\x00\x01")
    (root / "image.bin").write_bytes(b"\xff\xfe\x00\x80")
    return root


def test_it_has_every_text_file_with_its_name_and_no_compiled_or_binary_ones(tmp_path):
    (text,) = source_dump.build_parts(_package(tmp_path))
    assert [line for line in text.splitlines() if line.startswith("FILE:")] == [
        "FILE: pkg/a.py", "FILE: pkg/sub/README.md", "FILE: pkg/sub/b.py",
    ]
    assert "print('a')" in text and "x = 'ñ'" in text
    assert "pyc" not in text and "image.bin" not in text


def test_no_part_goes_over_the_limit_and_nothing_is_lost(tmp_path):
    root = tmp_path / "pkg"
    root.mkdir()
    for n in range(12):
        (root / f"m{n:02d}.py").write_text(f"# {n}\n" + "x = 1\n" * 40, encoding="utf-8")
    one = "".join(source_dump.build_parts(root))
    parts = source_dump.build_parts(root, 1000)
    assert len(parts) > 1
    assert all(len(p.encode("utf-8")) <= 1000 for p in parts)
    assert "".join(parts) == one
    # a file goes whole into a part when it fits: none of them is cut
    assert all(f"# {n}\n" in "".join(parts) for n in range(12))
    assert sum(p.count("FILE:") for p in parts) == 12


def test_a_file_over_the_limit_is_cut_at_line_ends(tmp_path):
    root = tmp_path / "pkg"
    root.mkdir()
    lines = [f"line_{n} = {n}\n" for n in range(200)]
    (root / "big.py").write_text("".join(lines), encoding="utf-8")
    parts = source_dump.build_parts(root, 700)
    assert len(parts) > 1 and all(len(p.encode("utf-8")) <= 700 for p in parts)
    body = "".join(line for p in parts for line in p.splitlines(keepends=True) if line.startswith("line_"))
    assert body == "".join(lines)
    assert "FILE: pkg/big.py (part 2)" in "".join(parts)


def test_a_single_line_longer_than_the_limit_is_cut_too(tmp_path):
    root = tmp_path / "pkg"
    root.mkdir()
    (root / "wide.py").write_text("x = '" + "ñ" * 2000 + "'\n", encoding="utf-8")
    parts = source_dump.build_parts(root, 600)
    assert len(parts) > 1 and all(len(p.encode("utf-8")) <= 600 for p in parts)
    assert "".join(parts).count("ñ") == 2000


def test_the_parts_are_named_in_order(tmp_path):
    out = tmp_path / "out" / "source.txt"
    assert source_dump.part_names(out, 1) == [out]
    assert [p.name for p in source_dump.part_names(out, 3)] == ["source-001.txt", "source-002.txt", "source-003.txt"]


def test_the_command_writes_one_file_or_several(tmp_path):
    one = tmp_path / "all" / "source.txt"
    result = runner.invoke(app, ["dump-source", "-o", str(one)])
    assert result.exit_code == 0, result.output
    assert "FILE: camtrap_verify/entrypoints/cli/source_dump.py" in one.read_text(encoding="utf-8")

    parts = tmp_path / "parts" / "src.txt"
    result = runner.invoke(app, ["dump-source", "-o", str(parts), "--split", "--max-kb", "100"])
    assert result.exit_code == 0, result.output
    written = sorted(parts.parent.glob("src-*.txt"))
    assert len(written) > 1 and not parts.exists()
    assert all(p.stat().st_size <= 100 * 1024 for p in written)
    assert "".join(p.read_text(encoding="utf-8") for p in written) == one.read_text(encoding="utf-8")


def test_the_macos_package_is_only_built_on_a_mac(monkeypatch):
    monkeypatch.setattr("manage.sys.platform", "linux")
    result = runner.invoke(app, ["package", "build", "--format", "macos"])
    assert result.exit_code == 1 and "macos no se puede construir" in result.output


def test_auto_picks_the_format_of_the_system(monkeypatch):
    built = []
    monkeypatch.setattr("manage.sys.platform", "darwin")
    monkeypatch.setattr("manage._build_macos", built.append)
    result = runner.invoke(app, ["package", "build", "--format", "auto", "--version", "1.2.3"])
    assert result.exit_code == 0, result.output
    assert built == ["1.2.3"]
    monkeypatch.setattr("manage.sys.platform", "freebsd")
    assert runner.invoke(app, ["package", "build", "--format", "auto"]).exit_code == 1


def test_frontend_types_makes_the_openapi_and_then_the_types(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr("manage._npm", lambda *args: calls.append(args))
    monkeypatch.setattr("camtrap_verify.web.openapi.FILE", tmp_path / "openapi.json")
    result = runner.invoke(app, ["frontend", "types"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "openapi.json").read_text(encoding="utf-8").startswith("{")
    assert calls == [("run", "api:types")]


def test_the_native_builds_use_the_arguments_of_the_release(monkeypatch, tmp_path):
    import manage
    ran, npm = [], []
    monkeypatch.setattr(manage, "_npm", lambda *a: npm.append(a))
    monkeypatch.setattr(manage, "_run", lambda *a, **k: ran.append((a, k)))
    monkeypatch.setattr(manage, "BACKEND_DIR", tmp_path)
    monkeypatch.setattr(manage, "SRC_DIR", tmp_path)
    built = manage._pyinstaller_onefile("1.2.3")
    (args, kwargs), = ran
    assert npm == [("run", "build")] and kwargs["cwd"] == tmp_path
    for needed in ("--onefile", "--copy-metadata", "--add-data", "frontend/dist:static", "httpx", "platformdirs"):
        assert needed in args
    assert built.name in ("camtrap-verify", "camtrap-verify.exe")
    assert not (tmp_path / "_version.py").exists()          # written for the build, not left behind


def test_the_windows_package_is_only_built_on_windows(monkeypatch):
    monkeypatch.setattr("manage.sys.platform", "linux")
    result = runner.invoke(app, ["package", "build", "--format", "windows"])
    assert result.exit_code == 1 and "windows no se puede construir" in result.output


def test_all_builds_what_the_system_can(monkeypatch):
    built = []
    monkeypatch.setattr("manage._build_windows_native", lambda v: built.append(("windows", v)))
    monkeypatch.setattr("manage._build_macos", lambda v: built.append(("macos", v)))
    monkeypatch.setattr("manage._build_linux_package", lambda f, v: built.append((f, v)))
    monkeypatch.setattr("manage._build_appimage", lambda v: built.append(("appimage", v)))
    for platform_name in ("win32", "darwin", "linux"):
        built.clear()
        monkeypatch.setattr("manage.sys.platform", platform_name)
        assert runner.invoke(app, ["package", "build", "--version", "1.0.0"]).exit_code == 0
        assert [b[0] for b in built] == {"win32": ["windows"], "darwin": ["macos"],
                                         "linux": ["deb", "rpm", "appimage"]}[platform_name]
