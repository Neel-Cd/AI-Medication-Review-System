"""Tests for manual entry backend. Uses only made-up, generic sample data."""
import pytest

from medreview.database import repository as repo
from medreview.database.connection import connect
from medreview.extraction.manual_entry import (
    MedicineEntry, clean_rows, get_saved_medicines, save_manual_review,
)


def row(name="", strength="", frequency="", duration=""):
    return {"name": name, "strength": strength, "frequency": frequency, "duration": duration}


def test_valid_rows_are_cleaned():
    entries, errors = clean_rows([row("  Paracetamol ", "500   mg", "twice daily", "5 days")])
    assert errors == []
    assert entries == [MedicineEntry("Paracetamol", "500 mg", "twice daily", "5 days")]


def test_blank_rows_are_skipped():
    entries, errors = clean_rows([row(), row("Ibuprofen"), row("   ")])
    assert errors == []
    assert [e.name for e in entries] == ["Ibuprofen"]
    assert entries[0].strength is None


def test_none_and_nan_cells_are_blank():
    entries, errors = clean_rows([{"name": "Amoxicillin", "strength": None,
                                   "frequency": float("nan")}])
    assert errors == []
    assert entries[0].strength is None and entries[0].frequency is None


def test_missing_name_gives_clear_error_with_row_number():
    entries, errors = clean_rows([row("Paracetamol"), row(strength="500 mg")])
    assert len(errors) == 1
    assert errors[0].startswith("Row 2:") and "name is missing" in errors[0]
    assert [e.name for e in entries] == ["Paracetamol"]


def test_too_long_values_are_rejected():
    _, errors = clean_rows([row("A" * 101, duration="B" * 51)])
    assert len(errors) == 1
    assert "name is too long" in errors[0] and "duration is too long" in errors[0]


def test_empty_list_needs_one_medicine():
    _, errors = clean_rows([row(), row()])
    assert errors == ["Add at least one medicine."]
    _, errors = clean_rows([])
    assert errors == ["Add at least one medicine."]


def test_save_and_read_back(tmp_path):
    db = tmp_path / "test.db"
    entries = [MedicineEntry("Paracetamol", "500 mg", "twice daily", "5 days"),
               MedicineEntry("Ibuprofen")]
    review_id = save_manual_review(entries, language="bn", db_path=db)

    with connect(db) as conn:
        review = repo.get_review(conn, review_id)
    assert (review.source, review.language, review.medicine_count) == ("manual", "bn", 2)

    saved = get_saved_medicines(review_id, db_path=db)
    assert [m.raw_name for m in saved] == ["Paracetamol", "Ibuprofen"]
    assert saved[0].strength == "500 mg"
    assert saved[1].frequency is None
    assert all(m.confidence == "Uncertain" for m in saved)   # nothing is marked verified


def test_save_nothing_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        save_manual_review([], db_path=tmp_path / "test.db")


def test_failed_save_stores_nothing(tmp_path):
    db = tmp_path / "test.db"
    with pytest.raises(ValueError):
        save_manual_review([MedicineEntry("Paracetamol"), MedicineEntry("   ")], db_path=db)
    with connect(db) as conn:
        assert repo.list_reviews(conn) == []


def test_each_save_is_a_new_review(tmp_path):
    db = tmp_path / "test.db"
    first = save_manual_review([MedicineEntry("Paracetamol")], db_path=db)
    second = save_manual_review([MedicineEntry("Ibuprofen")], db_path=db)
    assert first != second
    with connect(db) as conn:
        assert [r.id for r in repo.list_reviews(conn)] == [second, first]
