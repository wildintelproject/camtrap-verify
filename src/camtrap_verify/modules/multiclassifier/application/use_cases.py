"""The multiclassifier contract: checks the request and runs the combinations in the background."""
import logging
import re
import threading
import traceback
import uuid
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Optional, cast

from camtrap_verify.modules.multiclassifier.domain.shapes import Job
from camtrap_verify.modules.multiclassifier.domain.config import ClassifierSource, PipelineConfig
from camtrap_verify.modules.multiclassifier.domain.ports import Combiner, MulticlassifierService, RunOptions
from camtrap_verify.modules.multiclassifier.domain.records import TaxonomyError
from camtrap_verify.shared.errors import AppError
from camtrap_verify.modules.multiclassifier.domain.shapes import Defaults, GroupProposal, Inventory, Job, JobStarted

logger = logging.getLogger(__name__)

# A folder name, not a path: no separators, no reserved characters.
_SAFE_NAME = re.compile(r'^[^\\/:*?"<>|]+$')


class MulticlassifierUseCases(MulticlassifierService):
    def __init__(self, combiner: Combiner) -> None:
        self._combiner = combiner
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    # ── Checks ────────────────────────────────────────────────────────────

    def _sources(self, items: list[ClassifierSource]) -> list[ClassifierSource]:
        out = []
        for c in items:
            p = Path(c.path)
            if not self._combiner.is_dir(p):
                raise AppError(400, f"Folder not found: {c.path}")
            for t in ("observations", "media", "deployments"):
                if not self._combiner.has_table(p, t):
                    raise AppError(400, f"{c.name}: {t}.csv not found in {c.path}")
            out.append(ClassifierSource(name=c.name.strip(), path=str(p), role=c.role))
        if not any(c.role == "ai" for c in out):
            raise AppError(400, "At least one classifier must be an AI classifier.")
        names = [c.name.casefold() for c in out]
        if any(not n for n in names) or len(set(names)) != len(names):
            raise AppError(400, "Each classifier needs a different, non-empty name.")
        return out

    def _media_source(self, path: Optional[str]) -> Optional[str]:
        if not path or not path.strip():
            return None
        p = Path(path.strip())
        if self._combiner.is_file(p):
            return str(p)
        if not self._combiner.has_table(p, "media"):
            raise AppError(400, f"media.csv not found in {path}")
        return str(p)

    def _output_folder(self, parent: Optional[str], name: Optional[str]) -> Path:
        """Folder the combined dataset is written to; refused if it can't be
        created or already holds files, so nothing is overwritten."""
        base = Path(parent.strip()) if parent and parent.strip() else self._combiner.default_output()
        name = (name or "").strip().rstrip(".")
        if not name:
            name = f"multiclassifier_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:4]}"
        elif not _SAFE_NAME.match(name) or name in (".", ".."):
            raise AppError(400, f"\"{name}\" can't be a folder name: leave out / \\ : * ? \" < > |")
        out = base / name
        if not self._combiner.is_free(out):
            raise AppError(400, f"{out} already exists and is not empty: choose another name or folder.")
        try:
            self._combiner.make_writable(base)
        except OSError as exc:
            raise AppError(400, f"Can't write in {base}: {exc}") from exc
        return out

    @staticmethod
    def _aliases(raw: dict[str, str], groups: dict[str, list[str]]) -> dict[str, str]:
        """Label -> group or target species it means; refused if it points
        elsewhere or renames a target species."""
        targets = set(groups) | {sp for sps in groups.values() for sp in sps}
        out = {}
        for label, target in raw.items():
            label, target = label.strip(), (target or "").strip()
            if not label or not target or label == target:
                continue
            if label in targets:
                raise AppError(400, f"\"{label}\" is a target species or group and can't mean another one.")
            if target not in targets:
                raise AppError(400, f"\"{label}\" is mapped to \"{target}\", which is not a group or target species.")
            out[label] = target
        return out

    # ── Groups chosen before, proposed again ──────────────────────────────

    def _load_memory(self) -> dict:
        """{"groups": species -> group, "aliases": label -> group or species}."""
        d = self._combiner.read_memory()
        return {"groups": dict(cast("dict[str, str]", d.get("groups") or {})), "aliases": dict(cast("dict[str, str]", d.get("aliases") or {}))}

    def _remember(self, groups: dict[str, list[str]], aliases: dict[str, str]) -> None:
        m = self._load_memory()
        for g, sps in groups.items():
            for sp in sps:
                if len(sps) > 1:
                    m["groups"][sp] = g
                else:
                    m["groups"].pop(sp, None)
        for label, target in aliases.items():
            if target:
                m["aliases"][label] = target
            else:
                m["aliases"].pop(label, None)
        try:
            self._combiner.write_memory(m)
        except OSError:
            logger.warning("Could not save the groups for next time", exc_info=True)

    # ── The contract ──────────────────────────────────────────────────────

    def defaults(self) -> Defaults:
        return {"output_dir": str(self._combiner.default_output())}

    def labels(self, classifiers: list[ClassifierSource], date_start: Optional[str],
               date_end: Optional[str]) -> Inventory:
        try:
            return self._combiner.inventory(self._sources(classifiers), date_start, date_end)
        except AppError:
            raise
        except Exception as exc:
            logger.exception("Label inventory failed")
            raise AppError(400, str(exc)) from exc

    def groups(self, species: list[str], labels: list[str]) -> GroupProposal:
        m = self._load_memory()
        wanted = set(labels)
        return {
            "groups": self._combiner.propose(species, labels, m["groups"]),
            "aliases": {k: v for k, v in m["aliases"].items() if k in wanted},
        }

    def start(self, options: RunOptions, classifiers: list[ClassifierSource], groups: dict[str, list[str]],
              aliases: dict[str, str], media_source: Optional[str], output_dir: Optional[str],
              output_name: Optional[str]) -> JobStarted:
        sources = self._sources(classifiers)
        cleaned = {g.strip(): [s.strip() for s in sps if s.strip()] for g, sps in groups.items() if g.strip()}
        cfg = PipelineConfig(
            classifiers=sources, groups=cleaned, aliases=self._aliases(aliases, cleaned),
            media_source=self._media_source(media_source), **asdict(options),
        )
        try:
            cfg.validate()
        except ValueError as exc:
            raise AppError(400, str(exc)) from exc
        out_dir = self._output_folder(output_dir, output_name)
        job_id = uuid.uuid4().hex[:12]
        with self._lock:                       # checked and taken in one step: two starts cannot share a folder
            if any(j["status"] == "running" and j["out_dir"] == str(out_dir) for j in self._jobs.values()):
                raise AppError(400, f"{out_dir} is already being written by another combination.")
            self._jobs[job_id] = {"status": "running", "log": [], "out_dir": str(out_dir)}
        self._remember(cleaned, {k.strip(): (v or "").strip() for k, v in aliases.items() if k.strip()})
        threading.Thread(target=self._run, args=(job_id, cfg, out_dir), daemon=True).start()
        logger.info("multiclassifier job %s started -> %s", job_id, out_dir)
        return {"job_id": job_id, "out_dir": str(out_dir)}

    def _run(self, job_id: str, cfg: PipelineConfig, out_dir: Path) -> None:
        def log(msg: str) -> None:
            logger.info("multiclassifier %s: %s", job_id, msg)
            with self._lock:
                self._jobs[job_id]["log"].append(msg)

        try:
            result = self._combiner.run(cfg, out_dir, log)
            with self._lock:
                self._jobs[job_id].update({"status": "done", "result": result})
        except TaxonomyError as exc:
            flagged = exc.labels[exc.labels["proposal"] != ""]
            with self._lock:
                self._jobs[job_id].update({"status": "error", "error": str(exc), "unmapped": sorted(set(flagged["scientificName"]))})
        except Exception as exc:
            logger.error("multiclassifier %s failed:\n%s", job_id, traceback.format_exc())
            with self._lock:
                self._jobs[job_id].update({"status": "error", "error": str(exc)})

    def job(self, job_id: str) -> Job:
        with self._lock:
            j = self._jobs.get(job_id)
            if j is None:
                raise AppError(404, "Unknown job")
            return cast("Job", {**j, "log": list(j["log"])})
