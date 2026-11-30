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
    """,
    unsafe_allow_html=True,
)

# (key, title, text, page to open). A page of None means that feature is not built yet.
CARDS = [
    ("card_add", "Add medicines",
     "Upload a prescription photo or type the medicines in.",
     "pages/1_Upload_or_Enter.py"),
    ("card_find", "Find problems",
     "Spot duplicates, missing dosage and interactions from trusted sources.",
     None),
    ("card_report", "Read the report",
     "Every finding is labeled Verified, Possible or Uncertain.",
     None),
]

# Each card is the HTML card plus a button that CSS stretches (invisibly) over the card,
# so the whole card is clickable. See "Clickable dashboard cards" in assets/css/style.css.
for column, (key, title, text, page) in zip(st.columns(len(CARDS)), CARDS):
    with column:
        with st.container(key=key):
            st.markdown(
                f'<div class="mr-card"><h3>{title}</h3><p>{text}</p></div>',
                unsafe_allow_html=True,
            )
            if st.button(f"Open {title}", key=f"open_{key}"):
                if page:
                    st.switch_page(page)
                else:
                    st.toast(f"{title} is not built yet. It is added in a later step.")

st.markdown(
    f'<div class="mr-notice"><strong>Please note.</strong> {DISCLAIMER}</div>',
    unsafe_allow_html=True,
)

st.caption("Setup status: skeleton ready. Features are added one module at a time.")
