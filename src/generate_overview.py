from datetime import datetime
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch, Rectangle

# ---------------------------------------------------------------------------
# Paths & Palette ("ID Trade Calm Blue")
# ---------------------------------------------------------------------------
GOLD_DIR = Path("data/gold")
OUT_PNG = Path("docs/assets/executive_overview.png")
OUT_PDF = Path("docs/reports/executive_overview.pdf")

BG_CANVAS = "#F1F5F9"
CARD_BG = "#FFFFFF"
CARD_EDGE = "#CBD5E1"
NAVY = "#1B365D"
NAVY_MID = "#2E5B88"
BLUE = "#5B9BD5"
TEAL = "#1F6E8C"
AMBER = "#B06000"
RED = "#C5221F"
GREEN = "#137333"
TEXT_DARK = "#0F172A"
TEXT_MUTED = "#475569"
TEXT_LIGHT = "#64748B"
GRID_COLOR = "#E2E8F0"

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "axes.edgecolor": CARD_EDGE,
        "axes.linewidth": 0.7,
        "xtick.color": TEXT_MUTED,
        "ytick.color": TEXT_MUTED,
    }
)


def to_bool(series: pd.Series) -> pd.Series:
    if pd.api.types.is_bool_dtype(series):
        return series.fillna(False)
    return series.astype(str).str.strip().str.lower().isin({"true", "1", "yes"})


def tier_colors(tier: str) -> tuple[str, str, str]:
    """Return (text_color, badge_bg, short_label) for HHI risk tier."""
    t = str(tier).strip().lower()
    if "high" in t:
        return RED, "#FEE2E2", "High"
    if "moderate" in t:
        return AMBER, "#FEF3C7", "Moderate"
    return GREEN, "#DCFCE7", "Low"


def add_card(fig, x: float, y: float, w: float, h: float, accent: str | None = None):
    card = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.0,rounding_size=0.004",
        mutation_aspect=16 / 9,
        facecolor=CARD_BG,
        edgecolor=CARD_EDGE,
        linewidth=0.8,
        transform=fig.transFigure,
        zorder=0,
    )
    fig.patches.append(card)
    if accent:
        bar = Rectangle(
            (x, y + 0.002),
            0.005,
            h - 0.004,
            facecolor=accent,
            edgecolor="none",
            transform=fig.transFigure,
            zorder=0.5,
        )
        fig.patches.append(bar)


def main():
    # -----------------------------------------------------------------------
    # 1. Load Gold CSVs
    # -----------------------------------------------------------------------
    partners = pd.read_csv(GOLD_DIR / "partner_ttm_baseline.csv")
    hhi_latest = pd.read_csv(GOLD_DIR / "hhi_summary_latest.csv")
    hhi_trend = pd.read_csv(GOLD_DIR / "hhi_trend_monthly.csv")
    pv_sector = pd.read_csv(GOLD_DIR / "pv_sector_summary.csv")
    pv_detail = pd.read_csv(GOLD_DIR / "price_volume_decomposition.csv")
    alerts = pd.read_csv(GOLD_DIR / "export_shock_alerts.csv")

    # -----------------------------------------------------------------------
    # 2. Compute & Audit Headline KPIs Dynamically
    # -----------------------------------------------------------------------
    partners_total = partners[partners["commodity_scope"].astype(str).str.lower() == "total"].copy()
    ttm_window = str(partners_total["ttm_window"].iloc[0])
    total_export_ttm = float(partners_total["scope_total_usd_mn"].iloc[0])

    top10 = (
        partners_total[
            (partners_total["partner_granularity"].astype(str).str.lower() == "country")
            & (~to_bool(partners_total["is_residual_other"]))
        ]
        .dropna(subset=["partner_name_clean", "ttm_usd_mn"])
        .sort_values("ttm_usd_mn", ascending=False)
        .head(10)
        .copy()
    )
    top1_name = str(top10["partner_name_clean"].iloc[0])
    top1_share = float(top10["share_of_total_pct"].iloc[0])

    hhi_pc_exp = hhi_latest[
        (hhi_latest["dimension_type"].astype(str).str.lower() == "partner_country")
        & (hhi_latest["flow"].astype(str).str.lower() == "export")
    ]
    nm_row = hhi_pc_exp[hhi_pc_exp["commodity_scope"].astype(str).str.lower() == "nonmigas"].iloc[0]
    mg_row = hhi_pc_exp[hhi_pc_exp["commodity_scope"].astype(str).str.lower() == "migas"].iloc[0]

    nm_hhi = float(nm_row["ttm_avg_hhi_excl"])
    nm_delta = float(nm_row["ttm_hhi_delta"])
    nm_color, _, nm_short = tier_colors(nm_row["latest_risk_tier"])

    mg_hhi = float(mg_row["ttm_avg_hhi_excl"])
    mg_delta = float(mg_row["ttm_hhi_delta"])
    mg_color, _, mg_short = tier_colors(mg_row["latest_risk_tier"])

    pv_sector["commodity_scope"] = pv_sector["commodity_scope"].astype(str).str.lower()
    pv_sector = pv_sector.sort_values("ttm_value_usd_mn", ascending=False).reset_index(drop=True)
    ind_row = pv_sector[pv_sector["commodity_scope"] == "industry"].iloc[0]
    ind_yoy = float(ind_row["ttm_yoy_pct"])
    ind_p = float(ind_row["weighted_price_pp"])
    ind_v = float(ind_row["weighted_volume_pp"])
    ind_color = GREEN if ind_yoy >= 0 else RED

    lmdi_max_err = float(pv_detail["lmdi_check_err"].abs().max())

    is_obs = to_bool(alerts["is_observed"])
    is_mat = to_bool(alerts["is_material"])
    is_extreme = alerts["shock_tier"].astype(str).str.contains("extreme", case=False, na=False)
    is_non_normal = alerts["shock_tier"].astype(str).str.strip().str.lower() != "normal"

    n_extreme_mat = int((is_mat & is_extreme).sum())
    n_obs = int(is_obs.sum())
    shock_rate_obs = float((is_obs & is_non_normal).sum() / n_obs * 100) if n_obs else 0.0
    shock_rate_all = float(is_non_normal.mean() * 100) if len(alerts) else 0.0

    # Residual note lookup (port import migas)
    port_migas = hhi_latest[
        (hhi_latest["dimension_type"].astype(str).str.lower() == "port")
        & (hhi_latest["flow"].astype(str).str.lower() == "import")
        & (hhi_latest["commodity_scope"].astype(str).str.lower() == "migas")
    ]
    if len(port_migas):
        pm_res = float(port_migas.iloc[0]["ttm_avg_residual_pct"])
        pm_top1 = str(port_migas.iloc[0]["latest_top1_entity"])
        residual_note = f"Port import migas residual: {pm_res:.1f}% ('{pm_top1}'); "
    else:
        residual_note = ""

    # Print audit summary to terminal
    print("=== EXECUTIVE OVERVIEW KPI AUDIT ===")
    print(f"TTM Window              : {ttm_window}")
    print(f"Total Export TTM        : ${total_export_ttm:,.2f} Mn (Top-1: {top1_name} {top1_share:.1f}%)")
    print(f"Export Nonmigas HHI     : {nm_hhi:,.1f} (Δ {nm_delta:+.1f}, {nm_row['latest_risk_tier']})")
    print(f"Export Migas HHI        : {mg_hhi:,.1f} (Δ {mg_delta:+.1f}, {mg_row['latest_risk_tier']})")
    print(f"Industry YoY TTM        : {ind_yoy:+.2f}% (Price {ind_p:+.2f} pp | Volume {ind_v:+.2f} pp)")
    print(f"LMDI Max Abs Error      : {lmdi_max_err:.2e} pp")
    print(f"Extreme Material Alerts : {n_extreme_mat:,} (shock tiers: {alerts['shock_tier'].value_counts().to_dict()})")
    print(
        f"Non-Normal Shock Rate   : {shock_rate_obs:.2f}% of {n_obs:,} observed | {shock_rate_all:.2f}% of {len(alerts):,} total rows"
    )
    print("\n=== PV SECTOR SUMMARY (ACTUAL CSV) ===")
    print(
        pv_sector[["commodity_scope", "ttm_yoy_pct", "weighted_price_pp", "weighted_volume_pp"]].to_string(index=False)
    )

    # -----------------------------------------------------------------------
    # 3. Create 16:9 Canvas
    # -----------------------------------------------------------------------
    fig = plt.figure(figsize=(16, 9), facecolor=BG_CANVAS)

    # Header banner
    fig.patches.append(
        Rectangle((0.0, 0.905), 1.0, 0.095, facecolor=NAVY, edgecolor="none", transform=fig.transFigure, zorder=1)
    )
    fig.patches.append(
        Rectangle((0.0, 0.899), 1.0, 0.006, facecolor=BLUE, edgecolor="none", transform=fig.transFigure, zorder=1)
    )
    fig.text(
        0.022,
        0.954,
        "INDONESIA TRADE SHOCK RADAR",
        fontsize=20,
        fontweight="bold",
        color="#FFFFFF",
        va="center",
    )
    fig.text(
        0.022,
        0.921,
        f"BPS Web API  →  DuckDB / dbt (PASS=51)   •   TTM Window: {ttm_window}   •   LMDI Max Abs Error: {lmdi_max_err:.2e} pp",
        fontsize=9.3,
        color="#D6E4F0",
        va="center",
    )
    fig.text(
        0.978,
        0.954,
        "EXECUTIVE OVERVIEW",
        fontsize=9.2,
        fontweight="bold",
        color="#FFFFFF",
        ha="right",
        va="center",
        bbox=dict(boxstyle="round,pad=0.45", facecolor="#2C4E80", edgecolor="#5B9BD5", linewidth=0.7),
    )
    fig.text(
        0.978,
        0.921,
        f"Gold Marts (7 CSVs)   •   Generated {datetime.now().strftime('%Y-%m-%d')}",
        fontsize=8.2,
        color="#B8CCE4",
        ha="right",
        va="center",
    )

    # -----------------------------------------------------------------------
    # 4. KPI Strip (5 Cards)
    # -----------------------------------------------------------------------
    kpis = [
        (
            "TOTAL EXPORT TTM (US$ Mn)",
            f"${total_export_ttm:,.0f} Mn",
            f"Top-1: {top1_name} ({top1_share:.1f}% share)",
            NAVY,
        ),
        (
            "EXPORT NONMIGAS HHI",
            f"{nm_hhi:,.1f}",
            f"{nm_short} (1,500–2,500)  •  Δ {nm_delta:+.1f}",
            nm_color,
        ),
        (
            "EXPORT MIGAS HHI",
            f"{mg_hhi:,.1f}",
            f"{mg_short} (>2,500)  •  Δ {mg_delta:+.1f}",
            mg_color,
        ),
        (
            "INDUSTRY YoY TTM",
            f"{ind_yoy:+.2f}%",
            f"Price {ind_p:+.2f} pp  |  Vol {ind_v:+.2f} pp",
            ind_color,
        ),
        (
            "EXTREME SHOCK ALERTS",
            f"{n_extreme_mat:,}",
            f"{shock_rate_obs:.2f}% non-normal ({n_obs:,} obs)",
            RED,
        ),
    ]

    kpi_y, kpi_h, kpi_w, kpi_gap = 0.774, 0.106, 0.182, 0.0125
    for i, (title, value, sub, color) in enumerate(kpis):
        x0 = 0.020 + i * (kpi_w + kpi_gap)
        add_card(fig, x0, kpi_y, kpi_w, kpi_h, accent=color)
        fig.text(
            x0 + 0.013,
            kpi_y + 0.082,
            title,
            fontsize=7.6,
            fontweight="bold",
            color=TEXT_MUTED,
            va="center",
        )
        fig.text(
            x0 + 0.013,
            kpi_y + 0.044,
            value,
            fontsize=18.2,
            fontweight="bold",
            color=color,
            va="center",
        )
        fig.text(
            x0 + 0.013,
            kpi_y + 0.016,
            sub,
            fontsize=7.2,
            color=TEXT_LIGHT,
            va="center",
        )

    # -----------------------------------------------------------------------
    # 5. Four Main Panel Cards (2 x 2)
    # -----------------------------------------------------------------------
    add_card(fig, 0.020, 0.408, 0.472, 0.344)  # Top-Left
    add_card(fig, 0.508, 0.408, 0.472, 0.344)  # Top-Right
    add_card(fig, 0.020, 0.044, 0.472, 0.344)  # Bottom-Left
    add_card(fig, 0.508, 0.044, 0.472, 0.344)  # Bottom-Right

    # --- Panel TL: Top 10 Sovereign Export Partners ---
    fig.text(
        0.034,
        0.728,
        "Top 10 Sovereign Export Partners (TTM, US$ Mn)",
        fontsize=10.5,
        fontweight="bold",
        color=TEXT_DARK,
    )
    fig.text(
        0.034,
        0.706,
        f"Scope: Total  •  Country granularity (excl. residual groupings)  •  Window {ttm_window}",
        fontsize=7.4,
        color=TEXT_LIGHT,
    )

    ax_tl = fig.add_axes([0.118, 0.440, 0.358, 0.248], zorder=5)
    ax_tl.set_facecolor("none")
    t10 = top10.sort_values("ttm_usd_mn", ascending=True)
    bar_colors = [BLUE] * 7 + [NAVY_MID] * 2 + [NAVY]
    bars = ax_tl.barh(t10["partner_name_clean"], t10["ttm_usd_mn"], color=bar_colors, height=0.68, zorder=3)
    max_val = float(t10["ttm_usd_mn"].max())
    ax_tl.set_xlim(0, max_val * 1.32)
    ax_tl.grid(axis="x", color=GRID_COLOR, linewidth=0.6, zorder=0)
    ax_tl.spines["top"].set_visible(False)
    ax_tl.spines["right"].set_visible(False)
    ax_tl.spines["left"].set_color(CARD_EDGE)
    ax_tl.spines["bottom"].set_color(CARD_EDGE)
    ax_tl.tick_params(axis="y", labelsize=7.7, length=0, colors=TEXT_DARK)
    ax_tl.tick_params(axis="x", labelsize=7.2)
    ax_tl.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))

    for bar, (_, r) in zip(bars, t10.iterrows(), strict=True):
        val = float(r["ttm_usd_mn"])
        pct = float(r["share_of_total_pct"])
        ax_tl.text(
            val + max_val * 0.018,
            bar.get_y() + bar.get_height() / 2,
            f"${val:,.0f} ({pct:.1f}%)",
            va="center",
            ha="left",
            fontsize=6.9,
            color=TEXT_DARK,
            fontweight="bold" if pct == top1_share else "normal",
        )

    # --- Panel TR: LMDI Sector YoY Price vs Volume ---
    fig.text(
        0.522,
        0.728,
        "LMDI Sector YoY: Price vs Volume Contribution (pp)",
        fontsize=10.5,
        fontweight="bold",
        color=TEXT_DARK,
    )
    fig.text(
        0.522,
        0.706,
        f"Weighted TTM decomposition (percentage points)  •  Exact residual max err: {lmdi_max_err:.2e} pp",
        fontsize=7.4,
        color=TEXT_LIGHT,
    )

    ax_tr = fig.add_axes([0.556, 0.452, 0.408, 0.214], zorder=5)
    ax_tr.set_facecolor("none")
    x_idx = np.arange(len(pv_sector))
    bw = 0.34
    p_vals = pv_sector["weighted_price_pp"].to_numpy(dtype=float)
    v_vals = pv_sector["weighted_volume_pp"].to_numpy(dtype=float)

    ax_tr.bar(x_idx - bw / 2, p_vals, width=bw, color=NAVY, label="Price Effect (pp)", zorder=3)
    ax_tr.bar(x_idx + bw / 2, v_vals, width=bw, color=BLUE, label="Volume Effect (pp)", zorder=3)
    ax_tr.axhline(0, color=TEXT_MUTED, linewidth=0.9, zorder=2)

    all_pv = np.concatenate([p_vals, v_vals, [0.0]])
    y_min, y_max = float(all_pv.min()), float(all_pv.max())
    y_pad = max(y_max - y_min, 8.0) * 0.24
    ax_tr.set_ylim(y_min - y_pad, y_max + y_pad)

    x_labels = [
        f"{r['commodity_scope'].title()}\n(YoY {float(r['ttm_yoy_pct']):+.2f}%)" for _, r in pv_sector.iterrows()
    ]
    ax_tr.set_xticks(x_idx)
    ax_tr.set_xticklabels(x_labels, fontsize=8.0, color=TEXT_DARK)
    ax_tr.tick_params(axis="y", labelsize=7.3)
    ax_tr.tick_params(axis="x", length=0, pad=5)
    ax_tr.grid(axis="y", color=GRID_COLOR, linewidth=0.6, zorder=0)
    ax_tr.spines["top"].set_visible(False)
    ax_tr.spines["right"].set_visible(False)
    ax_tr.spines["bottom"].set_color(CARD_EDGE)

    text_off = max(y_max - y_min, 8.0) * 0.035
    for i, (pv, vv) in enumerate(zip(p_vals, v_vals, strict=True)):
        ax_tr.text(
            i - bw / 2,
            pv + (text_off if pv >= 0 else -text_off),
            f"{pv:+.2f}",
            ha="center",
            va="bottom" if pv >= 0 else "top",
            fontsize=7.3,
            fontweight="bold",
            color=NAVY,
        )
        ax_tr.text(
            i + bw / 2,
            vv + (text_off if vv >= 0 else -text_off),
            f"{vv:+.2f}",
            ha="center",
            va="bottom" if vv >= 0 else "top",
            fontsize=7.3,
            fontweight="bold",
            color=NAVY_MID,
        )

    ax_tr.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, 1.01),
        ncol=2,
        frameon=False,
        fontsize=7.8,
    )

    # --- Panel BL: Partner Country Export HHI Trend ---
    fig.text(
        0.034,
        0.364,
        "Partner Country Export HHI Trend (excl. Other)",
        fontsize=10.5,
        fontweight="bold",
        color=TEXT_DARK,
    )
    fig.text(
        0.034,
        0.342,
        "Monthly HHI (excl. residual)  •  End labels = latest month; KPI cards = TTM avg  •  Thresholds: 1,500 & 2,500",
        fontsize=7.0,
        color=TEXT_LIGHT,
    )

    ax_bl = fig.add_axes([0.068, 0.088, 0.408, 0.214], zorder=5)
    ax_bl.set_facecolor("none")
    ht = hhi_trend[
        (hhi_trend["dimension_type"].astype(str).str.lower() == "partner_country")
        & (hhi_trend["flow"].astype(str).str.lower() == "export")
        & (hhi_trend["commodity_scope"].astype(str).str.lower().isin(["nonmigas", "migas"]))
    ].copy()
    ht["period_date"] = pd.to_datetime(ht["period_date"])
    ht = ht.groupby(["period_date", "commodity_scope"], as_index=False)["hhi_excl_other"].mean()

    d_min, d_max = ht["period_date"].min(), ht["period_date"].max()
    piv = ht.pivot(index="period_date", columns="commodity_scope", values="hhi_excl_other").sort_index()

    endpoints = []
    for scope, color, label in [("nonmigas", NAVY, "Nonmigas"), ("migas", TEAL, "Migas")]:
        sub = ht[ht["commodity_scope"].str.lower() == scope].sort_values("period_date")
        ax_bl.plot(sub["period_date"], sub["hhi_excl_other"], color=color, linewidth=2.0, label=label, zorder=3)
        last_d, last_v = sub["period_date"].iloc[-1], float(sub["hhi_excl_other"].iloc[-1])
        ax_bl.scatter([last_d], [last_v], color=color, s=24, zorder=4)
        endpoints.append((last_d, last_v, color, label))

    # Threshold lines + auto-placed pill labels at maximum clearance from both curves
    ax_bl.axhline(1500, color=AMBER, linestyle="--", linewidth=1.0, alpha=0.85, zorder=2)
    ax_bl.axhline(2500, color=RED, linestyle="--", linewidth=1.0, alpha=0.85, zorder=2)
    cand = piv.loc[(piv.index >= d_min + pd.Timedelta(days=60)) & (piv.index <= d_max - pd.Timedelta(days=200))]
    for thresh, color, lbl in [(1500, AMBER, "1,500 Moderate"), (2500, RED, "2,500 High")]:
        best_d = (cand - thresh).abs().min(axis=1).idxmax() if len(cand) else d_min + pd.Timedelta(days=180)
        ax_bl.text(
            best_d,
            thresh,
            lbl,
            fontsize=6.1,
            color=color,
            fontweight="bold",
            va="center",
            ha="center",
            zorder=6,
            bbox=dict(boxstyle="round,pad=0.22", facecolor=CARD_BG, edgecolor=color, linewidth=0.5, alpha=0.95),
        )

    # End labels with explicit latest month
    if len(endpoints) == 2 and abs(endpoints[0][1] - endpoints[1][1]) < 240:
        offsets = [-120, 120] if endpoints[0][1] < endpoints[1][1] else [120, -120]
    else:
        offsets = [0, 0]
    for (last_d, last_v, color, label), dy in zip(endpoints, offsets, strict=True):
        mo_lbl = last_d.strftime("%b '%y")
        ax_bl.text(
            last_d + pd.Timedelta(days=22),
            last_v + dy,
            f"{label} ({mo_lbl})\n{last_v:,.0f}",
            fontsize=6.3,
            color=color,
            fontweight="bold",
            va="center",
            ha="left",
        )

    y_vals_hhi = ht["hhi_excl_other"].to_numpy(dtype=float)
    ax_bl.set_ylim(min(1150.0, float(y_vals_hhi.min()) - 180), max(2850.0, float(y_vals_hhi.max()) + 240))
    ax_bl.set_xlim(d_min - pd.Timedelta(days=25), d_max + pd.Timedelta(days=380))
    tick_dates = pd.date_range(start=d_min, end=d_max, freq="6MS")
    ax_bl.set_xticks(tick_dates)
    ax_bl.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax_bl.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax_bl.tick_params(axis="x", labelsize=7.0, rotation=20)
    ax_bl.tick_params(axis="y", labelsize=7.2)
    ax_bl.grid(axis="y", color=GRID_COLOR, linewidth=0.6, zorder=0)
    ax_bl.spines["top"].set_visible(False)
    ax_bl.spines["right"].set_visible(False)
    ax_bl.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=False, fontsize=7.8)

    # --- Panel BR: HHI Concentration Snapshot Table ---
    fig.text(0.522, 0.364, "HHI Concentration Snapshot (Latest TTM)", fontsize=10.5, fontweight="bold", color=TEXT_DARK)
    fig.text(
        0.522,
        0.342,
        f"All {len(hhi_latest)} dimension × flow × scope slices  •  Excluding residual groupings (excl. Other)",
        fontsize=7.4,
        color=TEXT_LIGHT,
    )

    ax_br = fig.add_axes([0.520, 0.056, 0.448, 0.270], zorder=5)
    ax_br.set_xlim(0, 1)
    ax_br.set_ylim(0, 1)
    ax_br.axis("off")

    hs = hhi_latest.sort_values(["dimension_type", "flow", "commodity_scope"]).reset_index(drop=True)
    col_labels = ["Dimension", "Flow", "Scope", "TTM HHI", "Δ HHI", "Top-1 Entity", "Risk Tier"]
    col_widths = [0.195, 0.085, 0.115, 0.105, 0.095, 0.255, 0.150]
    col_align = ["left", "left", "left", "right", "right", "left", "center"]
    col_x = np.cumsum([0.0] + col_widths[:-1])

    n_rows = len(hs)
    header_h = 0.108
    row_h = (1.0 - header_h) / n_rows
    y_hdr = 1.0 - header_h

    # Navy header bar
    ax_br.add_patch(Rectangle((0.0, y_hdr), 1.0, header_h, facecolor=NAVY, edgecolor="none", zorder=1))
    for lbl, x0, w, al in zip(col_labels, col_x, col_widths, col_align, strict=True):
        tx = x0 + 0.010 if al == "left" else (x0 + w - 0.010 if al == "right" else x0 + w / 2)
        ax_br.text(
            tx,
            y_hdr + header_h / 2,
            lbl,
            color="#FFFFFF",
            fontsize=6.9,
            fontweight="bold",
            ha=al,
            va="center",
            zorder=2,
        )

    # Zebra data rows + rounded Risk Tier badge
    for i, (_, r) in enumerate(hs.iterrows()):
        y0 = y_hdr - (i + 1) * row_h
        zebra = "#FFFFFF" if i % 2 == 0 else "#F8FAFC"
        ax_br.add_patch(Rectangle((0.0, y0), 1.0, row_h, facecolor=zebra, edgecolor="none", zorder=1))
        ax_br.plot([0.0, 1.0], [y0, y0], color=GRID_COLOR, linewidth=0.6, zorder=2)

        dim = str(r["dimension_type"]).replace("_", " ").title()
        flw = str(r["flow"]).title()
        scp = str(r["commodity_scope"]).title()
        hhi_val = float(r["ttm_avg_hhi_excl"])
        d_val = float(r["ttm_hhi_delta"])
        top1_ent = str(r["latest_top1_entity"])
        if len(top1_ent) > 22:
            top1_ent = top1_ent[:21] + "…"
        t_col, t_bg, t_lbl = tier_colors(r["latest_risk_tier"])
        d_col = RED if d_val > 0 else (GREEN if d_val < 0 else TEXT_MUTED)

        vals = [dim, flw, scp, f"{hhi_val:,.1f}", f"{d_val:+,.1f}", top1_ent, t_lbl]
        for j, (val, x0, w, al) in enumerate(zip(vals, col_x, col_widths, col_align, strict=True)):
            yc = y0 + row_h / 2
            if j == 6:
                pad_x, pad_y = 0.012, row_h * 0.16
                ax_br.add_patch(
                    FancyBboxPatch(
                        (x0 + pad_x, y0 + pad_y),
                        w - 2 * pad_x,
                        row_h - 2 * pad_y,
                        boxstyle="round,pad=0.0,rounding_size=0.008",
                        mutation_aspect=2.95,
                        facecolor=t_bg,
                        edgecolor="none",
                        zorder=2,
                    )
                )
                ax_br.text(
                    x0 + w / 2,
                    yc,
                    val,
                    color=t_col,
                    fontsize=6.4,
                    fontweight="bold",
                    ha="center",
                    va="center",
                    zorder=3,
                )
            else:
                tx = x0 + 0.010 if al == "left" else x0 + w - 0.010
                txt_col = d_col if j == 4 else TEXT_DARK
                weight = "bold" if j in (3, 4) else "normal"
                ax_br.text(
                    tx,
                    yc,
                    val,
                    color=txt_col,
                    fontsize=6.55,
                    fontweight=weight,
                    ha=al,
                    va="center",
                    zorder=3,
                )

    # -----------------------------------------------------------------------
    # 6. Footer
    # -----------------------------------------------------------------------
    fig.text(
        0.020,
        0.020,
        f"Notes: Gold CSV marts (TTM {ttm_window}). {residual_note}"
        f"STL residuals heavy-tailed ({shock_rate_obs:.2f}% non-normal, n={n_obs:,}; {n_extreme_mat:,} extreme). "
        "ΔHHI > 0 = rising conc.",
        fontsize=6.3,
        style="italic",
        color=TEXT_LIGHT,
        va="center",
    )
    fig.text(
        0.980,
        0.020,
        "id-trade-shock-radar  •  Mochammad Ridho Darmawan",
        fontsize=6.7,
        color=TEXT_LIGHT,
        ha="right",
        va="center",
    )

    # -----------------------------------------------------------------------
    # 7. Save Outputs
    # -----------------------------------------------------------------------
    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    OUT_PDF.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PNG, dpi=300, facecolor=BG_CANVAS)
    fig.savefig(OUT_PDF, facecolor=BG_CANVAS)
    plt.close(fig)

    print(f"\nSaved PNG : {OUT_PNG.resolve()}")
    print(f"Saved PDF : {OUT_PDF.resolve()}")


if __name__ == "__main__":
    main()
