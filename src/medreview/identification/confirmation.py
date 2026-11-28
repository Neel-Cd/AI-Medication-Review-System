"""Saves a match ONLY after the user has confirmed it."""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

from medreview.database import repository as repo
from medreview.database.connection import connect
from medreview.identification.matcher import MatchCandidate


def confirm_match(medicine_id: int, candidate: MatchCandidate,
                  db_path: Optional[Union[str, Path]] = None) -> bool:
    """Call this only when the user chose this match.

    Stores the RxNorm name and RxCUI and sets confidence to "Verified".
    The original name (raw_name) is never changed. Returns False if the medicine
    does not exist.
    """
    with connect(db_path) as conn:
        return repo.update_medicine(conn, medicine_id,
                                    normalized_name=candidate.name,
                                    rxcui=candidate.rxcui,
                                    confidence="Verified")
