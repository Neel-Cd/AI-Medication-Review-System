"""RxNorm client tests. All API answers are fake; no internet is used."""
import json
import socket
import urllib.error
import urllib.request

import pytest

from medreview.identification.rxnorm_client import (
    RxNormClient, RxNormNetworkError, RxNormResponseError, RxNormTimeout,
)


def client_with(payload):
    """Client whose fetch returns `payload` (dict -> JSON, bytes -> raw, Exception -> raised)."""
    calls = []

    def fetch(url, timeout):
        calls.append((url, timeout))
        if isinstance(payload, Exception):
            raise payload
        return payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    client = RxNormClient(fetch=fetch, timeout=7)
    client.calls = calls
    return client


def test_find_rxcui_by_name_returns_ids_and_builds_url():
    client = client_with({"idGroup": {"name": "x", "rxnormId": ["10001", "10002"]}})
    assert client.find_rxcui_by_name("Exam pil") == ["10001", "10002"]
    url, timeout = client.calls[0]
    assert url.startswith("https://rxnav.nlm.nih.gov/REST/rxcui.json?")
    assert "name=Exam+pil" in url
    assert timeout == 7


def test_find_rxcui_by_name_no_match():
    assert client_with({"idGroup": {"name": "x"}}).find_rxcui_by_name("zzz") == []


def test_approximate_search_dedupes_and_sorts_by_score():
    client = client_with({"approximateGroup": {"candidate": [
        {"rxcui": "10002", "rxaui": "1", "score": "60.5", "rank": "1"},
        {"rxcui": "10001", "rxaui": "2", "score": "80", "rank": "2"},
        {"rxcui": "10002", "rxaui": "3", "score": "75", "rank": "3"},
        {"rxaui": "4", "score": "99"},                       # no rxcui: ignored
    ]}})
    assert client.approximate_search("exampl") == [
        {"rxcui": "10001", "score": 80.0}, {"rxcui": "10002", "score": 75.0}]


def test_approximate_search_empty():
    assert client_with({"approximateGroup": {"candidate": []}}).approximate_search("x") == []
    assert client_with({"approximateGroup": {}}).approximate_search("x") == []


def test_get_properties():
    client = client_with({"properties": {"rxcui": "10001", "name": "Examplamol", "tty": "IN"}})
    assert client.get_properties("10001") == {"rxcui": "10001", "name": "Examplamol", "tty": "IN"}
    assert client_with({}).get_properties("10001") is None


def test_get_ingredient_names():
    client = client_with({"relatedGroup": {"conceptGroup": [
        {"tty": "IN", "conceptProperties": [{"rxcui": "9", "name": "Examplamol", "tty": "IN"}]},
        {"tty": "IN"},
    ]}})
    assert client.get_ingredient_names("10002") == ["Examplamol"]
    assert client_with({"relatedGroup": {}}).get_ingredient_names("10002") == []


def test_rxcui_must_be_digits():
    client = client_with({})
    with pytest.raises(ValueError):
        client.get_properties("10001/../x")
    with pytest.raises(ValueError):
        client.get_ingredient_names("abc")


def test_timeout_errors_are_translated():
    with pytest.raises(RxNormTimeout):
        client_with(socket.timeout("timed out")).find_rxcui_by_name("x")
    with pytest.raises(RxNormTimeout):
        client_with(urllib.error.URLError(socket.timeout("slow"))).find_rxcui_by_name("x")


def test_network_errors_are_translated():
    with pytest.raises(RxNormNetworkError):
        client_with(urllib.error.URLError("no dns")).find_rxcui_by_name("x")
    with pytest.raises(RxNormNetworkError):
        client_with(ConnectionResetError("reset")).find_rxcui_by_name("x")


def test_bad_replies_are_translated():
    http_error = urllib.error.HTTPError("http://x", 503, "Unavailable", {}, None)
    with pytest.raises(RxNormResponseError):
        client_with(http_error).find_rxcui_by_name("x")
    with pytest.raises(RxNormResponseError):
        client_with(b"<html>not json</html>").find_rxcui_by_name("x")
    with pytest.raises(RxNormResponseError):
        client_with(b"[1, 2]").find_rxcui_by_name("x")


def test_default_fetch_sends_timeout_and_headers():
    seen = {}

    class FakeResponse:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return b'{"idGroup": {"rxnormId": ["10001"]}}'

    def fake_urlopen(request, timeout):
        seen["url"], seen["timeout"] = request.full_url, timeout
        seen["accept"] = request.get_header("Accept")
        return FakeResponse()

    original = urllib.request.urlopen
    urllib.request.urlopen = fake_urlopen
    try:
        assert RxNormClient(timeout=3).find_rxcui_by_name("Examplamol") == ["10001"]
    finally:
        urllib.request.urlopen = original
    assert seen["timeout"] == 3 and seen["accept"] == "application/json"
    assert seen["url"].startswith("https://rxnav.nlm.nih.gov/REST/rxcui.json")
