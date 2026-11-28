"""Home page. Run with:  streamlit run app.py"""
import sys
from pathlib import Path

# Lets Python find the code inside src/ (beginner-friendly, no install needed).
sys.path.insert(0, str(Path(__file__).parent / "src"))

import streamlit as st

from medreview.config import APP_NAME, ASSETS_DIR, DISCLAIMER
from medreview.utils.helpers import load_css

st.set_page_config(page_title=APP_NAME, page_icon="💊", layout="centered")
load_css(ASSETS_DIR / "css" / "style.css")

st.markdown(
    f"""
    <div class="mr-hero">
      <h1>{APP_NAME}</h1>
      <p>Check a prescription for repeated medicines, missing dosage and known
      drug interactions. Get a short safety report.</p>
    </div>

    <div class="mr-grid">
      <div class="mr-card"><h3>Add medicines</h3>
        <p>Upload a prescription photo or type the medicines in.</p></div>
      <div class="mr-card"><h3>Find problems</h3>
        <p>Spot duplicates, missing dosage and interactions from trusted sources.</p></div>
      <div class="mr-card"><h3>Read the report</h3>
        <p>Every finding is labeled Verified, Possible or Uncertain.</p></div>
    </div>

    <div class="mr-notice"><strong>Please note.</strong> {DISCLAIMER}</div>
    """,
    unsafe_allow_html=True,
)

st.caption("Setup status: skeleton ready. Features are added one module at a time.")
