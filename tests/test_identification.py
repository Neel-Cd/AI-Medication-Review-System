"""Identification tests. Medicine names and RxCUIs are fake; no internet is used."""
import json
import socket
import urllib.error
from urllib.parse import parse_qs, urlparse

import pytest

from medreview.database import repository as repo
from medreview.database.connection import connect
from medreview.extraction.manual_entry import MedicineEntry, save_manual_review
from medreview.identification.confirmation import confirm_match
from medreview.identification.matcher import MatchCandidate, identify_medicine
from medreview.identification.rxnorm_client import RxNormClient


# ---------- fake RxNorm ----------

def make_client(routes):
    """routes: key -> JSON dict or Exception. Keys look like
    'rxcui.json?name=exampil', 'approximateTerm.json?term=exampl', 'rxcui/10001/properties.json'.
    """
    def fetch(url, timeout):
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        key = parsed.path.split("/REST/", 1)[1]
        if "name" in query:
            key += "?name=" + query["name"][0].lower()
        if "term" in query:
            key += "?term=" + query["term"][0].lower()
        if key not in routes:
            raise AssertionError(f"unexpected request: {key}")
        value = routes[key]
        if isinstance(value, Exception):
            raise value
        return json.dumps(value).encode()
    return RxNormClient(fetch=fetch)


def ids(*rxcuis):
    return {"idGroup": {"name": "x", "rxnormId": list(rxcuis)}}


NO_IDS = {"idGroup": {"name": "x"}}


def props(rxcui, name, tty):
    return {"properties": {"rxcui": rxcui, "name": name, "tty": tty}}


def approx(*pairs):
    return {"approximateGroup": {"candidate": [
        {"rxcui": r, "rxaui": str(n), "score": s, "rank": str(n)}
        for n, (r, s) in enumerate(pairs, 1)]}}


def related(*names):
    return {"relatedGroup": {"conceptGroup": [{"tty": "IN", "conceptProperties": [
        {"rxcui": "9", "name": n, "tty": "IN"} for n in names]}]}}


def assert_never_verified(result):
    assert result.confidence in ("Possible", "Uncertain")
    assert result.needs_confirmation is True


# ---------- matching ----------

def test_exact_generic_name_is_possible_not_verified():
    client = make_client({
        "rxcui.json?name=examplamol": ids("10001"),
        "rxcui/10001/properties.json": props("10001", "Examplamol", "IN"),
    })
    result = identify_medicine("  Examplamol ", client)
    assert result.original_name == "Examplamol"
    assert (result.status, result.confidence) == ("match", "Possible")
    only = result.candidates[0]
    assert (only.rxcui, only.name, only.match_type, only.kind) == (
        "10001", "Examplamol", "exact", "generic ingredient")
    assert_never_verified(result)


def test_brand_name_shows_generic_ingredient():
    client = make_client({
        "rxcui.json?name=exampil": ids("10002"),
        "rxcui/10002/properties.json": props("10002", "Exampil", "BN"),
        "rxcui/10002/related.json": related("Examplamol"),
    })
    result = identify_medicine("Exampil", client)
    candidate = result.candidates[0]
    assert candidate.kind == "brand name"
    assert candidate.ingredient_names == ["Examplamol"]
    assert result.confidence == "Possible"


def test_misspelled_name_gives_uncertain_close_match():
    client = make_client({
        "rxcui.json?name=examplmol": NO_IDS,
        "approximateTerm.json?term=examplmol": approx(("10001", "85")),
        "rxcui/10001/properties.json": props("10001", "Examplamol", "IN"),
    })
    result = identify_medicine("Examplmol", client)
    assert (result.status, result.confidence) == ("match", "Uncertain")
    assert result.candidates[0].match_type == "approximate"
    assert result.candidates[0].score == 85.0
    assert_never_verified(result)


def test_multiple_close_matches_are_uncertain_sorted_and_deduped():
    client = make_client({
        "rxcui.json?name=exampl": NO_IDS,
        "approximateTerm.json?term=exampl": approx(
            ("10003", "50"), ("10001", "90"), ("10003", "70"), ("10002", "80")),
        "rxcui/10001/properties.json": props("10001", "Examplamol", "IN"),
        "rxcui/10002/properties.json": props("10002", "Exampil", "BN"),
        "rxcui/10003/properties.json": props("10003", "Exampramine", "IN"),
        "rxcui/10002/related.json": related("Examplamol"),
    })
    result = identify_medicine("Exampl", client)
    assert (result.status, result.confidence) == ("multiple", "Uncertain")
    assert [c.rxcui for c in result.candidates] == ["10001", "10002", "10003"]  # best score first
    assert_never_verified(result)


def test_several_exact_ids_are_uncertain():
    client = make_client({
        "rxcui.json?name=exampl": ids("10001", "10002"),
        "rxcui/10001/properties.json": props("10001", "Examplamol", "IN"),
        "rxcui/10002/properties.json": props("10002", "Exampil", "BN"),
        "rxcui/10002/related.json": related("Examplamol"),
    })
    result = identify_medicine("Exampl", client)
    assert (result.status, result.confidence) == ("multiple", "Uncertain")


def test_no_match_at_all():
    client = make_client({
        "rxcui.json?name=qqqq": NO_IDS,
        "approximateTerm.json?term=qqqq": {"approximateGroup": {"candidate": []}},
    })
    result = identify_medicine("qqqq", client)
    assert (result.status, result.confidence, result.candidates) == ("none", "Uncertain", [])
    assert "No match" in result.message


def test_timeout_is_reported_not_raised():
    client = make_client({"rxcui.json?name=examplamol": socket.timeout("slow")})
    result = identify_medicine("Examplamol", client)
    assert (result.status, result.confidence) == ("error", "Uncertain")
    assert "too long" in result.message
    assert result.original_name == "Examplamol"


def test_network_error_is_reported_not_raised():
    client = make_client({"rxcui.json?name=examplamol": urllib.error.URLError("offline")})
    result = identify_medicine("Examplamol", client)
    assert result.status == "error" and "internet" in result.message


def test_bad_server_reply_is_reported_not_raised():
    error = urllib.error.HTTPError("http://x", 500, "Server Error", {}, None)
    result = identify_medicine("Examplamol", make_client({"rxcui.json?name=examplamol": error}))
    assert result.status == "error" and "try again later" in result.message


def test_failed_ingredient_lookup_keeps_the_match():
    client = make_client({
        "rxcui.json?name=exampil": ids("10002"),
        "rxcui/10002/properties.json": props("10002", "Exampil", "BN"),
        "rxcui/10002/related.json": socket.timeout("slow"),
    })
    result = identify_medicine("Exampil", client)
    assert result.status == "match"
    assert result.candidates[0].ingredient_names == []


def test_empty_name_is_rejected():
    with pytest.raises(ValueError):
        identify_medicine("   ", make_client({}))


# ---------- confirmation ----------

def test_confirm_match_saves_rxnorm_data_and_keeps_original_name(tmp_path):
    db = tmp_path / "test.db"
    review_id = save_manual_review([MedicineEntry("exampil 500", "500 mg")], db_path=db)
    with connect(db) as conn:
        medicine = repo.get_medicines(conn, review_id)[0]
    assert medicine.confidence == "Uncertain" and medicine.rxcui is None

    candidate = MatchCandidate("10002", "Exampil", "BN", "exact")
    assert confirm_match(medicine.id, candidate, db_path=db) is True

    with connect(db) as conn:
        saved = repo.get_medicines(conn, review_id)[0]
    assert saved.raw_name == "exampil 500"          # original kept
    assert saved.strength == "500 mg"               # other fields untouched
    assert (saved.normalized_name, saved.rxcui, saved.confidence) == (
        "Exampil", "10002", "Verified")


def test_confirm_match_unknown_medicine(tmp_path):
    candidate = MatchCandidate("10002", "Exampil", "BN", "exact")
    assert confirm_match(999, candidate, db_path=tmp_path / "test.db") is False
