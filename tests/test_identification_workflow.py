"""Integration-logic tests for the page workflow. All RxNorm answers are fake; no internet."""
import json
import socket
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

from medreview.database import repository as repo
from medreview.database.connection import connect
from medreview.extraction.manual_entry import MedicineEntry, save_manual_review
from medreview.identification.matcher import (
    IdentificationResult, MatchCandidate, identify_medicine,
)
from medreview.identification.rxnorm_client import RxNormClient
from medreview.identification.workflow import (
    MatchCache, candidate_rows, confirm_selected, current_confidence,
)
from medreview.models import Medicine


# ---------- fakes ----------

def make_client(routes, calls=None):
    def fetch(url, timeout):
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        key = parsed.path.split("/REST/", 1)[1]
        if "name" in query:
            key += "?name=" + query["name"][0].lower()
        if "term" in query:
            key += "?term=" + query["term"][0].lower()
        if calls is not None:
            calls.append(key)
        if key not in routes:
            raise AssertionError(f"unexpected request: {key}")
        value = routes[key]
        if isinstance(value, Exception):
            raise value
        return json.dumps(value).encode()
    return RxNormClient(fetch=fetch)


BRAND_ROUTES = {
    "rxcui.json?name=exampil": {"idGroup": {"rxnormId": ["10002"]}},
    "rxcui/10002/properties.json": {"properties": {"rxcui": "10002", "name": "Exampil", "tty": "BN"}},
    "rxcui/10002/related.json": {"relatedGroup": {"conceptGroup": [
        {"tty": "IN", "conceptProperties": [{"rxcui": "9", "name": "Examplamol", "tty": "IN"}]}]}},
}


def fake_result(status="match", confidence="Possible", candidates=None):
    return IdentificationResult("x", status, confidence, candidates or [], "msg")


def medicine(confidence="Uncertain"):
    return Medicine(id=1, review_id=1, raw_name="exampil", confidence=confidence)


# ---------- cache ----------

def test_cache_avoids_repeat_lookups_and_ignores_case_and_spaces():
    calls = []
    cache = MatchCache(lookup=lambda name: calls.append(name) or fake_result())
    cache.find("Exampil")
    cache.find("  exampil ")
    cache.find("EXAMPIL")
    assert calls == ["Exampil"]
    cache.find("Other")
    assert len(calls) == 2


def test_cache_does_not_keep_errors_so_retry_works():
    calls = []
    cache = MatchCache(lookup=lambda name: calls.append(name) or fake_result("error", "Uncertain"))
    cache.find("Exampil")
    cache.find("Exampil")
    assert len(calls) == 2


def test_cache_keeps_no_match_results_and_can_be_cleared():
    calls = []
    cache = MatchCache(lookup=lambda name: calls.append(name) or fake_result("none", "Uncertain"))
    cache.find("qqqq")
    cache.find("qqqq")
    assert len(calls) == 1
    cache.clear()
    cache.find("qqqq")
    assert len(calls) == 2


def test_cache_rejects_empty_name():
    with pytest.raises(ValueError):
        MatchCache(lookup=lambda name: fake_result()).find("  ")


def test_cache_with_real_matcher_makes_each_api_call_once():
    calls = []
    cache = MatchCache(lookup=lambda name: identify_medicine(name, make_client(BRAND_ROUTES, calls)))
    cache.find("Exampil")
    first_count = len(calls)
    assert first_count == 3                       # id lookup, properties, ingredients
    cache.find("exampil")
    assert len(calls) == first_count              # second time: no API calls


# ---------- display helpers ----------

def test_candidate_rows_show_name_type_ingredients_and_rxcui():
    result = identify_medicine("Exampil", make_client(BRAND_ROUTES))
    assert candidate_rows(result) == [{
        "Name": "Exampil", "Type": "brand name", "Ingredients": "Examplamol",
        "RxCUI": "10002", "Match": "Exact name"}]


def test_candidate_rows_ingredient_fallbacks():
    generic = MatchCandidate("10001", "Examplamol", "IN", "exact")
    product = MatchCandidate("10003", "Examplamol 500 MG Oral Tablet", "SCD", "approximate", 70.0)
    rows = candidate_rows(fake_result("multiple", "Uncertain", [generic, product]))
    assert rows[0]["Ingredients"] == "Examplamol"
    assert rows[1]["Ingredients"] == "Not available"
    assert rows[1]["Type"] == "generic product" and rows[1]["Match"] == "Close match"


def test_current_confidence_only_verified_when_confirmed():
    assert current_confidence(medicine("Verified"), fake_result("match", "Possible")) == "Verified"
    assert current_confidence(medicine(), fake_result("match", "Possible")) == "Possible"
    assert current_confidence(medicine(), fake_result("multiple", "Uncertain")) == "Uncertain"
    assert current_confidence(medicine(), None) == "Uncertain"


# ---------- confirming ----------

def test_searching_never_changes_the_database(tmp_path):
    db = tmp_path / "test.db"
    review_id = save_manual_review([MedicineEntry("exampil", "500 mg")], db_path=db)
    MatchCache(lookup=lambda n: identify_medicine(n, make_client(BRAND_ROUTES))).find("exampil")
    with connect(db) as conn:
        med = repo.get_medicines(conn, review_id)[0]
    assert (med.confidence, med.rxcui, med.normalized_name) == ("Uncertain", None, None)


def test_user_confirmation_makes_only_that_medicine_verified(tmp_path):
    db = tmp_path / "test.db"
    review_id = save_manual_review(
        [MedicineEntry("exampil", "500 mg", "twice daily", "5 days"), MedicineEntry("other")],
        db_path=db)
    with connect(db) as conn:
        first, second = repo.get_medicines(conn, review_id)

    result = identify_medicine("exampil", make_client(BRAND_ROUTES))
    assert result.confidence == "Possible"
    assert confirm_selected(first.id, result, "10002", db_path=db) is True

    with connect(db) as conn:
        first, second = repo.get_medicines(conn, review_id)
    assert (first.confidence, first.rxcui, first.normalized_name) == ("Verified", "10002", "Exampil")
    assert first.raw_name == "exampil"                                  # original kept
    assert (first.strength, first.frequency, first.duration) == ("500 mg", "twice daily", "5 days")
    assert (second.confidence, second.rxcui) == ("Uncertain", None)     # untouched


def test_cannot_confirm_a_candidate_that_was_not_suggested(tmp_path):
    db = tmp_path / "test.db"
    review_id = save_manual_review([MedicineEntry("exampil")], db_path=db)
    with connect(db) as conn:
        med = repo.get_medicines(conn, review_id)[0]
    result = identify_medicine("exampil", make_client(BRAND_ROUTES))
    with pytest.raises(ValueError):
        confirm_selected(med.id, result, "99999", db_path=db)
    with connect(db) as conn:
        assert repo.get_medicines(conn, review_id)[0].confidence == "Uncertain"


def test_nothing_to_confirm_after_no_match_or_error(tmp_path):
    for status in ("none", "error"):
        with pytest.raises(ValueError):
            confirm_selected(1, fake_result(status, "Uncertain"), "10002",
                             db_path=tmp_path / "test.db")


def test_api_error_leaves_medicine_unconfirmed_and_retry_can_succeed(tmp_path):
    db = tmp_path / "test.db"
    review_id = save_manual_review([MedicineEntry("exampil")], db_path=db)
    state = {"fail": True}

    def lookup(name):
        routes = {"rxcui.json?name=exampil": socket.timeout("slow")} if state["fail"] else BRAND_ROUTES
        return identify_medicine(name, make_client(routes))

    cache = MatchCache(lookup=lookup)
    failed = cache.find("exampil")
    assert failed.status == "error" and "too long" in failed.message
    state["fail"] = False
    retry = cache.find("exampil")
    assert retry.status == "match"
    with connect(db) as conn:
        med = repo.get_medicines(conn, review_id)[0]
    assert confirm_selected(med.id, retry, retry.candidates[0].rxcui, db_path=db) is True


# ---------- page guard ----------

def test_page_compiles_and_has_no_direct_sql():
    page = Path(__file__).resolve().parents[1] / "pages" / "1_Upload_or_Enter.py"
    source = page.read_text(encoding="utf-8")
    compile(source, str(page), "exec")
    for word in ("SELECT ", "INSERT ", "UPDATE ", "DELETE FROM", "execute("):
        assert word not in source
