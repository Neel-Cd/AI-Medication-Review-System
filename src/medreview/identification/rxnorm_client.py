"""Small client for the free RxNorm web service (RxNav). Uses only the standard library.

Network access is isolated here. Tests pass in a fake `fetch` function, so they never
touch the internet.
"""
from __future__ import annotations

import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from medreview.config import RXNORM_BASE_URL, RXNORM_TIMEOUT_SECONDS

_TIMEOUT_ERRORS = (socket.timeout, TimeoutError)


class RxNormError(Exception):
    """Base class for all RxNorm problems."""


class RxNormTimeout(RxNormError):
    """RxNorm did not answer in time."""


class RxNormNetworkError(RxNormError):
    """Could not reach RxNorm (no internet, DNS problem, blocked)."""


class RxNormResponseError(RxNormError):
    """RxNorm answered, but with an error or unreadable data."""


def _urllib_fetch(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "AI-Medication-Review/0.1 (hackathon project)",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def _dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _to_float(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class RxNormClient:
    def __init__(self, base_url: str = RXNORM_BASE_URL,
                 timeout: float = RXNORM_TIMEOUT_SECONDS,
                 fetch: Optional[Callable[[str, float], bytes]] = None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._fetch = fetch or _urllib_fetch

    # ---------- low level ----------

    def _get_json(self, path: str, params: Optional[Dict[str, Any]] = None) -> dict:
        url = f"{self.base_url}/{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        try:
            raw = self._fetch(url, self.timeout)
        except RxNormError:
            raise
        except _TIMEOUT_ERRORS as exc:
            raise RxNormTimeout("RxNorm did not answer in time.") from exc
        except urllib.error.HTTPError as exc:
            raise RxNormResponseError(f"RxNorm returned HTTP error {exc.code}.") from exc
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, _TIMEOUT_ERRORS):
                raise RxNormTimeout("RxNorm did not answer in time.") from exc
            raise RxNormNetworkError("Could not reach RxNorm.") from exc
        except OSError as exc:
            raise RxNormNetworkError("Could not reach RxNorm.") from exc

        try:
            data = json.loads(raw)
        except (ValueError, TypeError) as exc:
            raise RxNormResponseError("RxNorm sent data that could not be read.") from exc
        if not isinstance(data, dict):
            raise RxNormResponseError("RxNorm sent data in an unexpected shape.")
        return data

    @staticmethod
    def _check_rxcui(rxcui: Any) -> str:
        text = str(rxcui).strip()
        if not text.isdigit():
            raise ValueError("rxcui must be digits only")
        return text

    # ---------- RxNorm calls ----------

    def find_rxcui_by_name(self, name: str) -> List[str]:
        """Exact (then normalized) name lookup. Returns RxCUIs; empty list if none."""
        data = self._get_json("rxcui.json", {"name": name, "search": 2})
        ids = _list(_dict(data.get("idGroup")).get("rxnormId"))
        return [str(i) for i in ids if str(i).isdigit()]

    def approximate_search(self, term: str, max_entries: int = 10) -> List[Dict[str, Any]]:
        """Closest-name search. Returns [{"rxcui", "score"}], best score first, no repeats."""
        data = self._get_json("approximateTerm.json",
                              {"term": term, "maxEntries": max_entries})
        rows = _list(_dict(data.get("approximateGroup")).get("candidate"))
        best: Dict[str, Optional[float]] = {}
        for row in rows:
            row = _dict(row)
            rxcui = str(row.get("rxcui") or "").strip()
            if not rxcui.isdigit():
                continue
            score = _to_float(row.get("score"))
            old = best.get(rxcui)
            if rxcui not in best or (score is not None and (old is None or score > old)):
                best[rxcui] = score
        ordered = sorted(best.items(), key=lambda item: -(item[1] if item[1] is not None else -1))
        return [{"rxcui": rxcui, "score": score} for rxcui, score in ordered]

    def get_properties(self, rxcui: Any) -> Optional[Dict[str, Optional[str]]]:
        """Name and term type (tty) of one RxCUI, or None if RxNorm has no record."""
        rxcui = self._check_rxcui(rxcui)
        data = self._get_json(f"rxcui/{rxcui}/properties.json")
        props = _dict(data.get("properties"))
        if not props.get("rxcui") or not props.get("name"):
            return None
        return {"rxcui": str(props["rxcui"]), "name": str(props["name"]),
                "tty": props.get("tty") or None}

    def get_ingredient_names(self, rxcui: Any) -> List[str]:
        """Generic ingredient name(s) related to an RxCUI (useful for brand names)."""
        rxcui = self._check_rxcui(rxcui)
        data = self._get_json(f"rxcui/{rxcui}/related.json", {"tty": "IN"})
        names: List[str] = []
        for group in _list(_dict(data.get("relatedGroup")).get("conceptGroup")):
            for prop in _list(_dict(group).get("conceptProperties")):
                name = _dict(prop).get("name")
                if name and name not in names:
                    names.append(str(name))
        return names
