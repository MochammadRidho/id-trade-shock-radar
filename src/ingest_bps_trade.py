from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from src.bps_client import BpsApiError, BpsClient
from src.config import AUDIT_DIR, BPS_DOMAIN_NASIONAL, BRONZE_DIR
from src.trade_manifest import TRADE_MANIFEST, TradeVarSpec

RAW_JSON_DIR = BRONZE_DIR / "raw_json"
TABLES_DIR = BRONZE_DIR / "tables"
MANIFEST_DIR = BRONZE_DIR / "_manifest"
PROBE_SAMPLES_DIR = AUDIT_DIR / "samples"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_numeric(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    text = str(val).strip()
    if text in {"", "-", "--", "...", "NA", "N/A", "na", "null", "None"}:
        return None
    cleaned = text.replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def pick_probe_th(th_items: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not th_items:
        return None
    # Utamakan tahun penuh terbaru (2025) agar seluruh turtahun bulanan/triwulanan terlihat
    for preferred in ("2025", "2024"):
        for item in th_items:
            if str(item.get("th", "")).strip() == preferred:
                return item
    return th_items[0]


def fetch_available_th(client: BpsClient, var_id: int) -> list[dict[str, Any]]:
    path = f"list/model/th/domain/{BPS_DOMAIN_NASIONAL}/var/{var_id}"
    items, _ = client.fetch_paginated(path)
    return sorted(items, key=lambda r: int(r.get("th_id") or 0), reverse=True)


def save_json(payload: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def decode_bps_payload(
    payload: dict[str, Any],
    spec: TradeVarSpec,
    requested_th_id: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    availability = payload.get("data-availability")
    datacontent = payload.get("datacontent")
    if availability != "available" or not isinstance(datacontent, dict):
        return [], {
            "availability": availability,
            "last_update": payload.get("last_update"),
            "dc_keys": 0,
            "matched_keys": 0,
            "unmatched_keys": 0,
            "sample_unmatched": [],
            "n_vervar": 0,
            "turvar_labels": [],
            "turtahun_labels": [],
            "rows": 0,
        }

    vervar_list = payload.get("vervar") or [{"val": "", "label": ""}]
    var_list = payload.get("var") or [
        {"val": spec.var_id, "label": spec.slug, "unit": spec.expected_unit}
    ]
    turvar_list = payload.get("turvar") or [{"val": "", "label": ""}]
    tahun_list = payload.get("tahun") or [{"val": requested_th_id, "label": ""}]
    turtahun_list = payload.get("turtahun") or [{"val": "", "label": ""}]

    last_update = payload.get("last_update")
    label_vervar = payload.get("labelvervar", "")

    rows: list[dict[str, Any]] = []
    matched_keys: set[str] = set()

    for vr in var_list:
        vr_val = str(vr.get("val", ""))
        vr_label = str(vr.get("label", ""))
        vr_unit = str(vr.get("unit") or spec.expected_unit or "")
        for vv in vervar_list:
            vv_val = str(vv.get("val", ""))
            vv_label = str(vv.get("label", ""))
            for tv in turvar_list:
                tv_val = str(tv.get("val", ""))
                tv_label = str(tv.get("label", ""))
                for yr in tahun_list:
                    yr_val = str(yr.get("val", ""))
                    yr_label = str(yr.get("label", ""))
                    for tt in turtahun_list:
                        tt_val = str(tt.get("val", ""))
                        tt_label = str(tt.get("label", ""))

                        key = f"{vv_val}{vr_val}{tv_val}{yr_val}{tt_val}"
                        if key not in datacontent:
                            continue

                        matched_keys.add(key)
                        raw_val = datacontent[key]
                        rows.append(
                            {
                                "domain_group": spec.domain_group,
                                "var_id": int(spec.var_id),
                                "var_slug": spec.slug,
                                "var_label": vr_label,
                                "flow": spec.flow,
                                "commodity_scope": spec.commodity_scope,
                                "role": spec.role,
                                "unit": vr_unit,
                                "vervar_group_label": str(label_vervar),
                                "vervar_id": vv_val,
                                "vervar_label_raw": vv_label,
                                "turvar_id": tv_val,
                                "turvar_label": tv_label,
                                "th_id": yr_val,
                                "year_label": yr_label,
                                "turtahun_id": tt_val,
                                "turtahun_label": tt_label,
                                "raw_key": key,
                                "raw_value": "" if raw_val is None else str(raw_val),
                                "value_num": parse_numeric(raw_val),
                                "last_update": "" if last_update is None else str(last_update),
                            }
                        )

    dc_keys = set(datacontent.keys())
    unmatched = sorted(dc_keys - matched_keys)
    stats = {
        "availability": availability,
        "last_update": last_update,
        "dc_keys": len(dc_keys),
        "matched_keys": len(matched_keys),
        "unmatched_keys": len(unmatched),
        "sample_unmatched": unmatched[:5],
        "n_vervar": len(payload.get("vervar") or []),
        "turvar_labels": [
            f"{r.get('val')}:{r.get('label')}" for r in (payload.get("turvar") or [])
        ],
        "turtahun_labels": [
            f"{r.get('val')}:{r.get('label')}" for r in (payload.get("turtahun") or [])
        ],
        "rows": len(rows),
    }
    return rows, stats


def build_dataframe(rows: list[dict[str, Any]]) -> pd.DataFrame:
    str_cols = [
        "domain_group", "var_slug", "var_label", "flow", "commodity_scope", "role",
        "unit", "vervar_group_label", "vervar_id", "vervar_label_raw",
        "turvar_id", "turvar_label", "th_id", "year_label",
        "turtahun_id", "turtahun_label", "raw_key", "raw_value", "last_update",
    ]
    all_cols = str_cols + ["var_id", "value_num"]
    df = pd.DataFrame(rows, columns=all_cols)
    for col in str_cols:
        df[col] = df[col].astype("string")
    df["var_id"] = pd.to_numeric(df["var_id"], errors="coerce").astype("Int64")
    df["value_num"] = pd.to_numeric(df["value_num"], errors="coerce").astype("float64")
    return df


def select_specs(only_groups: set[str] | None) -> list[TradeVarSpec]:
    if not only_groups:
        return list(TRADE_MANIFEST)
    return [s for s in TRADE_MANIFEST if s.domain_group in only_groups]


def run_probe(client: BpsClient, specs: list[TradeVarSpec], sleep_sec: float) -> None:
    PROBE_SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    summary: list[dict[str, Any]] = []

    print(f"=== PROBE MODE ({len(specs)} variabel) ===")
    for spec in specs:
        try:
            th_items = fetch_available_th(client, spec.var_id)
        except BpsApiError as exc:
            print(f"[ERROR] var_id={spec.var_id} ({spec.slug}): gagal ambil th -> {exc}")
            summary.append({"var_id": spec.var_id, "slug": spec.slug, "error": str(exc)})
            continue

        chosen = pick_probe_th(th_items)
        if not chosen:
            print(f"[EMPTY] var_id={spec.var_id} ({spec.slug}): tidak ada th")
            summary.append({"var_id": spec.var_id, "slug": spec.slug, "error": "no_th"})
            continue

        th_id = str(chosen["th_id"])
        th_label = str(chosen.get("th", ""))
        time.sleep(sleep_sec)

        try:
            payload = client.fetch_var_data(spec.var_id, th_param=th_id)
        except BpsApiError as exc:
            print(f"[ERROR] var_id={spec.var_id} th={th_id}: {exc}")
            summary.append({"var_id": spec.var_id, "slug": spec.slug, "error": str(exc)})
            continue

        sample_path = PROBE_SAMPLES_DIR / f"var_{spec.var_id}_th_{th_id}.json"
        save_json(payload, sample_path)
        _, stats = decode_bps_payload(payload, spec, requested_th_id=th_id)

        dc = stats["dc_keys"]
        matched = stats["matched_keys"]
        pct = (100.0 * matched / dc) if dc else 0.0
        years = [str(r.get("th")) for r in th_items]
        yr_range = f"{years[-1]}-{years[0]}" if years else "-"

        print(
            f"  [{spec.var_id}] {spec.slug:<30} | th={yr_range} ({len(th_items)}y) "
            f"| sample={th_label} | vervar={stats['n_vervar']:>2} "
            f"| turvar={len(stats['turvar_labels'])} "
            f"| turtahun={len(stats['turtahun_labels']):>2} "
            f"| match={matched}/{dc} ({pct:.1f}%)"
        )
        if stats["unmatched_keys"] > 0:
            print(f"      [WARN] unmatched={stats['unmatched_keys']} sample={stats['sample_unmatched']}")
        if stats["turtahun_labels"]:
            tt_preview = ", ".join(stats["turtahun_labels"][:4])
            tt_tail = ", ".join(stats["turtahun_labels"][-2:])
            print(f"      turtahun: {tt_preview} ... {tt_tail}")

        summary.append(
            {
                "var_id": spec.var_id,
                "slug": spec.slug,
                "domain_group": spec.domain_group,
                "unit_from_api": (payload.get("var") or [{}])[0].get("unit"),
                "available_th": [{"th_id": str(r["th_id"]), "th": str(r["th"])} for r in th_items],
                "sample_th_id": th_id,
                "sample_th_label": th_label,
                "stats": stats,
            }
        )
        time.sleep(sleep_sec)

    out_path = AUDIT_DIR / "probe_summary.json"
    save_json({"probed_at_utc": datetime.now(timezone.utc).isoformat(), "vars": summary}, out_path)
    print(f"\nProbe selesai -> {out_path}")


def run_fetch(
    client: BpsClient,
    specs: list[TradeVarSpec],
    force: bool,
    sleep_sec: float,
    min_year: int,
) -> None:
    RAW_JSON_DIR.mkdir(parents=True, exist_ok=True)
    TABLES_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

    probe_cache: dict[int, list[dict[str, str]]] = {}
    probe_path = AUDIT_DIR / "probe_summary.json"
    if probe_path.exists():
        probe_data = load_json(probe_path)
        for entry in probe_data.get("vars", []):
            if entry.get("available_th"):
                probe_cache[int(entry["var_id"])] = entry["available_th"]

    grouped_rows: dict[str, list[dict[str, Any]]] = {}
    manifest_entries: list[dict[str, Any]] = []
    total_unmatched = 0

    print(f"=== FETCH MODE ({len(specs)} variabel | min_year={min_year} | force={force}) ===")
    for spec in specs:
        th_list = probe_cache.get(spec.var_id)
        if not th_list:
            raw_th = fetch_available_th(client, spec.var_id)
            th_list = [{"th_id": str(r["th_id"]), "th": str(r["th"])} for r in raw_th]
            time.sleep(sleep_sec)

        th_filtered = [
            t for t in th_list
            if t["th"].isdigit() and int(t["th"]) >= min_year
        ]
        var_rows_total = 0

        for th_item in th_filtered:
            th_id = th_item["th_id"]
            th_label = th_item["th"]
            raw_path = RAW_JSON_DIR / f"var_{spec.var_id}" / f"th_{th_id}.json"

            source = "cache"
            if force or not raw_path.exists():
                source = "api"
                try:
                    payload = client.fetch_var_data(spec.var_id, th_param=th_id)
                except BpsApiError as exc:
                    print(f"  [ERROR] var={spec.var_id} ({th_label}): {exc}")
                    manifest_entries.append(
                        {
                            "var_id": spec.var_id,
                            "slug": spec.slug,
                            "th_id": th_id,
                            "year": th_label,
                            "status": "error",
                            "error": str(exc),
                        }
                    )
                    continue
                save_json(payload, raw_path)
                time.sleep(sleep_sec)
            else:
                payload = load_json(raw_path)

            rows, stats = decode_bps_payload(payload, spec, requested_th_id=th_id)
            grouped_rows.setdefault(spec.domain_group, []).extend(rows)
            var_rows_total += len(rows)
            total_unmatched += stats["unmatched_keys"]

            manifest_entries.append(
                {
                    "var_id": spec.var_id,
                    "slug": spec.slug,
                    "domain_group": spec.domain_group,
                    "th_id": th_id,
                    "year": th_label,
                    "source": source,
                    "raw_path": str(raw_path.relative_to(BRONZE_DIR)),
                    "sha256": sha256_file(raw_path),
                    "status": "ok" if stats["rows"] > 0 else "empty",
                    "rows": stats["rows"],
                    "dc_keys": stats["dc_keys"],
                    "matched_keys": stats["matched_keys"],
                    "unmatched_keys": stats["unmatched_keys"],
                    "last_update": stats["last_update"],
                }
            )

        print(f"  [{spec.var_id}] {spec.slug:<30} | years={len(th_filtered):>2} | rows={var_rows_total}")

    print("\n--- Menulis Bronze Parquet per Domain ---")
    table_outputs: dict[str, dict[str, Any]] = {}
    for group_name, rows in sorted(grouped_rows.items()):
        df = build_dataframe(rows)
        out_parquet = TABLES_DIR / f"bps_trade_{group_name}.parquet"
        df.to_parquet(out_parquet, index=False, engine="pyarrow")
        table_outputs[group_name] = {
            "path": str(out_parquet.relative_to(BRONZE_DIR)),
            "rows": int(len(df)),
            "vars": sorted(df["var_id"].dropna().unique().astype(int).tolist()),
        }
        print(f"  -> {out_parquet} ({len(df):,} rows)")

    manifest_path = MANIFEST_DIR / "ingestion_manifest.json"
    save_json(
        {
            "run_at_utc": datetime.now(timezone.utc).isoformat(),
            "min_year": min_year,
            "total_unmatched_keys": total_unmatched,
            "tables": table_outputs,
            "requests": manifest_entries,
        },
        manifest_path,
    )
    print(f"\nManifest tersimpan -> {manifest_path}")
    if total_unmatched > 0:
        print(f"[WARN] Ada {total_unmatched} key datacontent belum cocok. Cek manifest sebelum lanjut ke Fase 2.")
    else:
        print("[OK] Seluruh datacontent key cocok 100% tanpa kehilangan data.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Probe & Ingest BPS Trade API to Bronze Parquet")
    parser.add_argument("--mode", choices=["probe", "fetch"], required=True)
    parser.add_argument("--groups", nargs="*", help="Filter domain_group opsional")
    parser.add_argument("--min-year", type=int, default=2010, help="Batas tahun minimum saat fetch")
    parser.add_argument("--sleep", type=float, default=0.35, help="Jeda antar request (detik)")
    parser.add_argument("--force", action="store_true", help="Ambil ulang dari API walau JSON lokal sudah ada")
    args = parser.parse_args()

    client = BpsClient()
    specs = select_specs(set(args.groups) if args.groups else None)

    if args.mode == "probe":
        run_probe(client, specs, sleep_sec=args.sleep)
    else:
        run_fetch(client, specs, force=args.force, sleep_sec=args.sleep, min_year=args.min_year)


if __name__ == "__main__":
    main()