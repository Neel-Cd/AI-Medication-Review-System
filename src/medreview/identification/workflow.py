"""Glue between the page and the identification modules. No Streamlit code here.

- MatchCache: remembers lookups so the same name is not sent to RxNorm twice.
- candidate_rows / current_confidence: shape data for display.
- confirm_selected: saves a match only if it is one of the suggestions.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Dict, List, Optional, Union

from medreview.identification.confirmation import confirm_match
from medreview.identification.matcher import IdentificationResult, identify_medicine
from medreview.models import Medicine


class MatchCache:
    """Per-session memory of lookup results (keyed by the typed name)."""

    def __init__(self, lookup: Callable[[str], IdentificationResult] = identify_medicine):
        self._lookup = lookup
        self._results: Dict[str, IdentificationResult] = {}

    @staticmethod
    def _key(name: str) -> str:
        return " ".join((name or "").lower().split())

    def find(self, name: str) -> IdentificationResult:
        """Return the cached result, or ask RxNorm. Errors are NOT cached, so a retry works."""
        key = self._key(name)
        if not key:
            raise ValueError("Medicine name cannot be empty.")
        if key in self._results:
            return self._results[key]
        result = self._lookup(name)
        if result.status != "error":
            self._results[key] = result
        return result

    def clear(self) -> None:
        self._results.clear()


def candidate_rows(result: IdentificationResult) -> List[Dict[str, str]]:
    """One display row per candidate: name, type, ingredients, RxCUI."""
    rows = []
    for c in result.candidates:
        if c.ingredient_names:
            ingredients = ", ".join(c.ingredient_names)
        elif c.term_type == "IN":
            ingredients = c.name              # an ingredient is its own ingredient
        else:
            ingredients = "Not available"
        rows.append({
            "Name": c.name,
            "Type": c.kind,
            "Ingredients": ingredients,
            "RxCUI": c.rxcui,
            "Match": "Exact name" if c.match_type == "exact" else "Close match",
        })
    return rows


def current_confidence(medicine: Medicine, result: Optional[IdentificationResult]) -> str:
    """Label to show for a medicine.

    "Verified" only if the user confirmed a match (stored in the database).
    Otherwise the latest suggestion's label (Possible/Uncertain), or the stored one.
    """
    if medicine.confidence == "Verified":
        return "Verified"
    if result is not None and result.confidence in ("Possible", "Uncertain"):
        return result.confidence
    return medicine.confidence


def confirm_selected(medicine_id: int, result: IdentificationResult, rxcui: str,
                     db_path: Optional[Union[str, Path]] = None) -> bool:
    """Save the match the user picked. Only suggested candidates can be confirmed.

    Raises ValueError if there is nothing to confirm or the RxCUI was not suggested.
    Returns False if the medicine does not exist.
    """
    if result.status not in ("match", "multiple"):
        raise ValueError("There is no match to confirm.")
    chosen = next((c for c in result.candidates if c.rxcui == str(rxcui)), None)
    if chosen is None:
        raise ValueError("That match is not one of the suggestions.")
    return confirm_match(medicine_id, chosen, db_path=db_path)
