"""Central settings. Other modules import paths and constants from here."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data"
RULES_DIR = DATA_DIR / "rules"
CACHE_DIR = DATA_DIR / "cache"
DB_PATH = DATA_DIR / "app.db"
LOCALES_DIR = PROJECT_ROOT / "locales"
ASSETS_DIR = PROJECT_ROOT / "assets"

APP_NAME = "AI-Assisted Medication Review"
LANGUAGES = {"en": "English", "hi": "हिन्दी", "bn": "বাংলা"}
DEFAULT_LANGUAGE = "en"

DISCLAIMER = (
    "This tool only screens and reports. It does not give medical advice. "
    "It never changes a prescription. Always check with a doctor or pharmacist."
)

# RxNorm (free NIH web service, no API key needed)
RXNORM_BASE_URL = "https://rxnav.nlm.nih.gov/REST"
RXNORM_TIMEOUT_SECONDS = 10
