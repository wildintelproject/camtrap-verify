"""The pipeline on this computer."""
import json
import uuid
from pathlib import Path
from typing import Callable, Optional

from camtrap_verify.modules.multiclassifier.domain.config import ClassifierSource, PipelineConfig
from camtrap_verify.modules.multiclassifier.domain.ports import Combiner
from camtrap_verify.modules.multiclassifier.domain.records import Log
from camtrap_verify.modules.multiclassifier.infrastructure.ingest import find_table, label_inventory, propose_groups
from camtrap_verify.modules.multiclassifier.infrastructure.pipeline import run
from camtrap_verify.modules.multiclassifier.domain.shapes import GroupMemory, Groups, Inventory, RunSummary

# Where the combined datasets are written unless another folder is chosen.
CONVERSIONS_DIR = Path.home() / "Documents" / "camtrap_verify" / "conversions"


class PipelineCombiner(Combiner):
    def __init__(self, app_dir: Callable[[], Path]) -> None:
        self._app_dir = app_dir

    def _memory_file(self) -> Path:
        return self._app_dir() / "multiclassifier_groups.json"

    def is_dir(self, path: Path) -> bool:
        return path.is_dir()

    def is_file(self, path: Path) -> bool:
        return path.is_file()

    def has_table(self, folder: Path, name: str) -> bool:
        try:
            find_table(folder, name)
        except FileNotFoundError:
            return False
        return True

    def default_output(self) -> Path:
        return CONVERSIONS_DIR

    def is_free(self, folder: Path) -> bool:
        return not folder.exists() or (folder.is_dir() and not any(folder.iterdir()))

    def make_writable(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / f".camtrapverify_write_test_{uuid.uuid4().hex[:6]}"
        probe.write_text("")
        probe.unlink()

    def inventory(self, classifiers: list[ClassifierSource], date_start: Optional[str],
                  date_end: Optional[str]) -> Inventory:
        return label_inventory(classifiers, date_start, date_end)

    def propose(self, species: list[str], labels: list[str], remembered: dict[str, str]) -> Groups:
        return propose_groups(species, labels, remembered)

    def read_memory(self) -> GroupMemory:
        try:
            return json.loads(self._memory_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def write_memory(self, memory: GroupMemory) -> None:
        f = self._memory_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(memory, indent=1, ensure_ascii=False), encoding="utf-8")

    def run(self, config: PipelineConfig, out_dir: Path, log: Log) -> RunSummary:
        return run(config, out_dir, log)
