"""Suggest RxNorm matches for a typed medicine name. No Streamlit, no database here.

SAFETY RULE: this module only SUGGESTS. It never returns "Verified".
  - one exact name match            -> "Possible"
  - everything else                 -> "Uncertain"
A match becomes "Verified" only after the user confirms it (see confirmation.py).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from medreview.identification.rxnorm_client import (
    RxNormClient, RxNormError, RxNormNetworkError, RxNormTimeout,
)

MAX_CANDIDATES = 5

# RxNorm "term types" in plain words
TERM_TYPE_LABELS = {
    "IN": "generic ingredient", "PIN": "generic ingredient (specific form)",
    "MIN": "generic ingredient mix", "BN": "brand name",
    "SCD": "generic product", "SBD": "branded product",
    "SCDC": "generic component", "SBDC": "branded component",
    "GPCK": "generic pack", "BPCK": "branded pack",
}

MSG_EXACT = "Exact name found in RxNorm. Please confirm it is the right medicine."
MSG_APPROX = "Only a close match was found. Check it carefully before confirming."
MSG_MULTIPLE = "Several possible matches were found. Please choose the right one."
MSG_NONE = "No match found. Check the spelling or try the generic name."
MSG_TIMEOUT = "RxNorm took too long to answer. Please try again."
MSG_NETWORK = "Could not reach RxNorm. Check the internet connection and try again."
MSG_BAD_REPLY = "RxNorm sent an answer that could not be used. Please try again later."


@dataclass
class MatchCandidate:
    rxcui: str
    name: str                              # name as stored in RxNorm
    term_type: Optional[str] = None        # e.g. "IN", "BN"
    match_type: str = "exact"              # "exact" or "approximate"
    score: Optional[float] = None          # closeness score (approximate matches only)
    ingredient_names: List[str] = field(default_factory=list)  # generic names, if known

    @property
    def kind(self) -> str:
        return TERM_TYPE_LABELS.get(self.term_type or "", "RxNorm concept")


@dataclass
class IdentificationResult:
    original_name: str                     # exactly what the user typed (trimmed)
    status: str                            # "match", "multiple", "none" or "error"
    confidence: str                        # "Possible" or "Uncertain" (never "Verified")
    candidates: List[MatchCandidate]
    message: str

    @property
    def needs_confirmation(self) -> bool:
        """Always True: the user must confirm every match."""
        return True


def _error_result(original: str, message: str) -> IdentificationResult:
    return IdentificationResult(original, "error", "Uncertain", [], message)


def _exact_candidates(client: RxNormClient, name: str, limit: int) -> List[MatchCandidate]:
    candidates = []
    for rxcui in client.find_rxcui_by_name(name)[:limit]:
        props = client.get_properties(rxcui)
        if props:
            candidates.append(MatchCandidate(props["rxcui"], props["name"], props["tty"], "exact"))
    return candidates


def _approximate_candidates(client: RxNormClient, name: str, limit: int) -> List[MatchCandidate]:
    candidates = []
    for row in client.approximate_search(name, max_entries=limit * 3)[:limit]:
        props = client.get_properties(row["rxcui"])
        if props:
            candidates.append(MatchCandidate(props["rxcui"], props["name"], props["tty"],
                                             "approximate", row["score"]))
    return candidates


def _add_ingredient_names(client: RxNormClient, candidates: List[MatchCandidate]) -> None:
    """Fill in generic names (helps with brand names). Never fails the whole search."""
    for candidate in candidates:
        if candidate.term_type == "IN":
            continue
        try:
            candidate.ingredient_names = client.get_ingredient_names(candidate.rxcui)
        except RxNormError:
            return  # stop early; the match itself is still useful


def identify_medicine(name: str, client: Optional[RxNormClient] = None,
                      max_candidates: int = MAX_CANDIDATES) -> IdentificationResult:
    """Look up one medicine name. Never raises for network or API problems:
    those come back as status "error" with a plain-language message.
    """
    original = (name or "").strip()
    if not original:
        raise ValueError("Medicine name cannot be empty.")
    client = client or RxNormClient()

    try:
        candidates = _exact_candidates(client, original, max_candidates)
        if not candidates:
            candidates = _approximate_candidates(client, original, max_candidates)
        _add_ingredient_names(client, candidates)
    except RxNormTimeout:
        return _error_result(original, MSG_TIMEOUT)
    except RxNormNetworkError:
        return _error_result(original, MSG_NETWORK)
    except RxNormError:
        return _error_result(original, MSG_BAD_REPLY)

    if not candidates:
        return IdentificationResult(original, "none", "Uncertain", [], MSG_NONE)
    if len(candidates) > 1:
        return IdentificationResult(original, "multiple", "Uncertain", candidates, MSG_MULTIPLE)
    only = candidates[0]
    if only.match_type == "exact":
        return IdentificationResult(original, "match", "Possible", candidates, MSG_EXACT)
    return IdentificationResult(original, "match", "Uncertain", candidates, MSG_APPROX)
