"""What the results routes are asked and answer."""
from camtrap_verify.shared.answers import Document, ExactAnswer, Number


class SpeciesCounts(ExactAnswer):
    species: str
    confirmed: int
    rejected: int
    pending: int
    unverified: int


class SpeciesEventCounts(ExactAnswer):
    species: str
    confirmed: int
    rejected: int
    unverified: int


class ResultsAnswer(ExactAnswer):
    session_dir: str
    output_dir: str
    occupancy_dir: str
    datapackage_generated: bool
    datapackage_fabricated_fields: list[str]
    total: int
    confirmed: int
    rejected: int
    unverified: int
    pending: int
    by_species: list[SpeciesCounts]
    added: int
    added_by_species: dict[str, int]
    seq_total: int
    seq_confirmed: int
    seq_rejected: int
    seq_unverified: int
    by_species_seqs: list[SpeciesEventCounts]
    effort_by_species: list[Document]
    occasion_hours: int
    review_idle_seconds: int
    record_rejection_species: bool
    false_positive_sources: list[Document]
    min_score: Number
    min_score_by_species: dict[str, Number]


class OccupancyFit(ExactAnswer):
    species: str
    psi_naive: Number | None
    psi_naive_lo: Number | None
    psi_naive_hi: Number | None
    p_naive: Number | None
    p_naive_lo: Number | None
    p_naive_hi: Number | None
    psi_verified: Number | None
    psi_verified_lo: Number | None
    psi_verified_hi: Number | None
    p_verified: Number | None
    p_verified_lo: Number | None
    p_verified_hi: Number | None
    degenerate_naive: bool | None = None
    degenerate_verified: bool | None = None


class OpenFolderAnswer(ExactAnswer):
    ok: bool
    path: str
