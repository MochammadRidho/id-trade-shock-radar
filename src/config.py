from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
BRONZE_DIR = DATA_DIR / "bronze"
AUDIT_DIR = BRONZE_DIR / "_audit"
SILVER_DIR = DATA_DIR / "silver"
GOLD_DIR = DATA_DIR / "gold"
WAREHOUSE_PATH = DATA_DIR / "warehouse" / "trade.duckdb"

BPS_BASE_URL = os.getenv("BPS_BASE_URL", "https://webapi.bps.go.id/v1/api").rstrip("/")
BPS_DOMAIN_NASIONAL = "0000"


def get_api_key() -> str:
    key = os.getenv("BPS_API_KEY", "").strip()
    if not key or key == "your_bps_web_api_key_here":
        raise ValueError(
            "BPS_API_KEY belum diset di file .env. Isi API key valid terlebih dahulu."
        )
    return key