"""Configuration file for the Vignan RAG Agent.

CUSTOMIZE THIS FILE:
- Change DATA_PATH to point to your knowledge base JSON file
- Update MODEL_NAME if you want a different embedding model
- Adjust TOP_K for more/fewer search results
- Modify SUPPORTED_LANGUAGES to add/remove languages
"""

import os
from pathlib import Path

_BASE_DIR = Path(__file__).parent

# =============================================================================
# DATA CONFIGURATION - CHANGE THIS FOR YOUR USE CASE
# =============================================================================

# Path to your knowledge base JSON file
# The JSON should have this structure:
# {
#   "university_name": "Your University",
#   "documents": [
#     {"id": "1", "category": "Category", "title": "Title", "content": "Content"},
#     ...
#   ]
# }
DATA_PATH = str(_BASE_DIR / "data" / "vignan_counselling_dataset.json")

# One-time preprocessed knowledge base used by FAISS at runtime.
# Build this file once using build_kb.py.
KB_TEXT_PATH = str(_BASE_DIR / "knowledge" / "processed" / "knowledge_base.txt")

# Structured source for numeric answers (fees/hostel charges/transport charges).
STRUCTURED_NUMERIC_JSON = str(_BASE_DIR / "data" / "vignan_database_content.json")

# High-priority Q&A source. Exact/near matches should use this before FAISS/static.
QA_PRIORITY_XLSX_PATH = os.getenv(
    "QA_PRIORITY_XLSX_PATH",
    r"C:\Users\aaksh\Downloads\QA Sessions for AI .xlsx",
)

# =============================================================================
# MODEL CONFIGURATION
# =============================================================================

# SentenceTransformer model for embeddings
# Options: "all-MiniLM-L6-v2" (fast, smaller), "all-mpnet-base-v2" (slower, better)
MODEL_NAME = "all-MiniLM-L6-v2"

# Number of similar documents to retrieve for each query
TOP_K = 7

# =============================================================================
# LANGUAGE CONFIGURATION
# =============================================================================

# Supported languages with speech recognition codes
SUPPORTED_LANGUAGES = {
    "english": {"code": "en", "sr_code": "en-IN", "name": "English"},
    "hindi": {"code": "hi", "sr_code": "hi-IN", "name": "Hindi"},
    "telugu": {"code": "te", "sr_code": "te-IN", "name": "Telugu"},
    "tamil": {"code": "ta", "sr_code": "ta-IN", "name": "Tamil"},
    "kannada": {"code": "kn", "sr_code": "kn-IN", "name": "Kannada"},
    "malayalam": {"code": "ml", "sr_code": "ml-IN", "name": "Malayalam"},
    "marathi": {"code": "mr", "sr_code": "mr-IN", "name": "Marathi"},
    "bengali": {"code": "bn", "sr_code": "bn-IN", "name": "Bengali"},
    "gujarati": {"code": "gu", "sr_code": "gu-IN", "name": "Gujarati"},
}

# Default language
DEFAULT_LANGUAGE = "english"

# =============================================================================
# VOICE SETTINGS
# =============================================================================

# Speech recognition timeout (seconds)
LISTEN_TIMEOUT = 8

# Maximum phrase duration (seconds)
PHRASE_TIME_LIMIT = 12

# Ambient noise adjustment duration (seconds)
NOISE_CALIBRATION_TIME = 1.5

# Maximum consecutive listen failures before auto-switching to text mode
MAX_LISTEN_FAILURES = 3

# =============================================================================
# GREETING SETTINGS
# =============================================================================

# Custom greeting message (leave empty for time-based greeting)
CUSTOM_GREETING = ""

# Lunch time reminder (set to None to disable)
LUNCH_REMINDER = {
    "start_hour": 12,  # 12 PM
    "end_hour": 16,    # 4 PM
    "message": "It's lunchtime; the boys hostel is serving lunch now."
}
