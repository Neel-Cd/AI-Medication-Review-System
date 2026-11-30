"""Page 1: type in medicines, review them, save them, then (optionally) match them
to RxNorm and confirm. Photo upload comes in a later step."""
import re
import sqlite3
import sys
from pathlib import Path

# Lets Python find the code inside src/ even if this page is opened directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
import streamlit as st

from medreview.config import ASSETS_DIR, DEFAULT_LANGUAGE, DISCLAIMER, LANGUAGES
from medreview.extraction.manual_entry import (
    clean_rows, get_saved_medicines, save_manual_review,
)
from medreview.identification.workflow import (
    MatchCache, candidate_rows, confirm_selected, current_confidence,
)
from medreview.utils.helpers import load_css

st.set_page_config(page_title="Enter medicines", page_icon="💊", layout="centered")
load_css(ASSETS_DIR / "css" / "style.css")

# Table column label -> field name used by the backend
COLUMNS = {"Medicine name": "name", "Strength": "strength",
           "Frequency": "frequency", "Duration": "duration"}


def blank_table() -> pd.DataFrame:
    return pd.DataFrame({label: ["", "", ""] for label in COLUMNS})


def reset_page() -> None:
    st.session_state.stage = "edit"
    st.session_state.rows = blank_table()
    st.session_state.entries = []
    st.session_state.review_language = DEFAULT_LANGUAGE
    st.session_state.saved_id = None
    st.session_state.results = {}          # medicine id -> latest match result
    st.session_state.editor_version = st.session_state.get("editor_version", 0) + 1


if "stage" not in st.session_state:
    reset_page()
st.session_state.setdefault("results", {})
if "match_cache" not in st.session_state:  # remembers lookups for this browser session
    st.session_state.match_cache = MatchCache()


def to_table(items) -> pd.DataFrame:
    """Show entries or saved medicines in a simple table."""
    return pd.DataFrame(
        [{"Medicine name": getattr(i, "name", None) or getattr(i, "raw_name", ""),
          "Strength": i.strength or "", "Frequency": i.frequency or "",
          "Duration": i.duration or ""} for i in items])


def md_safe(text) -> str:
    """Stop typed text from being read as Markdown formatting."""
    return re.sub(r"([\\`*_\[\]#~<>])", r"\\\1", str(text))


def render_match_block(med) -> None:
    """One saved medicine: find matches, pick one, confirm it."""
    result = st.session_state.results.get(med.id)
    with st.container(border=True):
        details = " · ".join(p for p in (med.strength, med.frequency, med.duration) if p)
        st.markdown(f"**{md_safe(med.raw_name)}**" + (f" — {md_safe(details)}" if details else ""))

        if med.confidence == "Verified":
            st.success(f"Verified: {md_safe(med.normalized_name)} (RxCUI {med.rxcui})")
            return

        if result is None or result.status == "error":   # no pointless repeat searches
            label = "Try again" if result is not None else "Find matches"
            if st.button(label, key=f"find_{med.id}"):
                try:
                    with st.spinner("Searching RxNorm..."):
                        result = st.session_state.match_cache.find(med.raw_name)
                    st.session_state.results[med.id] = result
                except ValueError as exc:
                    st.error(str(exc))

        st.caption(f"Status: {current_confidence(med, result)}")
        if result is None:
            return
        if result.status == "error":
            st.error(result.message)
        elif result.status == "none":
            st.warning(result.message)
        else:
            (st.info if result.status == "match" else st.warning)(result.message)
            st.dataframe(pd.DataFrame(candidate_rows(result)), hide_index=True)
            labels = {c.rxcui: f"{c.name} (RxCUI {c.rxcui})" for c in result.candidates}
            chosen = st.radio("Choose the correct match", options=list(labels),
                              format_func=labels.get, index=None, key=f"pick_{med.id}")
            if st.button("Confirm this match", type="primary",
                         key=f"confirm_{med.id}", disabled=chosen is None):
                try:
                    confirm_selected(med.id, result, chosen)
                except (ValueError, sqlite3.Error, OSError) as exc:
                    st.error(f"The match could not be saved. Details: {exc}")
                else:
                    st.session_state.results.pop(med.id, None)
                    st.rerun()


st.markdown(
    """
    <div class="mr-hero">
      <h1>Enter medicines</h1>
      <p>Type each medicine on its own row. Check the list, then save it.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

# ---------- Stage 1: enter and edit ----------
if st.session_state.stage == "edit":
    st.caption("Click a cell to type. Use the empty last row to add more. "
               "Select a row and press Delete to remove it. "
               "Do not enter patient names or personal details.")
    edited = st.data_editor(
        st.session_state.rows,
        key=f"editor_{st.session_state.editor_version}",
        num_rows="dynamic",
        hide_index=True,
        column_config={
            "Medicine name": st.column_config.TextColumn(
                "Medicine name", help="Required", max_chars=100),
            "Strength": st.column_config.TextColumn(
                "Strength", help="Example: 500 mg", max_chars=50),
            "Frequency": st.column_config.TextColumn(
                "Frequency", help="Example: twice daily", max_chars=50),
            "Duration": st.column_config.TextColumn(
                "Duration", help="Example: 5 days", max_chars=50),
        },
    )
    language = st.selectbox(
        "Report language", options=list(LANGUAGES),
        index=list(LANGUAGES).index(st.session_state.review_language),
        format_func=lambda code: LANGUAGES[code],
    )

    if st.button("Review list", type="primary"):
        rows = [{field: record.get(label) for label, field in COLUMNS.items()}
                for record in edited.to_dict("records")]
        entries, errors = clean_rows(rows)
        if errors:
            for message in errors:
                st.error(message)
        else:
            st.session_state.rows = edited
            st.session_state.entries = entries
            st.session_state.review_language = language
            st.session_state.stage = "confirm"
            st.rerun()

# ---------- Stage 2: confirm ----------
elif st.session_state.stage == "confirm":
    entries = st.session_state.entries
    st.subheader(f"Check your list ({len(entries)} medicine{'s' if len(entries) != 1 else ''})")
    st.dataframe(to_table(entries), hide_index=True)

    save_col, back_col = st.columns(2)
    if save_col.button("Save to database", type="primary"):
        try:
            st.session_state.saved_id = save_manual_review(
                entries, language=st.session_state.review_language)
            st.session_state.stage = "saved"
            st.rerun()
        except (ValueError, sqlite3.Error, OSError) as exc:
            st.error(f"The list could not be saved, so nothing was stored. Details: {exc}")
    if back_col.button("Back to edit"):
        st.session_state.editor_version += 1  # fresh editor, filled from the saved table
        st.session_state.stage = "edit"
        st.rerun()

# ---------- Stage 3: saved, then match ----------
else:
    review_id = st.session_state.saved_id
    try:
        saved = get_saved_medicines(review_id)
    except (sqlite3.Error, OSError) as exc:
        st.error(f"The list was saved, but it could not be read back. Details: {exc}")
        saved = []
    st.success(f"Saved {len(saved)} medicine{'s' if len(saved) != 1 else ''} "
               f"as review #{review_id}.")
    st.dataframe(to_table(saved), hide_index=True)

    st.subheader("Match medicines (optional)")
    st.caption("Look each medicine up in RxNorm, a free drug name database. "
               "Your original names and details are never changed. "
               "Only matches you confirm become Verified. "
               "Matching checks names only. Safety checks are added in later steps.")
    for med in saved:
        render_match_block(med)

    if st.button("Start a new list"):
        reset_page()
        st.rerun()

st.markdown(f'<div class="mr-notice"><strong>Please note.</strong> {DISCLAIMER}</div>',
            unsafe_allow_html=True)
