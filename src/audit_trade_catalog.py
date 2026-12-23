from __future__ import annotations

import csv
import json
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

from src.bps_client import BpsApiError, BpsClient
from src.config import AUDIT_DIR, BPS_DOMAIN_NASIONAL

KEYWORDS = [
    "ekspor",
    "impor",
    "HS",
    "negara tujuan",
    "negara asal",
    "pelabuhan",
    "provinsi",
    "volume",
]

# Filter tambahan agar keyword umum ("provinsi", "volume") hanya menampilkan yang relevan perdagangan
TRADE_TERMS = (
    "ekspor",
    "impor",
    "sitc",
    "hs",
    "migas",
    "perdagangan",
    "pelabuhan",
    "negara",
    "unit value",
    "cif",
    "fob",
)

CANDIDATE_VAR_IDS = [
    2380,  # Nilai Ekspor Nonmigas Bulanan Menurut Negara Tujuan
    2382,  # Nilai Ekspor Migas Bulanan Menurut Negara Tujuan
    2309,  # Nilai Ekspor Bulanan Menurut Golongan Barang SITC
    2359,  # Nilai Impor Bulanan Menurut Golongan Barang SITC
    2538,  # Indeks Unit Value Ekspor Bulanan menurut Kode HS 2 Digit (2023=100)
    2493,  # Indeks Harga Ekspor HS 2 Digit (2023=100)
    2494,  # Indeks Harga Impor HS 2 Digit (2023=100)
    2365,  # Nilai Impor Nonmigas Bulanan Menurut Pelabuhan Bongkar
    1492,  # Volume Ekspor Menurut Golongan SITC
    1493,  # Volume Impor Menurut Golongan SITC
]

DIM_MODELS = [
    ("th", 5),
    ("turtahun", 5),
    ("vervar", 1),
    ("turvar", 1),
]


def is_trade_relevant(row: dict[str, Any]) -> bool:
    haystack = f"{row.get('title', '')} {row.get('sub_name', '')}".lower()
    return any(term in haystack for term in TRADE_TERMS)


def save_catalog_csv(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["var_id", "title", "unit", "sub_name", "def_val", "matched_keywords"]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "var_id": row.get("var_id"),
                    "title": row.get("title"),
                    "unit": row.get("unit"),
                    "sub_name": row.get("sub_name"),
                    "def_val": row.get("def"),
                    "matched_keywords": ";".join(sorted(row["_keywords"])),
                }
            )


def crawl_catalog(client: BpsClient) -> list[dict[str, Any]]:
    catalog: dict[str, dict[str, Any]] = {}

    for kw in KEYWORDS:
        encoded = quote(kw, safe="")
        path = f"list/model/var/domain/{BPS_DOMAIN_NASIONAL}/keyword/{encoded}"
        try:
            items, meta = client.fetch_paginated(path)
        except BpsApiError as exc:
            print(f"[WARN] Keyword '{kw}' gagal: {exc}")
            continue

        kept = 0
        for row in items:
            if not is_trade_relevant(row):
                continue
            vid = str(row.get("var_id"))
            if vid not in catalog:
                entry = dict(row)
                entry["_keywords"] = {kw}
                catalog[vid] = entry
            else:
                catalog[vid]["_keywords"].add(kw)
            kept += 1

        print(f"Keyword '{kw}': total_api={meta.get('total', 0)} | pages={meta.get('pages', 0)} | trade_kept={kept}")
        time.sleep(0.4)

    rows = sorted(catalog.values(), key=lambda r: int(r.get("var_id") or 0))
    return rows


def inspect_dimensions(client: BpsClient, var_ids: list[int]) -> dict[str, Any]:
    results: dict[str, Any] = {}

    for vid in var_ids:
        print(f"\n--- Audit Dimensi var_id={vid} ---")
        var_info: dict[str, Any] = {}
        for model, max_pages in DIM_MODELS:
            path = f"list/model/{model}/domain/{BPS_DOMAIN_NASIONAL}/var/{vid}"
            try:
                items, meta = client.fetch_paginated(path, max_pages=max_pages)
            except BpsApiError as exc:
                var_info[model] = {"error": str(exc)}
                print(f"  {model}: [ERROR] {exc}")
                continue

            total = meta.get("total", len(items))
            pages = meta.get("pages", 0)
            keys = list(items[0].keys()) if items else []
            sample = items[:5]
            var_info[model] = {
                "total": total,
                "pages": pages,
                "keys": keys,
                "fetched_count": len(items),
                "sample": sample,
            }
            if model == "th" and items:
                years_preview = [f"{r.get('th_id')}:{r.get('th')}" for r in items]
                print(f"  th (total={total}): {', '.join(years_preview[:8])} ... {', '.join(years_preview[-4:])}")
            else:
                print(f"  {model}: total={total} (pages={pages}) | keys={keys} | sample={sample[:3]}")
            time.sleep(0.3)

        results[str(vid)] = var_info

    return results


def main() -> None:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    client = BpsClient()

    print("=== STEP 1: Crawl Katalog Variabel Perdagangan (Semua Halaman) ===")
    catalog_rows = crawl_catalog(client)
    csv_path = AUDIT_DIR / "catalog_trade_vars.csv"
    save_catalog_csv(catalog_rows, csv_path)
    print(f"\nTotal variabel unik tersimpan: {len(catalog_rows)} -> {csv_path}")

    print("\n--- Variabel Tambahan di Luar Hasil Halaman 1 Awal ---")
    already_seen = {
        196, 719, 1261, 1492, 1494, 1753, 1979, 2172, 2309, 2310,
        497, 1493, 1495, 1754, 1837, 1838, 2173, 2356, 2359, 2365,
        2538, 2493, 2494, 2380, 2382,
    }
    for row in catalog_rows:
        if int(row["var_id"]) not in already_seen:
            print(f"  - [var_id={row['var_id']}] {row['title']} | unit={row.get('unit')} | sub={row.get('sub_name')}")

    print("\n=== STEP 2: Audit Dimensi Kandidat Utama ===")
    dim_audit = inspect_dimensions(client, CANDIDATE_VAR_IDS)
    dim_path = AUDIT_DIR / "candidate_dimensions.json"
    with dim_path.open("w", encoding="utf-8") as f:
        json.dump(dim_audit, f, ensure_ascii=False, indent=2)
    print(f"\nSelesai. Audit dimensi tersimpan di: {dim_path}")


if __name__ == "__main__":
    main()