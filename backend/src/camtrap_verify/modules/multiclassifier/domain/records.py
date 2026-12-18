"""What the reader of the classifiers hands to the rules."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

Log = Callable[[str], None]


class TaxonomyError(ValueError):
    """Some label looks like a target group but is not mapped to one."""

    def __init__(self, message: str, labels: pd.DataFrame):
        super().__init__(message)
        self.labels = labels


@dataclass
class Ingested:
    media: pd.DataFrame
    deps: pd.DataFrame
    med_t: pd.DataFrame
    labels: pd.DataFrame
    boxes: pd.DataFrame
    ev_g: pd.DataFrame
    ev_s: pd.DataFrame
    est: pd.DataFrame
    cov: pd.DataFrame
    rows: pd.DataFrame
    others: pd.DataFrame
    summary: pd.DataFrame
    datapackage: Optional[Path] = None
    warnings: list[str] = field(default_factory=list)
