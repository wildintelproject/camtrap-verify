"""Archives whose observationID is not unique (seen in a Trapper export).

The same number named observations of different photos and species, so a decision on one event
also confirmed the cells of the others and the verified CamtrapDP marked unrelated rows.
"""
from datetime import date

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from camtrap_verify.modules.camtrapdp.domain.records import ORIG_OBSERVATION_ID, dedupe_observation_ids
from camtrap_verify.modules.camtrapdp.infrastructure.files import load_camtrapdp
from camtrap_verify.modules.results.infrastructure.export import export_verified_camtrapdp
from camtrap_verify.modules.review.domain.candidates import build_candidates
from camtrap_verify.modules.review.domain.decisions import confirmed_keys_set, save_decisions, save_unsure
from tests.support import CAMTRAP_FOLDERS
from camtrap_verify.shared.infrastructure.file_tables import FileTables
from tests.support import fresh_session


def _reuse_id(camtrap_dir):
    """m004 (SITE_B) becomes a wild boar that reuses the fox's ID o001 (SITE_A)."""
    obs = pd.read_csv(camtrap_dir / "observations.csv", dtype=str)
    obs.loc[obs["mediaID"] == "m004", ["observationID", "scientificName"]] = ["o001", "Sus scrofa"]
    obs.to_csv(camtrap_dir / "observations.csv", index=False)


def _candidates(camtrap_dir):
    dep, med, obs = load_camtrapdp(camtrap_dir)
    return build_candidates(dep, med, obs, ["Vulpes vulpes", "Sus scrofa"], date(2025, 11, 1), date(2025, 11, 10), 5, 100_000)


def test_repeated_ids_are_made_unique_and_the_original_is_kept():
    obs = pd.DataFrame({"observationID": ["7", "7", "8", "9", "9"], "mediaID": ["a", "b", "c", "d", "d"]})
    out = dedupe_observation_ids(obs)
    assert out["observationID"].is_unique
    assert out["observationID"].tolist()[:3] == ["7#a", "7#b", "8"]
    assert out[ORIG_OBSERVATION_ID].tolist() == ["7", "7", "8", "9", "9"]
    assert dedupe_observation_ids(obs)["observationID"].tolist() == out["observationID"].tolist()   # deterministic


def test_unique_ids_are_left_alone():
    obs = pd.DataFrame({"observationID": ["1", "2"], "mediaID": ["a", "b"]})
    assert ORIG_OBSERVATION_ID not in dedupe_observation_ids(obs).columns


def test_a_decision_only_confirms_its_own_cell(camtrap_dir, tmp_path):
    _reuse_id(camtrap_dir)
    cands = _candidates(camtrap_dir)
    fox_rep = cands.loc[cands["mediaID"] == "m001", "observationID"].iloc[0]
    assert fox_rep == "o001#m001"
    dec = tmp_path / "decisions"
    save_decisions(FileTables(dec), cands, "Vulpes_vulpes", 1, [fox_rep])
    keys = confirmed_keys_set(FileTables(dec))
    assert "SITE_A_occ1_Vulpes_vulpes" in keys
    assert not any(k.endswith("Sus_scrofa") for k in keys)             # the boar cell stays unreviewed


def test_unsure_flags_only_land_on_their_own_species(camtrap_dir, tmp_path):
    _reuse_id(camtrap_dir)
    cands = _candidates(camtrap_dir)
    df = save_unsure(FileTables(tmp_path / "decisions"), cands, "Vulpes_vulpes", 1, ["o001#m001"])
    assert set(df["scientificName"]) == {"Vulpes vulpes"}


def test_verified_camtrapdp_keeps_the_original_ids_and_marks_only_the_fox(camtrap_dir, tmp_path):
    _reuse_id(camtrap_dir)
    cands = _candidates(camtrap_dir)
    dec = tmp_path / "decisions"
    save_decisions(FileTables(dec), cands, "Vulpes_vulpes", 1, ["o001#m001"])
    out = tmp_path / "verified"
    export_verified_camtrapdp(CAMTRAP_FOLDERS, camtrap_dir, out, FileTables(dec), set(), candidates=cands)
    v = pd.read_csv(out / "observations.csv", dtype=str)
    assert ORIG_OBSERVATION_ID not in v.columns
    assert sorted(v["observationID"]) == sorted(pd.read_csv(camtrap_dir / "observations.csv", dtype=str)["observationID"])
    confirmed = v[v["classificationMethod"] == "human"]
    assert "m001" in set(confirmed["mediaID"]) and "m004" not in set(confirmed["mediaID"])


def test_tags_follow_photo_and_species(camtrap_dir, tmp_path):
    """Round tags go to the photos of the rejected event, not to rows that only share its ID."""
    _reuse_id(camtrap_dir)
    cands = _candidates(camtrap_dir)
    dec = tmp_path / "decisions"
    save_decisions(FileTables(dec), cands, "Vulpes_vulpes", 1, [])                  # round 1: every fox event rejected
    out = tmp_path / "verified"
    export_verified_camtrapdp(CAMTRAP_FOLDERS, camtrap_dir, out, FileTables(dec), set(), candidates=cands)
    v = pd.read_csv(out / "observations.csv", dtype=str).fillna("")
    assert v.loc[v["mediaID"] == "m004", "observationTags"].eq("").all()           # the boar was never reviewed
    assert v.loc[v["mediaID"] == "m001", "observationTags"].str.contains("camtrapverify:rejected").all()


def test_end_to_end_through_the_api(camtrap_dir, tmp_path, monkeypatch):
    fresh_session(monkeypatch, tmp_path)
    from camtrap_verify.web.main import app
    _reuse_id(camtrap_dir)
    c = TestClient(app)
    r = c.post("/api/setup", json={
        "camtrap_dir": str(camtrap_dir), "output_dir": str(tmp_path / "out"), "target_species": ["Vulpes vulpes", "Sus scrofa"],
        "study_start": "2025-11-01", "study_end": "2025-11-10", "occasion_days": 5, "gap_seconds": 60, "min_score": 0.5})
    assert r.status_code == 200
    ev = c.get("/api/species/Vulpes_vulpes/events", params={"iteration": 1}).json()
    site_a = next(e for e in ev if e["key"] == "SITE_A_occ1_Vulpes_vulpes")
    c.post("/api/decisions", json={"species": "Vulpes_vulpes", "iteration": 1, "confirmed": [site_a["repObsId"]]})
    stats = {s["species_safe"]: s["n_confirmed_combos"] for s in c.get("/api/species").json()}
    assert stats["Sus_scrofa"] == 0 and stats["Vulpes_vulpes"] == 1
    c.get("/api/results")
    v = pd.read_csv(next((tmp_path / "out").glob("*/camtrap_dp_verified/observations.csv")), dtype=str)
    assert (v["classificationMethod"] == "human").sum() == 1
    assert "o001" in set(v["observationID"])                           # the original ID is back in the export
