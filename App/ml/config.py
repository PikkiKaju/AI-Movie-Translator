import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[2]

load_dotenv(BASE_DIR / ".env", override=False)

CEFR_MODEL_ID = os.getenv("CEFR_MODEL_ID", "").strip()
HF_TOKEN = os.getenv("HF_TOKEN") or None

if not CEFR_MODEL_ID:
    raise ValueError("Missing CEFR_MODEL_ID environment variable")