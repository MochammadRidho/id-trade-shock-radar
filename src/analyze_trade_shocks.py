from __future__ import annotations

import json
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from statsmodels.tsa.seasonal import STL

from src.config import GOLD_DIR, WAREHOUSE_PATH


def save_artifact(df: pd.DataFrame, stem: str, also_csv: bool = True) -> None:
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(GOLD_DIR / f"{stem}.parquet", index=False)
    if also_csv:
        df.to_csv(GOLD_DIR / f"{stem}.csv", index=False)


def calc_hhi_excl(values: np.ndarray, is_residual: np.ndarray) -> float:
    keep = (~is_residual) & (values > 0)
    v = values[keep]
    total = v.sum()
    if total <= 0:
        return float("nan")
    shares = 100.0 * v / total
    return float(np.sum(shares**2))


def run_pv_decomposition(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    df = con.execute("""
        SELECT
            period_date,
            commodity_scope,
            commodity_key,
            commodity_name_clean,
            value_usd_mn,
            weight_k_ton,
            unit_value_usd_per_ton,
            prev_year_value_usd_mn,
            prev_year_weight_k_ton,
            prev_year_uv_usd_per_ton,
            ln_value_yoy,
            ln_uv_yoy,
            ln_weight_yoy,
            value_yoy_pct
        FROM marts.fct_commodity_pv_monthly
        WHERE match_status = 'matched'
          AND value_usd_mn > 0
          AND weight_k_ton > 0
          AND prev_year_value_usd_mn > 0
          AND prev_year_weight_k_ton > 0
        ORDER BY commodity_scope, commodity_name_clean, period_date
    """).fetchdf()

    if df.empty:
        return df, pd.DataFrame(), {"pv_rows": 0, "pv_max_lmdi_err_pp": 0.0, "pv_ttm_window": ""}

    df["period_date"] = pd.to_datetime(df["period_date"])
    ln_v = df["ln_value_yoy"].to_numpy(dtype=float)
    ln_uv = df["ln_uv_yoy"].to_numpy(dtype=float)
    ln_w = df["ln_weight_yoy"].to_numpy(dtype=float)

    near_zero = np.abs(ln_v) < 1e-6
    safe_ln_v = np.where(near_zero, 1.0, ln_v)
    lmdi_factor = np.where(near_zero, 1.0, np.expm1(ln_v) / safe_ln_v)

    df["price_contrib_pp"] = 100.0 * lmdi_factor * ln_uv
    df["volume_contrib_pp"] = 100.0 * lmdi_factor * ln_w
    df["lmdi_check_err"] = (df["price_contrib_pp"] + df["volume_contrib_pp"]) - df["value_yoy_pct"]

    abs_sum = np.abs(ln_uv) + np.abs(ln_w)
    df["price_dominance_share"] = np.divide(
        np.abs(ln_uv),
        abs_sum,
        out=np.full_like(abs_sum, np.nan, dtype=float),
        where=abs_sum > 0,
    )

    df["driver_label"] = np.select(
        [
            np.abs(ln_v) < 0.02,
            (np.abs(ln_uv) > np.abs(ln_w)) & (ln_uv > 0),
            (np.abs(ln_uv) > np.abs(ln_w)) & (ln_uv <= 0),
            (np.abs(ln_w) >= np.abs(ln_uv)) & (ln_w > 0),
        ],
        [
            "Balanced / Flat",
            "Price-Driven Surge",
            "Price-Driven Drop",
            "Volume-Driven Surge",
        ],
        default="Volume-Driven Drop",
    )

    max_err = float(np.nanmax(np.abs(df["lmdi_check_err"])))

    max_dt = df["period_date"].max()
    ttm_start = max_dt - pd.DateOffset(months=11)
    ttm = df[df["period_date"] >= ttm_start].copy()

    sector_rows = []
    for scope, g in ttm.groupby("commodity_scope", sort=True):
        w = g["prev_year_value_usd_mn"].to_numpy(dtype=float)
        val_cur = g["value_usd_mn"].sum()
        val_prev = w.sum()
        yoy_total = 100.0 * (val_cur - val_prev) / val_prev
        w_price_pp = float(np.average(g["price_contrib_pp"], weights=w))
        w_vol_pp = float(np.average(g["volume_contrib_pp"], weights=w))
        price_dom_pct = 100.0 * g["driver_label"].str.startswith("Price-Driven").mean()
        vol_dom_pct = 100.0 * g["driver_label"].str.startswith("Volume-Driven").mean()
        sector_rows.append({
            "commodity_scope": scope,
            "ttm_start": ttm_start.strftime("%Y-%m-%d"),
            "ttm_end": max_dt.strftime("%Y-%m-%d"),
            "n_commodities": int(g["commodity_name_clean"].nunique()),
            "n_obs": int(len(g)),
            "ttm_value_usd_mn": round(float(val_cur), 2),
            "ttm_prev_usd_mn": round(float(val_prev), 2),
            "ttm_yoy_pct": round(float(yoy_total), 2),
            "weighted_price_pp": round(w_price_pp, 2),
            "weighted_volume_pp": round(w_vol_pp, 2),
            "pct_obs_price_driven": round(float(price_dom_pct), 1),
            "pct_obs_volume_driven": round(float(vol_dom_pct), 1),
        })

    sector_summary = pd.DataFrame(sector_rows)
    meta = {
        "pv_rows": int(len(df)),
        "pv_max_lmdi_err_pp": max_err,
        "pv_ttm_window": f"{ttm_start:%Y-%m}..{max_dt:%Y-%m}",
    }
    return df, sector_summary, meta


def detect_stl_series_shocks(
    df: pd.DataFrame,
    group_cols: list[str],
    value_col: str,
    series_type: str,
    is_index: bool = False,
    min_obs: int = 36,
    min_ttm_mean_for_material: float = 0.0,
    log_sigma_floor: float = 0.08,
    min_pct_impact: float = 20.0,
    min_abs_impact: float = 10.0,
    max_zero_share: float = 0.15,
) -> tuple[pd.DataFrame, dict[str, int]]:
    out_frames: list[pd.DataFrame] = []
    diag = {
        "evaluated": 0,
        "excluded_short": 0,
        "excluded_missing": 0,
        "excluded_intermittent": 0,
    }

    for keys, g in df.groupby(group_cols, sort=True):
        if not isinstance(keys, tuple):
            keys = (keys,)

        s_raw = g.groupby("period_date")[value_col].sum().sort_index()
        s_raw.index = pd.to_datetime(s_raw.index)
        if is_index and (s_raw <= 0).any():
            diag["excluded_intermittent"] += 1
            continue

        full_idx = pd.date_range(s_raw.index.min(), s_raw.index.max(), freq="MS")
        if len(full_idx) < min_obs:
            diag["excluded_short"] += 1
            continue

        s_full = s_raw.reindex(full_idx)
        missing_mask = s_full.isna()
        if missing_mask.mean() > 0.10:
            diag["excluded_missing"] += 1
            continue

        if not is_index:
            zero_share = float((s_full.dropna() <= 0).mean())
            if zero_share > max_zero_share:
                diag["excluded_intermittent"] += 1
                continue

        s_interp = s_full.interpolate(method="time").bfill().ffill()
        transformed = np.log(s_interp) if is_index else np.log1p(s_interp.clip(lower=0.0))

        # seasonal=13 (rekomendasi Cleveland dkk. untuk data bulanan) mencegah overfitting
        stl_res = STL(transformed, period=12, seasonal=13, robust=True).fit()
        resid = stl_res.resid.to_numpy(dtype=float)
        expected_trans = (stl_res.trend + stl_res.seasonal).to_numpy(dtype=float)
        expected_level = np.exp(expected_trans) if is_index else np.expm1(expected_trans)

        med = float(np.median(resid))
        mad = float(np.median(np.abs(resid - med)))
        raw_sigma = 1.4826 * mad
        sigma = max(raw_sigma, log_sigma_floor)
        robust_z = (resid - med) / sigma

        actual_vals = s_full.to_numpy(dtype=float)
        observed_mask = ~missing_mask.to_numpy()
        recent_vals = actual_vals[-12:]
        ttm_mean = float(np.nanmean(recent_vals)) if np.isfinite(recent_vals).any() else float("nan")
        impact_abs = actual_vals - expected_level
        impact_pct = np.divide(
            100.0 * impact_abs,
            expected_level,
            out=np.full_like(impact_abs, np.nan, dtype=float),
            where=expected_level > 0,
        )

        frame = pd.DataFrame({
            "period_date": full_idx,
            "series_type": series_type,
            "actual_value": actual_vals,
            "expected_baseline": expected_level,
            "resid_log": resid,
            "sigma_used": sigma,
            "impact_vs_baseline": impact_abs,
            "impact_pct_vs_baseline": impact_pct,
            "robust_z": robust_z,
            "is_observed": observed_mask,
            "is_material": bool(np.isfinite(ttm_mean) and ttm_mean >= min_ttm_mean_for_material),
        })
        for col_name, key_val in zip(group_cols, keys, strict=True):
            frame[col_name] = key_val

        abs_z = np.abs(frame["robust_z"])
        econ_material = (
            (np.abs(frame["impact_pct_vs_baseline"]) >= min_pct_impact)
            & (np.abs(frame["impact_vs_baseline"]) >= min_abs_impact)
            & (frame["expected_baseline"] >= (5.0 if not is_index else 1.0))
        )
        frame["shock_tier"] = np.select(
            [
                ~frame["is_observed"],
                (abs_z >= 3.5) & econ_material,
                (abs_z >= 2.5) & econ_material,
            ],
            [
                "Imputed (Ignored)",
                "Extreme Shock",
                "Moderate Shock",
            ],
            default="Normal",
        )
        frame["shock_direction"] = np.where(
            frame["shock_tier"].isin(["Extreme Shock", "Moderate Shock"]),
            np.where(frame["robust_z"] > 0, "Upside", "Downside"),
            "None",
        )
        out_frames.append(frame)
        diag["evaluated"] += 1

    if not out_frames:
        return pd.DataFrame(), diag
    return pd.concat(out_frames, ignore_index=True), diag


def run_export_shock_radar(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, dict[str, Any]]:
    partner_df = con.execute("""
        SELECT period_date, commodity_scope, partner_name_clean AS entity_name, value_usd_mn
        FROM marts.fct_partner_trade_monthly
        WHERE flow = 'export'
          AND NOT is_residual_other
          AND value_usd_mn IS NOT NULL
    """).fetchdf()
    shocks_partner, diag_p = detect_stl_series_shocks(
        partner_df,
        group_cols=["commodity_scope", "entity_name"],
        value_col="value_usd_mn",
        series_type="partner_export_usd_mn",
        is_index=False,
        min_obs=36,
        min_ttm_mean_for_material=10.0,
        log_sigma_floor=0.08,
        min_pct_impact=20.0,
        min_abs_impact=50.0,
    )

    comm_df = con.execute("""
        SELECT period_date, commodity_scope, commodity_name_clean AS entity_name, value_usd_mn
        FROM marts.fct_commodity_pv_monthly
        WHERE value_usd_mn IS NOT NULL
    """).fetchdf()
    shocks_comm, diag_c = detect_stl_series_shocks(
        comm_df,
        group_cols=["commodity_scope", "entity_name"],
        value_col="value_usd_mn",
        series_type="commodity_export_usd_mn",
        is_index=False,
        min_obs=36,
        min_ttm_mean_for_material=10.0,
        log_sigma_floor=0.08,
        min_pct_impact=20.0,
        min_abs_impact=10.0,
    )

    hs2_df = con.execute("""
        SELECT period_date, 'hs2' AS commodity_scope, hs2_label_clean AS entity_name, index_value
        FROM marts.fct_price_index_hs2
        WHERE var_id = 2538
          AND role = 'unit_value_idx'
          AND index_value IS NOT NULL
    """).fetchdf()
    shocks_hs2, diag_h = detect_stl_series_shocks(
        hs2_df,
        group_cols=["commodity_scope", "entity_name"],
        value_col="index_value",
        series_type="hs2_unit_value_idx",
        is_index=True,
        min_obs=36,
        min_ttm_mean_for_material=0.0,
        log_sigma_floor=0.05,
        min_pct_impact=10.0,
        min_abs_impact=5.0,
    )

    non_empty = [f for f in (shocks_partner, shocks_comm, shocks_hs2) if not f.empty]
    all_shocks = pd.concat(non_empty, ignore_index=True) if non_empty else pd.DataFrame()
    return all_shocks, {
        "partner": diag_p,
        "commodity": diag_c,
        "hs2_uv": diag_h,
    }


def run_partner_shock_simulation(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = con.execute("""
        SELECT
            f.period_date,
            f.commodity_scope,
            f.partner_name_clean,
            f.region_group,
            d.partner_granularity,
            f.is_residual_other,
            f.value_usd_mn
        FROM marts.fct_partner_trade_monthly f
        JOIN marts.dim_partner_country d
          ON f.partner_key = d.partner_key
        WHERE f.flow = 'export'
    """).fetchdf()
    df["period_date"] = pd.to_datetime(df["period_date"])
    max_dt = df["period_date"].max()
    ttm_start = max_dt - pd.DateOffset(months=11)

    ttm = df[df["period_date"] >= ttm_start].copy()
    n_months = ttm["period_date"].nunique()
    if n_months != 12:
        raise ValueError(f"Jendela TTM tidak lengkap: ditemukan {n_months} bulan.")

    by_scope = (
        ttm.groupby(
            ["commodity_scope", "partner_name_clean", "region_group", "partner_granularity", "is_residual_other"],
            as_index=False,
        )["value_usd_mn"]
        .sum()
        .rename(columns={"value_usd_mn": "ttm_usd_mn"})
    )
    total_export = (
        ttm.groupby(
            ["partner_name_clean", "region_group", "partner_granularity", "is_residual_other"],
            as_index=False,
        )["value_usd_mn"]
        .sum()
        .rename(columns={"value_usd_mn": "ttm_usd_mn"})
    )
    total_export["commodity_scope"] = "total"
    combined = pd.concat([by_scope, total_export], ignore_index=True)

    combined["scope_total_usd_mn"] = combined.groupby("commodity_scope")["ttm_usd_mn"].transform("sum")
    combined["share_of_total_pct"] = 100.0 * combined["ttm_usd_mn"] / combined["scope_total_usd_mn"]
    combined["ttm_window"] = f"{ttm_start:%Y-%m}..{max_dt:%Y-%m}"

    sim_rows: list[dict[str, Any]] = []
    for scope in ("total", "nonmigas", "migas"):
        sub = combined[combined["commodity_scope"] == scope].copy().reset_index(drop=True)
        vals = sub["ttm_usd_mn"].to_numpy(dtype=float)
        resid_mask = sub["is_residual_other"].to_numpy(dtype=bool)
        scope_total = float(vals.sum())
        base_hhi = calc_hhi_excl(vals, resid_mask)

        countries = (
            sub[sub["partner_granularity"] == "country"]
            .sort_values("ttm_usd_mn", ascending=False)
            .head(10)
        )
        for _, row in countries.iterrows():
            target = row["partner_name_clean"]
            target_mask = (sub["partner_name_clean"] == target).to_numpy()
            for shock in (-0.10, -0.20, -0.30):
                shocked = np.where(target_mask, vals * (1.0 + shock), vals)
                loss = float(shocked.sum() - scope_total)
                post_hhi = calc_hhi_excl(shocked, resid_mask)
                sim_rows.append({
                    "ttm_window": f"{ttm_start:%Y-%m}..{max_dt:%Y-%m}",
                    "commodity_scope": scope,
                    "scenario_type": "single_country",
                    "scenario_name": f"{target} ({int(shock * 100)}%)",
                    "target_entity": target,
                    "shock_pct": shock * 100.0,
                    "baseline_exposed_usd_mn": round(float(row["ttm_usd_mn"]), 2),
                    "baseline_scope_total_usd_mn": round(scope_total, 2),
                    "export_loss_usd_mn": round(loss, 2),
                    "export_impact_pct": round(100.0 * loss / scope_total, 3),
                    "baseline_hhi_excl": round(base_hhi, 2),
                    "post_shock_hhi_excl": round(post_hhi, 2),
                    "hhi_delta": round(post_hhi - base_hhi, 2),
                })

        regional_cases = [
            ("ASEAN (-10%)", (sub["region_group"] == "ASEAN").to_numpy(), -0.10),
            ("UNI EROPA (-15%)", (sub["region_group"] == "UNI EROPA").to_numpy(), -0.15),
            ("Asia Non-ASEAN (-15%)", (sub["region_group"] == "Asia (Non-ASEAN)").to_numpy(), -0.15),
            ("Amerika (-15%)", (sub["region_group"] == "Amerika").to_numpy(), -0.15),
            ("US + Tiongkok (-15%)", sub["partner_name_clean"].isin(["Amerika Serikat", "Tiongkok"]).to_numpy(), -0.15),
        ]
        for label, mask, shock in regional_cases:
            exposed = float(vals[mask].sum())
            if exposed <= 0:
                continue
            shocked = np.where(mask, vals * (1.0 + shock), vals)
            loss = float(shocked.sum() - scope_total)
            post_hhi = calc_hhi_excl(shocked, resid_mask)
            sim_rows.append({
                "ttm_window": f"{ttm_start:%Y-%m}..{max_dt:%Y-%m}",
                "commodity_scope": scope,
                "scenario_type": "regional_contagion",
                "scenario_name": label,
                "target_entity": label.split(" (")[0],
                "shock_pct": shock * 100.0,
                "baseline_exposed_usd_mn": round(exposed, 2),
                "baseline_scope_total_usd_mn": round(scope_total, 2),
                "export_loss_usd_mn": round(loss, 2),
                "export_impact_pct": round(100.0 * loss / scope_total, 3),
                "baseline_hhi_excl": round(base_hhi, 2),
                "post_shock_hhi_excl": round(post_hhi, 2),
                "hhi_delta": round(post_hhi - base_hhi, 2),
            })

    return combined.sort_values(["commodity_scope", "ttm_usd_mn"], ascending=[True, False]), pd.DataFrame(sim_rows)


def run_hhi_summary(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame]:
    trend = con.execute("""
        SELECT *
        FROM marts.mart_hhi_monthly
        ORDER BY dimension_type, flow, commodity_scope, period_date
    """).fetchdf()
    trend["period_date"] = pd.to_datetime(trend["period_date"])

    rows = []
    for (dim, flow, scope), g in trend.groupby(["dimension_type", "flow", "commodity_scope"], sort=True):
        g = g.sort_values("period_date")
        max_dt = g["period_date"].max()
        cur_start = max_dt - pd.DateOffset(months=11)
        prev_end = cur_start - pd.DateOffset(months=1)
        prev_start = prev_end - pd.DateOffset(months=11)

        cur = g[g["period_date"] >= cur_start]
        prev = g[(g["period_date"] >= prev_start) & (g["period_date"] <= prev_end)]
        latest = g.iloc[-1]
        cur_hhi = float(cur["hhi_excl_other"].mean())
        prev_hhi = float(prev["hhi_excl_other"].mean()) if not prev.empty else float("nan")

        rows.append({
            "dimension_type": dim,
            "flow": flow,
            "commodity_scope": scope,
            "ttm_window": f"{cur_start:%Y-%m}..{max_dt:%Y-%m}",
            "ttm_avg_hhi_excl": round(cur_hhi, 1),
            "prior_ttm_avg_hhi_excl": round(prev_hhi, 1),
            "ttm_hhi_delta": round(cur_hhi - prev_hhi, 1) if np.isfinite(prev_hhi) else np.nan,
            "ttm_avg_effective_n": round(float(cur["effective_n_excl_other"].mean()), 2),
            "ttm_avg_top1_pct": round(float(cur["top1_share_pct"].mean()), 1),
            "ttm_avg_top3_pct": round(float(cur["top3_share_pct"].mean()), 1),
            "ttm_avg_residual_pct": round(float(cur["residual_share_pct"].mean()), 1),
            "latest_top1_entity": latest["top1_entity_name"],
            "latest_risk_tier": latest["hhi_risk_tier"],
        })

    return trend, pd.DataFrame(rows)


def main() -> None:
    if not WAREHOUSE_PATH.exists():
        raise FileNotFoundError(f"Warehouse belum ditemukan: {WAREHOUSE_PATH}")

    with duckdb.connect(str(WAREHOUSE_PATH), read_only=True) as con:
        pv_detail, pv_sector, pv_meta = run_pv_decomposition(con)
        shocks_all, shock_diag = run_export_shock_radar(con)
        ttm_partners, shock_sim = run_partner_shock_simulation(con)
        hhi_trend, hhi_summary = run_hhi_summary(con)

    save_artifact(pv_detail, "price_volume_decomposition")
    save_artifact(pv_sector, "pv_sector_summary")
    save_artifact(shocks_all, "export_shock_alerts")
    save_artifact(ttm_partners, "partner_ttm_baseline")
    save_artifact(shock_sim, "partner_shock_simulation")
    save_artifact(hhi_trend, "hhi_trend_monthly")
    save_artifact(hhi_summary, "hhi_summary_latest")

    if shocks_all.empty:
        alerts_extreme = pd.DataFrame()
        n_mod = 0
        n_ext = 0
        n_series = 0
    else:
        alerts_extreme = shocks_all[
            (shocks_all["shock_tier"] == "Extreme Shock") & (shocks_all["is_material"])
        ].copy()
        n_mod = int((shocks_all["shock_tier"] == "Moderate Shock").sum())
        n_ext = int((shocks_all["shock_tier"] == "Extreme Shock").sum())
        n_series = int(shocks_all.groupby(["series_type", "commodity_scope", "entity_name"]).ngroups)

    alerts_summary = {
        "total_series_evaluated": n_series,
        "total_rows": int(len(shocks_all)),
        "moderate_shocks": n_mod,
        "extreme_shocks_all": n_ext,
        "extreme_shocks_material": int(len(alerts_extreme)),
        "total_shock_rate_pct": round(100.0 * (n_mod + n_ext) / max(len(shocks_all), 1), 2),
        "diagnostics": shock_diag,
    }
    meta = {**pv_meta, **alerts_summary}
    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    with (GOLD_DIR / "analysis_summary.json").open("w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print("=== 1. LMDI PRICE vs VOLUME DECOMPOSITION (TTM) ===")
    print(f"Max LMDI identity error: {pv_meta['pv_max_lmdi_err_pp']:.2e} pp")
    print(pv_sector.to_string(index=False))

    print("\n=== 2. HHI CONCENTRATION SUMMARY (TTM vs Prior TTM) ===")
    print(hhi_summary.to_string(index=False))

    print("\n=== 3. EXPORT SHOCK RADAR (STL + ROBUST Z-SCORE) ===")
    print("Ringkasan:", alerts_summary)
    if not alerts_extreme.empty:
        print("\nTop 10 Material Extreme Shocks (urut |robust_z|):")
        top_shocks = (
            alerts_extreme.assign(abs_z=lambda d: d["robust_z"].abs())
            .sort_values("abs_z", ascending=False)
            .head(10)[
                ["period_date", "series_type", "commodity_scope", "entity_name",
                 "actual_value", "expected_baseline", "impact_pct_vs_baseline", "robust_z", "shock_direction"]
            ]
        )
        print(top_shocks.to_string(index=False))
    else:
        print("\nTidak ada Extreme Shock material pada ambang saat ini.")

    print("\n=== 4. PARTNER SHOCK SIMULATION (TOTAL EXPORT, -20% & REGIONAL) ===")
    sim_view = shock_sim[
        (shock_sim["commodity_scope"] == "total")
        & (
            (shock_sim["scenario_type"] == "regional_contagion")
            | (shock_sim["shock_pct"] == -20.0)
        )
    ].sort_values("export_loss_usd_mn")[
        ["scenario_type", "scenario_name", "baseline_exposed_usd_mn", "export_loss_usd_mn", "export_impact_pct", "hhi_delta"]
    ]
    print(sim_view.to_string(index=False))

    print(f"\nSemua artefak Gold tersimpan di: {GOLD_DIR}")


if __name__ == "__main__":
    main()