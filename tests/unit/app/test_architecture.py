"""The layers of the modules keep to themselves — checked on the imports of their files.

- The domain of a module has no framework and nothing of an adapter.
- Its use cases use its domain only.
- A module uses another only through its domain, and needs nothing of the entry points.
- Only the wiring chooses adapters.
- shared/ is what every part may use: it needs nothing of the rest of the app.

entrypoints/ are the ways into the app (the API) and where it is put together; web/ is the server that hosts the API.
"""
import ast
import re
from pathlib import Path

import pytest

PACKAGE = "camtrap_verify"
SRC = Path(__file__).resolve().parents[3] / "src" / PACKAGE
FRAMEWORKS = ("PIL", "dishka", "fastapi", "frictionless", "httpx", "platformdirs", "pydantic", "pydantic_settings",
              "rich", "starlette", "trapper_client", "typer", "uvicorn")
# the server that hosts the API: modules and shared code know nothing of it
SERVER = ("web",)


def _imports(path: Path) -> set[str]:
    """What a file imports, by absolute name (the package uses no relative imports)."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert not node.level, f"{path} has a relative import"
            names.add(node.module or "")
            names |= {f"{node.module}.{a.name}" for a in node.names}
    return names


def _files(pattern: str) -> list[Path]:
    return sorted(SRC.glob(pattern))


def _modules() -> list[Path]:
    return [p for p in _files("modules/*") if p.is_dir() and p.name != "__pycache__"]


def _name(path: Path) -> str:
    return str(path.relative_to(SRC))


def _of_the_app(name: str, *folders: str) -> bool:
    return name.startswith(tuple(f"{PACKAGE}.{f}." for f in folders)) or name in {f"{PACKAGE}.{f}" for f in folders}


CORE = _files("modules/*/domain/**/*.py") + _files("modules/*/application/**/*.py")


@pytest.mark.parametrize("path", CORE, ids=_name)
def test_the_domain_and_the_use_cases_know_no_framework_and_no_adapter(path: Path):
    wrong = {i for i in _imports(path)
             if i.split(".")[0] in FRAMEWORKS or ".infrastructure" in i or _of_the_app(i, *SERVER, "entrypoints")}
    if "domain" in path.parts:
        wrong |= {i for i in _imports(path) if ".application" in i}
    assert not wrong, f"{_name(path)} imports {sorted(wrong)}"


@pytest.mark.parametrize("path", _files("modules/*/infrastructure/**/*.py"), ids=_name)
def test_an_adapter_does_not_use_the_use_cases(path: Path):
    assert not [i for i in _imports(path) if ".application" in i], _name(path)


@pytest.mark.parametrize("path", _files("modules/*/domain/**/*.py"), ids=_name)
def test_the_domain_does_not_touch_the_system(path: Path):
    wrong = {i.split(".")[0] for i in _imports(path)} & {"shutil", "subprocess", "tempfile", "zipfile"}
    assert not wrong, f"{_name(path)} imports {sorted(wrong)}"


@pytest.mark.parametrize("path", _files("modules/*/domain/**/*.py"), ids=_name)
def test_the_domain_reads_and_writes_only_through_its_ports(path: Path):
    direct = {"open", "read_text", "read_bytes", "write_text", "write_bytes", "read_csv", "to_csv", "mkdir",
              "unlink", "iterdir", "rglob"}
    called = [f"{n.lineno}: {name}" for n in ast.walk(ast.parse(path.read_text())) if isinstance(n, ast.Call)
              if (name := getattr(n.func, "attr", getattr(n.func, "id", ""))) in direct]
    assert not called, f"{_name(path)} touches files itself at {called}"


@pytest.mark.parametrize("path", _files("entrypoints/api/*.py"), ids=_name)
def test_a_router_does_no_work_of_its_own(path: Path):
    wrong = {i.split(".")[0] for i in _imports(path)} & {"os", "pathlib", "shutil", "subprocess", "tempfile",
                                                         "zipfile", "pandas", "numpy"}
    assert not wrong, f"{_name(path)} imports {sorted(wrong)}"


@pytest.mark.parametrize("path", CORE, ids=_name)
def test_public_functions_are_annotated(path: Path):
    missing = []
    body = ast.parse(path.read_text()).body                      # not the helpers inside a function
    methods = [m for c in body if isinstance(c, ast.ClassDef) for m in c.body]
    for node in body + methods:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            if node.returns is None or any(a.annotation is None and a.arg not in ("self", "cls") for a in args):
                missing.append(f"{node.lineno}: {node.name}")
    assert not missing, f"{_name(path)} leaves types out at {missing}"


@pytest.mark.parametrize("path", CORE, ids=_name)
def test_the_contracts_say_their_types(path: Path):
    assert "typing.Any" not in _imports(path), f"{_name(path)} uses Any"


@pytest.mark.parametrize("path", _files("modules/*/domain/ports.py"), ids=_name)
def test_the_ports_name_their_shapes(path: Path):
    """A bare ``dict``, ``list``, ``set`` or ``tuple`` says nothing of what is passed."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    annotations = [n.annotation for n in ast.walk(tree) if isinstance(n, (ast.arg, ast.AnnAssign)) and n.annotation]
    annotations += [n.returns for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.returns]
    keyed = {id(n.value) for a in annotations for n in ast.walk(a) if isinstance(n, ast.Subscript)}
    bare = [n.lineno for a in annotations for n in ast.walk(a)
            if isinstance(n, ast.Name) and n.id in {"dict", "list", "set", "tuple"} and id(n) not in keyed]
    assert not bare, f"{_name(path)} has a bare container at lines {bare}"


# What reaches the disk or the home folder, and no port has a method called so
DISK = {"read_text", "write_text", "read_bytes", "write_bytes", "mkdir", "unlink", "rmdir", "touch", "iterdir", "rglob",
        "stat", "expanduser", "home", "cwd", "samefile"}
# Names a path and a port share: allowed only when asked of a port
ASKED_OF_A_PORT = {"exists", "is_file", "is_dir", "resolve", "glob"}
PORT = re.compile(r"self\._\w+|decisions|resolver|d")
PURE_OS = {"os.path", "os.path.normcase", "os.path.splitext"}       # work on the text of a path only


@pytest.mark.parametrize("path", CORE, ids=_name)
def test_the_domain_and_the_use_cases_leave_the_disk_to_the_ports(path: Path):
    wrong = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
            wrong.add("open()")
        if not isinstance(node, ast.Attribute):
            continue
        said, receiver = ast.unparse(node), ast.unparse(node.value)
        if said.startswith("os.") and said not in PURE_OS:
            wrong.add(said)
        elif node.attr in DISK or (node.attr in ASKED_OF_A_PORT and not PORT.fullmatch(receiver)):
            wrong.add(said)
    assert not wrong, f"{_name(path)} reaches the system: {sorted(wrong)}"


@pytest.mark.parametrize("path", _files("modules/**/*.py"), ids=_name)
def test_a_module_needs_nothing_outside_the_modules(path: Path):
    wrong = {i for i in _imports(path) if _of_the_app(i, *SERVER, "entrypoints")}
    assert not wrong, f"{_name(path)} imports {sorted(wrong)}"


@pytest.mark.parametrize("path", _files("modules/*/**/*.py"), ids=_name)
def test_a_module_uses_another_only_through_its_domain(path: Path):
    own = path.relative_to(SRC / "modules").parts[0]
    others = [i.split(".") for i in _imports(path) if i.startswith(f"{PACKAGE}.modules.")]
    wrong = [".".join(p) for p in others if p[2] != own and p[3:4] != ["domain"]]
    assert not wrong, f"{_name(path)} imports {wrong}"


@pytest.mark.parametrize("path", [p for p in sorted(SRC.rglob("*.py"))
                                  if p.relative_to(SRC).parts[0] != "modules" and "wiring" not in p.parts], ids=_name)
def test_only_the_wiring_chooses_adapters(path: Path):
    wrong = {i for i in _imports(path)
             if i.startswith(f"{PACKAGE}.modules.") and (".infrastructure" in i or ".application" in i)
             and not i.split(".infrastructure.")[-1].startswith("api_schemas")}
    assert not wrong, f"{_name(path)} imports {sorted(wrong)}"


@pytest.mark.parametrize("module", _modules(), ids=_name)
def test_a_module_has_its_layers_and_its_readme_says_its_contract(module: Path):
    assert all((module / layer).is_dir() for layer in ("domain", "application", "infrastructure"))
    readme = (module / "README.md").read_text(encoding="utf-8")
    ports = ast.parse((module / "domain" / "ports.py").read_text(encoding="utf-8"))
    operations = [f.name for c in ports.body if isinstance(c, ast.ClassDef) and c.name.endswith("Service")
                  for f in c.body if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))]
    assert operations and not [o for o in operations if f"`{o}`" not in readme]


@pytest.mark.parametrize("path", _files("shared/**/*.py"), ids=_name)
def test_the_shared_code_needs_nothing_of_the_rest_of_the_app(path: Path):
    wrong = {i for i in _imports(path) if _of_the_app(i, *SERVER, "entrypoints", "modules")}
    assert not wrong, f"{_name(path)} imports {sorted(wrong)}"


@pytest.mark.parametrize("path", CORE, ids=_name)
def test_the_core_does_not_use_the_shared_infrastructure(path: Path):
    wrong = {i for i in _imports(path) if _of_the_app(i, "shared.infrastructure")}
    assert not wrong, f"{_name(path)} imports {sorted(wrong)}"


def _all_imports(path: Path) -> set[str]:
    """What a file imports, and what the files of `shared` it imports import in turn."""
    seen, left, found = set(), [path], set()
    while left:
        for name in _imports(left.pop()):
            found.add(name)
            parts = name.split(".")
            if parts[:2] == [PACKAGE, "shared"] and len(parts) > 2 and name not in seen:
                seen.add(name)
                left.extend(_files("/".join(parts[1:]) + ".py"))
    return found


@pytest.mark.parametrize("path", CORE, ids=_name)
def test_the_core_receives_no_framework_and_no_adapter_through_shared(path: Path):
    found = _all_imports(path)
    wrong = {i.split(".")[0] for i in found} & set(FRAMEWORKS)
    wrong |= {i for i in found if _of_the_app(i, "shared.infrastructure")}
    assert not wrong, f"{_name(path)} receives {sorted(wrong)}"


@pytest.mark.parametrize("path", sorted(SRC.rglob("*.py")), ids=_name)
def test_a_private_name_stays_in_its_file(path: Path):
    wrong = {f"{node.module}.{a.name}" for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
             if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == PACKAGE
             for a in node.names if a.name.startswith("_") and not a.name.startswith("__")}
    assert not wrong, f"{_name(path)} imports {sorted(wrong)}"


@pytest.mark.parametrize("path", _files("entrypoints/api/*.py"), ids=_name)
def test_a_router_asks_the_use_cases_and_no_infrastructure(path: Path):
    wrong = {i for i in _imports(path) if _of_the_app(i, "shared.infrastructure")}
    assert not wrong, f"{_name(path)} imports {sorted(wrong)}"


@pytest.mark.parametrize("path", _files("modules/*/domain/ports.py"), ids=_name)
def test_a_port_names_the_shapes_it_answers_with(path: Path):
    """A dict that goes through a port has a name in ``domain/shapes.py``: a ``dict`` alone says nothing of its keys."""
    bare = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.FunctionDef):
            for annotation in [node.returns, *(a.annotation for a in node.args.args)]:
                if annotation is not None and re.search(r"\b(Document|dict(?!\[))\b|dict\[str, object\]", ast.unparse(annotation)):
                    bare.add(node.name)
    assert not bare, f"{_name(path)}: {sorted(bare)} answer or take a dict without a name"


# A module knows another by its contract, domain/ports.py and domain/shapes.py. These are the imports of anything else of it, there are today.
# Where to get to (the issue of this list): the data and the state of a module are asked for through its port, and DEBT is empty.
# Vocabulary (constants and pure functions on values) may stay. Nothing is added to DEBT; what is paid is taken out of it.
VOCABULARY = {
    ("backup/infrastructure/zip_archive.py", "sessions.domain.records"): "is_folder_name",
    ("files/application/use_cases.py", "camtrapdp.domain.records"): "DEEPFAUNE_LABEL_MAP",
    ("multiclassifier/infrastructure/ingest.py", "camtrapdp.domain.records"): "detect_site_col",
    ("multiclassifier/infrastructure/pipeline.py", "camtrapdp.domain.tags"): "TAG_FILTERED TAG_REFERENCE",
    ("results/application/use_cases.py", "sessions.domain.records"): "EXPORT_STALE_MARKER OUTPUTS_STALE_MARKER",
    ("results/domain/export.py", "camtrapdp.domain.records"): "restore_observation_ids",
    ("results/domain/export.py", "camtrapdp.domain.tags"): "TAG_ACTUAL_SPECIES TAG_ADDED TAG_CONFIRMED TAG_REJECTED TAG_UNSURE",
    ("results/domain/histories.py", "camtrapdp.domain.records"): "detect_site_col",
    ("results/domain/histories.py", "review.domain.candidates"): "config_occasion_hours occasion_windows_dt",
    ("results/infrastructure/archive.py", "sessions.domain.records"): "EXPORT_STALE_MARKER OUTPUTS_STALE_MARKER",
    ("results/infrastructure/export.py", "camtrapdp.domain.datapackage"): "generate_default_datapackage",
    ("review/domain/candidates.py", "camtrapdp.domain.records"): "BOX_COLS detect_site_col",
    ("review/domain/candidates.py", "camtrapdp.domain.tags"): "TAG_FILTERED has_tag",
    ("review/domain/events.py", "media.domain.paths"): "count_boxes",
    ("review/domain/events.py", "media.domain.urls"): "gallery_frame_img_url",
    ("review/domain/frames.py", "media.domain.paths"): "capture_seq",
    ("sessions/application/photos.py", "media.domain.image_types"): "image_type",
    ("sessions/application/photos.py", "media.domain.paths"): "count_boxes is_remote_path",
    ("sessions/application/use_cases.py", "media.domain.paths"): "is_remote_path",
    ("workflow/application/use_cases.py", "camtrapdp.domain.records"): "compute_archive_stats",
    ("workflow/application/use_cases.py", "sessions.domain.records"): "clean_session_name",
}

# results and workflow reach the decisions, the log and the progress of review without asking review for them
DEBT = {
    ("results/application/use_cases.py", "review.domain.decisions"): "rounds_completed",
    ("results/application/use_cases.py", "review.domain.log"): "load_rejection_corrections load_review_log",
    ("results/domain/effort.py", "review.domain.decisions"): "cell_states cleared_keys_set cross_keys_set load_all_decisions load_all_unsure",
    ("results/domain/effort.py", "review.domain.log"): "CORRECTIONS_FILE load_rejection_corrections",
    ("results/domain/export.py", "review.domain.decisions"):
        ("added_cross_keys cleared_keys_set load_all_unsure load_cross load_pending_rejected rounds_completed "),
    ("results/domain/histories.py", "review.domain.decisions"):
        ("added_cross_keys cell_states cross_keys_set load_all_decisions load_cross rounds_completed "),
    ("results/domain/random_subsample.py", "review.domain.decisions"): "load_all_decisions rounds_completed",
    ("results/domain/summary.py", "review.domain.decisions"): "added_cross_keys cell_states confirmed_keys_set load_cross rounds_completed",
    ("results/domain/summary.py", "review.domain.log"): "load_review_log",
    ("workflow/application/use_cases.py", "review.domain.candidates"): "build_candidates compute_min_score_exclusions",
    ("workflow/application/use_cases.py", "review.domain.decisions"):
        ("DECISION_COLUMNS cell_states confirmed_keys_set confirmed_observations cross_key load_all_decisions "
         "load_all_unsure load_cross remove_cross_confirmations resolve_pending rounds_completed save_decisions "
         "save_unsure set_cross_confirmation "),
    ("workflow/application/use_cases.py", "review.domain.events"): "get_events",
    ("workflow/application/use_cases.py", "review.domain.log"):
        ("load_rejection_corrections load_review_log save_rejection_corrections save_review_log "),
    ("workflow/application/use_cases.py", "review.domain.progress"): "clear_progress save_progress",
}


def test_a_module_reaches_no_further_into_another_than_is_written_down():
    listed = {(file, module, name) for table in (VOCABULARY, DEBT) for (file, module), names in table.items() for name in names.split()}
    found = set()
    for path in _files("modules/**/*.py"):
        mine = path.relative_to(SRC / "modules").as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.ImportFrom) and (node.module or "").startswith(f"{PACKAGE}.modules.")):
                continue
            other = node.module.removeprefix(f"{PACKAGE}.modules.")
            for alias in node.names:
                full = f"{other}.{alias.name}".split(".")
                if full[0] != mine.split("/")[0] and full[1:3] not in (["domain", "ports"], ["domain", "shapes"]):
                    found.add((mine, other, alias.name))
    assert not found - listed, f"new reaches into another module, ask through its port instead: {sorted(found - listed)}"
    assert not listed - found, f"gone, take them out of the list: {sorted(listed - found)}"


def test_no_folder_but_those_of_the_architecture():
    assert {p.name for p in SRC.iterdir() if p.is_dir() and p.name != "__pycache__"} == {
        "entrypoints", "modules", "shared", *SERVER}


# Which modules each one may ask. A new arrow is a decision to take: add it here knowingly — and never one that closes
# a circle.
MAY_USE: dict[str, set[str]] = {
    "backup": {"preferences", "sessions"},
    "camtrapdp": set(),
    "files": {"camtrapdp"},
    "media": {"camtrapdp"},
    "multiclassifier": {"camtrapdp"},
    "preferences": set(),
    "results": {"camtrapdp", "review", "sessions"},
    "review": {"camtrapdp", "media", "sessions"},
    "sessions": {"camtrapdp", "media"},
    "trapper": set(),
    "updates": set(),
    "workflow": {"camtrapdp", "media", "results", "review", "sessions"},
}


def test_each_module_uses_only_the_modules_it_may():
    used = {}
    for module in _modules():
        imports = {i for f in module.rglob("*.py") for i in _imports(f) if i.startswith(f"{PACKAGE}.modules.")}
        used[module.name] = {i.split(".")[2] for i in imports} - {module.name}
    assert used == MAY_USE


def test_the_modules_form_no_circle():
    left = {m: set(uses) for m, uses in MAY_USE.items()}
    while left:
        free = {m for m, uses in left.items() if not uses & left.keys()}
        assert free, f"a circle among {sorted(left)}"
        left = {m: uses for m, uses in left.items() if m not in free}


ROUTERS = {p.stem for p in _files("entrypoints/api/*.py") if "router = APIRouter(" in p.read_text(encoding="utf-8")}


@pytest.mark.parametrize("path", [p for p in _files("entrypoints/api/*.py") if p.stem in ROUTERS], ids=_name)
def test_a_router_does_not_import_another(path: Path):
    wrong = {i for i in _imports(path) if i.split(".")[:3] == [PACKAGE, "entrypoints", "api"] and i.split(".")[3:4]
             and i.split(".")[3] in ROUTERS - {path.stem}}
    assert not wrong, f"{_name(path)} imports {sorted(wrong)}"


@pytest.mark.parametrize("path", _files("entrypoints/**/*.py"), ids=_name)
def test_entrypoints_know_no_service_library(path: Path):
    libraries = {i.split(".")[0] for i in _imports(path)} & {"httpx", "requests", "trapper_client"}
    assert not libraries, f"{_name(path)} imports {libraries}"
