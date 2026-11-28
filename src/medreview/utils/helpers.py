"""Small shared helpers."""
from pathlib import Path

import streamlit as st


def load_css(css_path: Path) -> None:
    """Read a CSS file and apply it to the current Streamlit page."""
    if css_path.exists():
        st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>",
                    unsafe_allow_html=True)
