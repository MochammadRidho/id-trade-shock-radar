from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from src.config import AUDIT_DIR, BPS_BASE_URL, BPS_DOMAIN_NASIONAL, get_api_key

KEYWORDS = ["ekspor", "impor", "HS", "negara tujuan"]


def build_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"Accept": "application/json"})
    return session


def search_bps_vars(
    session: requests.Session,
    keyword: str,
    api_key: str,
    domain: str = BPS_DOMAIN_NASIONAL,
) -> dict[str, Any]:
    encoded_kw = quote(keyword)
    url = f"{BPS_BASE_URL}/list/model/var/domain/{domain}/keyword/{encoded_kw}/key/{api_key}/"
    resp = session.get(url, timeout=30)
    resp.raise_for_status()
    return resp.json()


def save_json(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def summarize_results(keyword: str, payload: dict[str, Any]) -> None:
    availability = payload.get("data-availability")
    status = payload.get("status")
    print(f"\n=== Keyword: '{keyword}' | status={status} | data-availability={availability} ===")

    data = payload.get("data")
    if not isinstance(data, list) or len(data) < 2:
        print(f"Top-level keys: {list(payload.keys())}")
        return

    meta, items = data[0], data[1]
    print(f"Meta: {meta}")
    if not isinstance(items, list):
        print(f"Unexpected items type: {type(items)}")
        return

    print(f"Ditemukan {len(items)} item di halaman 1 (menampilkan maks 15):")
    for row in items[:15]:
        var_id = row.get("var_id")
        title = row.get("title")
        unit = row.get("unit")
        sub_name = row.get("sub_name")
        print(f"  - [var_id={var_id}] {title} | unit={unit} | sub={sub_name}")


def main() -> None:
    api_key = get_api_key()
    session = build_session()
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)

    for kw in KEYWORDS:
        try:
            payload = search_bps_vars(session, kw, api_key)
        except requests.RequestException as exc:
            print(f"[ERROR] Gagal query keyword '{kw}': {exc}")
            continue

        safe_name = kw.lower().replace(" ", "_")
        save_json(payload, AUDIT_DIR / f"vars_{safe_name}.json")
        summarize_results(kw, payload)
        time.sleep(0.5)

    print(f"\nSelesai. Raw JSON audit tersimpan di: {AUDIT_DIR}")


if __name__ == "__main__":
    main()