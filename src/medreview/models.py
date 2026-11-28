"""Shared data shapes. Plain dataclasses, no database or Streamlit code."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

# How sure we are about a medicine match. Same words used in the report.
CONFIDENCE_LEVELS = ("Verified", "Possible", "Uncertain")
SOURCES = ("manual", "upload")


@dataclass
class Medicine:
    id: int
    review_id: int
    raw_name: str                       # name exactly as typed or read by OCR
    normalized_name: Optional[str] = None
    rxcui: Optional[str] = None         # RxNorm ID, filled in by a later step
    strength: Optional[str] = None      # e.g. "500 mg"
    frequency: Optional[str] = None     # e.g. "twice daily"
    duration: Optional[str] = None      # e.g. "5 days"
    confidence: str = "Uncertain"


@dataclass
class Review:
    id: int
    created_at: str                     # UTC, ISO format
    language: str
    source: str
    medicine_count: int = 0
