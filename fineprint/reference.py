"""The fictional reporting list and the reference names for each CAS number."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import yaml

SHEETS = Path(__file__).resolve().parent.parent / "sheets"


@dataclass(frozen=True)
class Listed:
    name: str
    cas: str
    threshold: Decimal


@lru_cache
def listed(directory: str | None = None) -> dict[str, Listed]:
    d = Path(directory) if directory else SHEETS
    data = yaml.safe_load((d / "reportable.yaml").read_text())
    return {s["cas"]: Listed(s["name"], s["cas"], Decimal(str(s["threshold_pct"]))) for s in data["substances"]}


@lru_cache
def names(directory: str | None = None) -> dict[str, list[str]]:
    d = Path(directory) if directory else SHEETS
    return {str(k): v for k, v in yaml.safe_load((d / "names.yaml").read_text()).items()}


def norm(name: str) -> str:
    return " ".join(name.lower().split())


def cas_for_name(name: str) -> str | None:
    for cas, aliases in names().items():
        if norm(name) in {norm(a) for a in aliases}:
            return cas
    return None


def primary_name(cas: str) -> str | None:
    a = names().get(cas)
    return a[0] if a else None
