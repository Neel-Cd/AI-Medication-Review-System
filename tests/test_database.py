"""Tests for the SQLite layer. Uses only made-up, generic sample data (no patient data)."""
import sqlite3

import pytest

from medreview.database import repository as repo
from medreview.database.connection import connect, get_connection


@pytest.fixture
def conn():
    connection = get_connection(":memory:")
    yield connection
    connection.close()


def test_database_is_created_automatically(tmp_path):
    db_file = tmp_path / "nested" / "test.db"
    assert not db_file.exists()
    with connect(db_file) as c:
        tables = {r["name"] for r in c.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
    assert db_file.exists()
    assert {"reviews", "medicines"} <= tables


def test_init_can_run_twice(tmp_path):
    db_file = tmp_path / "test.db"
    get_connection(db_file).close()
    get_connection(db_file).close()  # must not fail


def test_add_and_get_medicines(conn):
    review_id = repo.create_review(conn, language="hi", source="manual")
    repo.add_medicine(conn, review_id, "  Paracetamol ", strength="500 mg",
                      frequency="twice daily", confidence="Possible")
    repo.add_medicine(conn, review_id, "Ibuprofen")
    meds = repo.get_medicines(conn, review_id)
    assert [m.raw_name for m in meds] == ["Paracetamol", "Ibuprofen"]
    assert meds[0].strength == "500 mg"
    assert meds[0].confidence == "Possible"
    assert meds[1].confidence == "Uncertain"       # safe default
    assert meds[1].strength is None


def test_empty_name_rejected(conn):
    review_id = repo.create_review(conn)
    with pytest.raises(ValueError):
        repo.add_medicine(conn, review_id, "   ")


def test_bad_confidence_rejected(conn):
    review_id = repo.create_review(conn)
    with pytest.raises(ValueError):
        repo.add_medicine(conn, review_id, "Paracetamol", confidence="Safe")


def test_bad_language_and_source_rejected(conn):
    with pytest.raises(ValueError):
        repo.create_review(conn, language="xx")
    with pytest.raises(ValueError):
        repo.create_review(conn, source="email")


def test_medicine_needs_existing_review(conn):
    with pytest.raises(sqlite3.IntegrityError):
        repo.add_medicine(conn, 999, "Paracetamol")


def test_update_medicine(conn):
    review_id = repo.create_review(conn)
    med_id = repo.add_medicine(conn, review_id, "Paracetamol")
    assert repo.update_medicine(conn, med_id, strength="650 mg", confidence="Verified")
    med = repo.get_medicines(conn, review_id)[0]
    assert (med.strength, med.confidence) == ("650 mg", "Verified")
    assert repo.update_medicine(conn, 12345, strength="1 mg") is False
    with pytest.raises(ValueError):
        repo.update_medicine(conn, med_id, review_id=2)   # not allowed
    with pytest.raises(ValueError):
        repo.update_medicine(conn, med_id, raw_name="")


def test_delete_medicine(conn):
    review_id = repo.create_review(conn)
    med_id = repo.add_medicine(conn, review_id, "Paracetamol")
    assert repo.delete_medicine(conn, med_id) is True
    assert repo.delete_medicine(conn, med_id) is False
    assert repo.get_medicines(conn, review_id) == []


def test_review_history_newest_first_with_counts(conn):
    first = repo.create_review(conn)
    second = repo.create_review(conn, source="upload")
    repo.add_medicine(conn, first, "Paracetamol")
    repo.add_medicine(conn, second, "Ibuprofen")
    repo.add_medicine(conn, second, "Amoxicillin")
    history = repo.list_reviews(conn)
    assert [r.id for r in history] == [second, first]
    assert [r.medicine_count for r in history] == [2, 1]
    assert repo.get_review(conn, second).source == "upload"
    assert repo.get_review(conn, 999) is None


def test_deleting_review_deletes_its_medicines(conn):
    review_id = repo.create_review(conn)
    repo.add_medicine(conn, review_id, "Paracetamol")
    assert repo.delete_review(conn, review_id) is True
    assert repo.get_medicines(conn, review_id) == []
    assert repo.get_review(conn, review_id) is None


def test_connect_rolls_back_on_error(tmp_path):
    db_file = tmp_path / "test.db"
    with pytest.raises(RuntimeError):
        with connect(db_file) as c:
            repo.create_review(c)
            raise RuntimeError("boom")
    with connect(db_file) as c:
        assert repo.list_reviews(c) == []


def test_data_persists_between_connections(tmp_path):
    db_file = tmp_path / "test.db"
    with connect(db_file) as c:
        review_id = repo.create_review(c)
        repo.add_medicine(c, review_id, "Paracetamol")
    with connect(db_file) as c:
        assert len(repo.get_medicines(c, review_id)) == 1
