"""Backend logic for manual medicine entry. No Streamlit code here.

Flow: rows typed by the user -> clean_rows() -> save_manual_review() -> get_saved_medicines()
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, List, Mapping, Optional, Tuple, Union

from medreview.config import DEFAULT_LANGUAGE
from medreview.database import repository as repo
from medreview.database.connection import connect
from medreview.models import Medicine

MAX_NAME_LENGTH = 100
MAX_DETAIL_LENGTH = 50
FIELDS = ("name", "strength", "frequency", "duration")

DbPath = Optional[Union[str, Path]]


@dataclass
class MedicineEntry:
    name: str
    strength: Optional[str] = None
    frequency: Optional[str] = None
    duration: Optional[str] = None


def _text(value: Any) -> str:
    """Turn any cell value (None, NaN, number, text) into clean text."""
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def clean_rows(rows: Iterable[Mapping[str, Any]]) -> Tuple[List[MedicineEntry], List[str]]:
    """Check rows typed by the user.

    Each row is a dict with the keys in FIELDS.
    Returns (valid_entries, error_messages). Fully blank rows are skipped.
    Row numbers in messages start at 1 and match the table the user sees.
    """
    entries: List[MedicineEntry] = []
    errors: List[str] = []

    for number, row in enumerate(rows, start=1):
        values = {field: _text(row.get(field)) for field in FIELDS}
        if not any(values.values()):
            continue  # blank row

        problems = []
        if not values["name"]:
            problems.append("the medicine name is missing")
        elif len(values["name"]) > MAX_NAME_LENGTH:
            problems.append(f"the medicine name is too long (max {MAX_NAME_LENGTH} characters)")
        for field in ("strength", "frequency", "duration"):
            if len(values[field]) > MAX_DETAIL_LENGTH:
                problems.append(f"{field} is too long (max {MAX_DETAIL_LENGTH} characters)")

        if problems:
            errors.append(f"Row {number}: " + "; ".join(problems) + ".")
        else:
            entries.append(MedicineEntry(
                name=values["name"],
                strength=values["strength"] or None,
                frequency=values["frequency"] or None,
                duration=values["duration"] or None,
            ))

    if not entries and not errors:
        errors.append("Add at least one medicine.")
    return entries, errors


def save_manual_review(entries: List[MedicineEntry], language: str = DEFAULT_LANGUAGE,
                       db_path: DbPath = None) -> int:
    """Save a confirmed list as one review with source 'manual'. Returns the review id.

    All-or-nothing: if anything fails, nothing is saved.
    """
    if not entries:
        raise ValueError("There are no medicines to save.")
    with connect(db_path) as conn:
        review_id = repo.create_review(conn, language=language, source="manual")
        for entry in entries:
            repo.add_medicine(conn, review_id, entry.name, strength=entry.strength,
                              frequency=entry.frequency, duration=entry.duration)
    return review_id


def get_saved_medicines(review_id: int, db_path: DbPath = None) -> List[Medicine]:
    """Read back the medicines of one saved review."""
    with connect(db_path) as conn:
        return repo.get_medicines(conn, review_id)
