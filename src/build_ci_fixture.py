from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import pandas as pd

COLS = [
    "domain_group", "var_slug", "var_label", "flow", "commodity_scope", "role",
    "unit", "vervar_group_label", "vervar_id", "vervar_label_raw",
    "turvar_id", "turvar_label", "th_id", "year_label",
    "turtahun_id", "turtahun_label", "raw_key", "raw_value", "last_update",
    "var_id", "value_num",
]

MONTHS = [
    (1, "Januari"), (2, "Februari"), (3, "Maret"), (4, "April"),
    (5, "Mei"), (6, "Juni"), (7, "Juli"), (8, "Agustus"),
    (9, "September"), (10, "Oktober"), (11, "November"), (12, "Desember"),
]


def _row(
    domain_group: str,
    var_id: int,
    var_slug: str,
    flow: str,
    scope: str,
    role: str,
    unit: str,
    vervar_id: str,
    vervar_label: str,
    year: int,
    month_id: int,
    month_label: str,
    value: float,
) -> dict:
    return {
        "domain_group": domain_group,
        "var_slug": var_slug,
        "var_label": var_slug,
        "flow": flow,
        "commodity_scope": scope,
        "role": role,
        "unit": unit,
        "vervar_group_label": "fixture",
        "vervar_id": vervar_id,
        "vervar_label_raw": vervar_label,
        "turvar_id": "",
        "turvar_label": "",
        "th_id": str(year - 1900),
        "year_label": str(year),
        "turtahun_id": str(month_id),
        "turtahun_label": month_label,
        "raw_key": f"{vervar_id}{var_id}{year}{month_id}",
        "raw_value": str(value),
        "last_update": "2026-10-01",
        "var_id": var_id,
        "value_num": float(value),
    }


def _to_df(rows: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=COLS)
    for col in COLS[:-2]:
        df[col] = df[col].astype("string")
    df["var_id"] = df["var_id"].astype("Int64")
    df["value_num"] = df["value_num"].astype("float64")
    return df


def build_fixture(out_path: Path) -> None:
    partner_rows: list[dict] = []
    pv_rows: list[dict] = []
    price_rows: list[dict] = []
    logistics_rows: list[dict] = []
    bench_rows: list[dict] = []

    for year in (2024, 2025):
        for m_id, m_lbl in MONTHS:
            exp_nm = [
                ("1", "ASEAN", 1800.0),
                ("2", "       a. Thailand", 1000.0),
                ("3", "       b. Singapura", 800.0),
                ("4", "Tiongkok", 2500.0),
                ("5", "Amerika\xa0Serikat", 1500.0),
                ("6", "Afrika", 300.0),
                ("7", "Australia", 400.0),
                ("8", "Asia lainnya", 500.0),
                ("9", "UNI EROPA", 700.0),
                ("10", "       a. Belanda", 700.0),
                ("11", "JUMLAH EKSPOR NONMIGAS", 7700.0),
            ]
            for vvid, lbl, val in exp_nm:
                partner_rows.append(
                    _row("partner_trade", 2380, "export_nonmigas_by_country", "export", "nonmigas", "core_hhi", "Ribu US$", vvid, lbl, year, m_id, m_lbl, val)
                )

            for vvid, lbl, val in [("1", "ASEAN :", 500.0), ("2", "       a. Singapura", 500.0), ("3", "JUMLAH EKSPOR MIGAS", 500.0)]:
                partner_rows.append(
                    _row("partner_trade", 2382, "export_migas_by_country", "export", "migas", "core_hhi", "Ribu US$", vvid, lbl, year, m_id, m_lbl, val)
                )

            for vvid, lbl, val in [("1", "Tiongkok", 3000.0), ("2", "JUMLAH IMPOR NONMIGAS", 3000.0)]:
                partner_rows.append(
                    _row("partner_trade", 2389, "import_nonmigas_by_country", "import", "nonmigas", "core_hhi", "Ribu US$", vvid, lbl, year, m_id, m_lbl, val)
                )

            for vvid, lbl, val in [("1", "Singapura", 900.0), ("2", "JUMLAH IMPOR MIGAS", 900.0)]:
                partner_rows.append(
                    _row("partner_trade", 2390, "import_migas_by_country", "import", "migas", "core_hhi", "Ribu US$", vvid, lbl, year, m_id, m_lbl, val)
                )

            bench_rows.append(
                _row("benchmarks_sitc", 2409, "export_summary_migas_nonmigas", "export", "total", "reconciliation", "Juta US$", "1", "I. NONMIGAS :", year, m_id, m_lbl, 7.7)
            )
            bench_rows.append(
                _row("benchmarks_sitc", 2409, "export_summary_migas_nonmigas", "export", "total", "reconciliation", "Juta US$", "6", "II. MIGAS", year, m_id, m_lbl, 0.5)
            )

            val_kopi = 10.0 if year == 2024 else 13.2
            wt_kopi = 5.0 if year == 2024 else 6.0
            pv_rows.append(
                _row("commodity_pv", 2310, "export_value_agriculture", "export", "agriculture", "pv_value", "Juta US$", "1", "Kopi\xa0Arabika", year, m_id, m_lbl, val_kopi)
            )
            pv_rows.append(
                _row("commodity_pv", 2311, "export_weight_agriculture", "export", "agriculture", "pv_weight", "Ribu Ton", "1", "Kopi Arabika", year, m_id, m_lbl, wt_kopi)
            )

            price_rows.append(
                _row("price_indices", 2538, "export_unit_value_idx_hs2", "export", "hs2", "unit_value_idx", "Index (2023=100)", "3", "03 Ikan, krustasea, dan moluska", year, m_id, m_lbl, 100.0 if year == 2024 else 105.0)
            )

            for vvid, lbl, val in [("1", "SUMATERA :", 1200.0), ("2", "     a. Dumai", 1000.0), ("3", "     b. Lainnya", 200.0), ("4", "JUMLAH EKSPOR NONMIGAS", 1200.0)]:
                logistics_rows.append(
                    _row("logistics_geo", 2341, "export_nonmigas_by_port", "export", "nonmigas", "port_hhi", "Ribu US$", vvid, lbl, year, m_id, m_lbl, val)
                )
            for vvid, lbl, val in [("1", "KALIMANTAN :", 100.0), ("2", "     a. Balikpapan", 100.1), ("3", "     c. Lainnya", -0.1), ("4", "JUMLAH EKSPOR MIGAS", 100.0)]:
                logistics_rows.append(
                    _row("logistics_geo", 2343, "export_migas_by_port", "export", "migas", "port_hhi", "Ribu US$", vvid, lbl, year, m_id, m_lbl, val)
                )
            for vvid, lbl, val in [("3500", "JAWA TIMUR", 500.0), ("8100", "MALUKU", 50.0), ("9400", "PAPUA", 100.0), ("9999", "INDONESIA", 650.0)]:
                logistics_rows.append(
                    _row("logistics_geo", 2346, "export_nonmigas_by_province", "export", "nonmigas", "province_hhi", "Ribu US$", vvid, lbl, year, m_id, m_lbl, val)
                )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    if out_path.exists():
        out_path.unlink()

    tables = {
        "raw.bps_trade_partner_trade": _to_df(partner_rows),
        "raw.bps_trade_commodity_pv": _to_df(pv_rows),
        "raw.bps_trade_price_indices": _to_df(price_rows),
        "raw.bps_trade_logistics_geo": _to_df(logistics_rows),
        "raw.bps_trade_benchmarks_sitc": _to_df(bench_rows),
    }

    with duckdb.connect(str(out_path)) as con:
        con.execute("CREATE SCHEMA IF NOT EXISTS raw;")
        for name, df in tables.items():
            con.register("_tmp_df", df)
            con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _tmp_df")
            con.unregister("_tmp_df")

    print(f"[OK] CI fixture database siap -> {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build deterministic synthetic DuckDB fixture for CI dbt tests")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    build_fixture(args.out)


if __name__ == "__main__":
    main()
