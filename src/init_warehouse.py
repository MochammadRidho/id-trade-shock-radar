from __future__ import annotations

import duckdb

from src.config import BRONZE_DIR, WAREHOUSE_PATH

TABLES_DIR = BRONZE_DIR / "tables"

DOMAIN_TABLES = [
    "partner_trade",
    "commodity_pv",
    "price_indices",
    "logistics_geo",
    "benchmarks_sitc",
]


def main() -> None:
    WAREHOUSE_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(WAREHOUSE_PATH))
    con.execute("CREATE SCHEMA IF NOT EXISTS raw;")

    print(f"=== Loading Bronze Parquet -> {WAREHOUSE_PATH} ===")
    loaded: list[str] = []
    for name in DOMAIN_TABLES:
        parquet_path = TABLES_DIR / f"bps_trade_{name}.parquet"
        if not parquet_path.exists():
            print(f"  [SKIP] Tidak ditemukan: {parquet_path}")
            continue
        table_name = f"raw.bps_trade_{name}"
        con.execute(
            f"CREATE OR REPLACE TABLE {table_name} AS SELECT * FROM read_parquet(?)",
            [str(parquet_path)],
        )
        n_rows = con.execute(f"SELECT count(*) FROM {table_name}").fetchone()[0]
        print(f"  [OK] {table_name:<34} -> {n_rows:>8,} rows")
        loaded.append(table_name)

    if not loaded:
        raise FileNotFoundError(
            f"Belum ada file Parquet di {TABLES_DIR}. Jalankan: python -m src.ingest_bps_trade --mode fetch"
        )

    print("\n=== Audit Label Kritis (untuk verifikasi aturan SQL dbt) ===")
    for tbl in loaded:
        turtahun = con.execute(
            f"SELECT DISTINCT turtahun_label FROM {tbl} ORDER BY 1"
        ).fetchall()
        turvar = con.execute(
            f"SELECT DISTINCT var_id, turvar_label FROM {tbl} WHERE coalesce(turvar_label, '') <> '' ORDER BY 1, 2"
        ).fetchall()
        print(f"\n[{tbl}]")
        print(f"  turtahun_label ({len(turtahun)}): {[r[0] for r in turtahun]}")
        if turvar:
            print(f"  [PERHATIAN] Multi turvar terdeteksi: {turvar[:10]}")

    for tbl in ("raw.bps_trade_partner_trade", "raw.bps_trade_logistics_geo"):
        if tbl not in loaded:
            continue
        suspicious = con.execute(
            f"""
            SELECT DISTINCT var_id, vervar_id, vervar_label_raw
            FROM {tbl}
            WHERE regexp_matches(trim(coalesce(vervar_label_raw, '')), ':$')
               OR regexp_matches(lower(coalesce(vervar_label_raw, '')), '(total|jumlah|asean|eropa|sumatera|jawa|kalimantan|sulawesi|lainnya|lain-lain|migas)')
            ORDER BY var_id, try_cast(vervar_id AS INTEGER)
            LIMIT 40
            """
        ).fetchall()
        print(f"\n[Kandidat Subtotal/Header/Residual di {tbl}] ({len(suspicious)} sampel):")
        for vid, vvid, lbl in suspicious:
            print(f"  var={vid} | vervar_id={vvid:>2} | {lbl!r}")

    con.close()
    print("\nSelesai memuat schema raw.")


if __name__ == "__main__":
    main()