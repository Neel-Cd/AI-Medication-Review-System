"""All SQL lives here. Functions take an open connection (see connection.connect).
They do not commit; the `connect()` block does that.
"""
from __future__ import annotations

import sqlite3
from typing import List, Optional

from medreview.config import DEFAULT_LANGUAGE, LANGUAGES
from medreview.models import CONFIDENCE_LEVELS, SOURCES, Medicine, Review

_UPDATABLE = {"raw_name", "normalized_name", "rxcui", "strength",
              "frequency", "duration", "confidence"}


def _clean(value: Optional[str]) -> Optional[str]:
    """Trim text; turn empty text into None."""
    if value is None:
        return None
    value = value.strip()
    return value or None


def _check_confidence(confidence: str) -> None:
    if confidence not in CONFIDENCE_LEVELS:
        raise ValueError(f"confidence must be one of {CONFIDENCE_LEVELS}")


def _row_to_medicine(row: sqlite3.Row) -> Medicine:
    return Medicine(**{key: row[key] for key in row.keys()})


# ---------- Reviews ----------

def create_review(conn: sqlite3.Connection, language: str = DEFAULT_LANGUAGE,
                  source: str = "manual") -> int:
    """Start a new review. Returns its id."""
    if language not in LANGUAGES:
        raise ValueError(f"language must be one of {list(LANGUAGES)}")
    if source not in SOURCES:
        raise ValueError(f"source must be one of {SOURCES}")
    cur = conn.execute("INSERT INTO reviews (language, source) VALUES (?, ?)",
                       (language, source))
    return cur.lastrowid


def get_review(conn: sqlite3.Connection, review_id: int) -> Optional[Review]:
    row = conn.execute(
        """SELECT r.id, r.created_at, r.language, r.source,
                  COUNT(m.id) AS medicine_count
           FROM reviews r LEFT JOIN medicines m ON m.review_id = r.id
           WHERE r.id = ? GROUP BY r.id""", (review_id,)).fetchone()
    return Review(**dict(row)) if row else None


def list_reviews(conn: sqlite3.Connection, limit: int = 50) -> List[Review]:
    """Review history, newest first."""
    rows = conn.execute(
        """SELECT r.id, r.created_at, r.language, r.source,
                  COUNT(m.id) AS medicine_count
           FROM reviews r LEFT JOIN medicines m ON m.review_id = r.id
           GROUP BY r.id ORDER BY r.id DESC LIMIT ?""", (limit,)).fetchall()
    return [Review(**dict(row)) for row in rows]


def delete_review(conn: sqlite3.Connection, review_id: int) -> bool:
    """Delete a review and its medicines. True if something was deleted."""
    cur = conn.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
    return cur.rowcount > 0


# ---------- Medicines ----------

def add_medicine(conn: sqlite3.Connection, review_id: int, raw_name: str, *,
                 normalized_name: Optional[str] = None, rxcui: Optional[str] = None,
                 strength: Optional[str] = None, frequency: Optional[str] = None,
                 duration: Optional[str] = None, confidence: str = "Uncertain") -> int:
    """Add one medicine to a review. Returns its id."""
    raw_name = _clean(raw_name)
    if not raw_name:
        raise ValueError("raw_name cannot be empty")
    _check_confidence(confidence)
    cur = conn.execute(
        """INSERT INTO medicines (review_id, raw_name, normalized_name, rxcui,
                                  strength, frequency, duration, confidence)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (review_id, raw_name, _clean(normalized_name), _clean(rxcui),
         _clean(strength), _clean(frequency), _clean(duration), confidence))
    return cur.lastrowid


def get_medicines(conn: sqlite3.Connection, review_id: int) -> List[Medicine]:
    rows = conn.execute("SELECT * FROM medicines WHERE review_id = ? ORDER BY id",
                        (review_id,)).fetchall()
    return [_row_to_medicine(row) for row in rows]


def update_medicine(conn: sqlite3.Connection, medicine_id: int, **fields) -> bool:
    """Change fields of one medicine, e.g. update_medicine(conn, 3, strength="500 mg")."""
    if not fields:
        raise ValueError("no fields to update")
    unknown = set(fields) - _UPDATABLE
    if unknown:
        raise ValueError(f"cannot update: {sorted(unknown)}")
    if "confidence" in fields:
        _check_confidence(fields["confidence"])
    if "raw_name" in fields and not _clean(fields["raw_name"]):
        raise ValueError("raw_name cannot be empty")
    values = {k: (v if k == "confidence" else _clean(v)) for k, v in fields.items()}
    assignments = ", ".join(f"{col} = ?" for col in values)  # column names are whitelisted
    cur = conn.execute(f"UPDATE medicines SET {assignments} WHERE id = ?",
                       (*values.values(), medicine_id))
    return cur.rowcount > 0


def delete_medicine(conn: sqlite3.Connection, medicine_id: int) -> bool:
    cur = conn.execute("DELETE FROM medicines WHERE id = ?", (medicine_id,))
    return cur.rowcount > 0
