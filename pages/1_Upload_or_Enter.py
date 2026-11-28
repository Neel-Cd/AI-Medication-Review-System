"""Page 1: type in medicines, review them, then save. Photo upload comes in a later step."""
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
    st.session_state.editor_version = st.session_state.get("editor_version", 0) + 1


if "stage" not in st.session_state:
    reset_page()


def to_table(items) -> pd.DataFrame:
    """Show entries or saved medicines in a simple table."""
    return pd.DataFrame(
        [{"Medicine name": getattr(i, "name", None) or getattr(i, "raw_name", ""),
          "Strength": i.strength or "", "Frequency": i.frequency or "",
          "Duration": i.duration or ""} for i in items])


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

# ---------- Stage 3: saved ----------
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
    st.caption("Names are not matched to a drug database yet. "
               "Safety checks are added in later steps.")
    if st.button("Start a new list"):
        reset_page()
        st.rerun()

st.markdown(f'<div class="mr-notice"><strong>Please note.</strong> {DISCLAIMER}</div>',
            unsafe_allow_html=True)
