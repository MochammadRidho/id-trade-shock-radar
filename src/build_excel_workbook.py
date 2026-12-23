from __future__ import annotations

import argparse
import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from src.config import GOLD_DIR

# Calm Executive Blue Palette
NAVY = "1B365D"
STEEL = "2B5B84"
SLATE = "4A7C9B"
TEAL = "1F6E8C"
ICE = "EAF2F8"
ZEBRA = "F5F8FB"
BORDER_COLOR = "CBD5E1"
TEXT_DARK = "1E293B"
TEXT_MUTED = "64748B"
WHITE = "FFFFFF"

GREEN_BG = "E6F4EA"
GREEN_FG = "137333"
AMBER_BG = "FEF7E0"
AMBER_FG = "B06000"
RED_BG = "FCE8E6"
RED_FG = "C5221F"

THIN_SIDE = Side(style="thin", color=BORDER_COLOR)
MED_NAVY_SIDE = Side(style="medium", color=NAVY)
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
HEADER_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=MED_NAVY_SIDE, bottom=MED_NAVY_SIDE)

FONT_TITLE = Font(name="Calibri", size=16, bold=True, color=WHITE)
FONT_SUBTITLE = Font(name="Calibri", size=10, italic=True, color=WHITE)
FONT_SEC_HDR = Font(name="Calibri", size=11, bold=True, color=WHITE)
FONT_TBL_HDR = Font(name="Calibri", size=10, bold=True, color=WHITE)
FONT_BODY = Font(name="Calibri", size=10, color=TEXT_DARK)
FONT_BODY_BOLD = Font(name="Calibri", size=10, bold=True, color=TEXT_DARK)
FONT_MUTED = Font(name="Calibri", size=9, italic=True, color=TEXT_MUTED)
FONT_KPI_LBL = Font(name="Calibri", size=9, bold=True, color=STEEL)
FONT_KPI_VAL = Font(name="Calibri", size=16, bold=True, color=NAVY)
FONT_KPI_SUB = Font(name="Calibri", size=8, color=TEXT_MUTED)

FILL_NAVY = PatternFill("solid", fgColor=NAVY)
FILL_STEEL = PatternFill("solid", fgColor=STEEL)
FILL_SLATE = PatternFill("solid", fgColor=SLATE)
FILL_ICE = PatternFill("solid", fgColor=ICE)
FILL_ZEBRA = PatternFill("solid", fgColor=ZEBRA)
FILL_WHITE = PatternFill("solid", fgColor=WHITE)

ALIGN_LEFT = Alignment(horizontal="left", vertical="center")
ALIGN_LEFT_WRAP = Alignment(horizontal="left", vertical="center", wrap_text=True)
ALIGN_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_RIGHT = Alignment(horizontal="right", vertical="center")


def clean_val(val: Any) -> Any:
    """Convert pandas/numpy scalars safely for openpyxl cells."""
    if val is None or (isinstance(val, float) and not np.isfinite(val)):
        return None
    if isinstance(val, (np.floating, float)):
        fval = float(val)
        return fval if np.isfinite(fval) else None
    if isinstance(val, np.integer):
        return int(val)
    if isinstance(val, np.bool_):
        return bool(val)
    if isinstance(val, pd.Timestamp):
        return val.date()
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    return val


def style_merged_box(
    ws: Worksheet,
    min_row: int,
    min_col: int,
    max_row: int,
    max_col: int,
    fill: PatternFill | None = None,
    border: Border | None = None,
) -> None:
    ws.merge_cells(start_row=min_row, start_column=min_col, end_row=max_row, end_column=max_col)
    for r in range(min_row, max_row + 1):
        for c in range(min_col, max_col + 1):
            cell = ws.cell(row=r, column=c)
            if fill is not None:
                cell.fill = fill
            if border is not None:
                cell.border = border


def setup_print(ws: Worksheet, landscape: bool = True, fit_height: int = 0) -> None:
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE if landscape else ws.ORIENTATION_PORTRAIT
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = fit_height
    ws.page_margins.left = 0.4
    ws.page_margins.right = 0.4
    ws.page_margins.top = 0.45
    ws.page_margins.bottom = 0.45


def write_sheet_banner(ws: Worksheet, title: str, subtitle: str, n_cols: int) -> None:
    ws.row_dimensions[1].height = 28
    ws.row_dimensions[2].height = 19
    ws.row_dimensions[3].height = 8

    style_merged_box(ws, 1, 1, 1, n_cols, fill=FILL_NAVY)
    c1 = ws.cell(row=1, column=1, value=title)
    c1.font = Font(name="Calibri", size=14, bold=True, color=WHITE)
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)

    style_merged_box(ws, 2, 1, 2, n_cols, fill=FILL_STEEL)
    c2 = ws.cell(row=2, column=1, value=subtitle)
    c2.font = FONT_SUBTITLE
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)


def write_table(
    ws: Worksheet,
    df: pd.DataFrame,
    start_row: int,
    start_col: int = 1,
    headers: dict[str, str] | None = None,
    formats: dict[str, str] | None = None,
    widths: dict[str, float] | None = None,
    formula_cols: dict[str, Any] | None = None,
    auto_filter: bool = True,
    freeze: bool = True,
) -> tuple[int, int, dict[str, str]]:
    cols = list(df.columns)
    headers = headers or {}
    formats = formats or {}
    widths = widths or {}
    formula_cols = formula_cols or {}

    col_letters: dict[str, str] = {}
    ws.row_dimensions[start_row].height = 26

    for idx, col_name in enumerate(cols):
        c_idx = start_col + idx
        letter = get_column_letter(c_idx)
        col_letters[col_name] = letter
        cell = ws.cell(row=start_row, column=c_idx, value=headers.get(col_name, col_name))
        cell.font = FONT_TBL_HDR
        cell.fill = FILL_NAVY
        cell.alignment = ALIGN_CENTER
        cell.border = HEADER_BORDER

    n_rows = len(df)
    records = df.to_dict(orient="records")
    for r_offset, rec in enumerate(records, start=1):
        excel_row = start_row + r_offset
        row_fill = FILL_ZEBRA if r_offset % 2 == 0 else FILL_WHITE
        for idx, col_name in enumerate(cols):
            c_idx = start_col + idx
            if col_name in formula_cols:
                raw_val = formula_cols[col_name](excel_row, col_letters)
            else:
                raw_val = clean_val(rec[col_name])
            cell = ws.cell(row=excel_row, column=c_idx, value=raw_val)
            cell.font = FONT_BODY
            cell.fill = row_fill
            cell.border = CELL_BORDER
            if col_name in formats:
                cell.number_format = formats[col_name]
            if isinstance(raw_val, (int, float)) or col_name in formula_cols:
                cell.alignment = ALIGN_RIGHT
            elif isinstance(raw_val, date):
                cell.alignment = ALIGN_CENTER
            elif isinstance(raw_val, bool):
                cell.alignment = ALIGN_CENTER
            else:
                cell.alignment = ALIGN_LEFT

    last_row = start_row + n_rows
    last_col = start_col + len(cols) - 1

    # Set column widths
    for idx, col_name in enumerate(cols):
        c_idx = start_col + idx
        letter = get_column_letter(c_idx)
        if col_name in widths:
            ws.column_dimensions[letter].width = widths[col_name]
        else:
            hdr_len = len(str(headers.get(col_name, col_name)))
            sample_vals = df[col_name].dropna().astype(str).head(100)
            max_len = max([hdr_len, *(len(s) for s in sample_vals)], default=hdr_len)
            ws.column_dimensions[letter].width = min(max(max_len + 3, 12), 40)

    if auto_filter and n_rows > 0:
        ref = f"{get_column_letter(start_col)}{start_row}:{get_column_letter(last_col)}{last_row}"
        ws.auto_filter.ref = ref
    if freeze:
        ws.freeze_panes = f"{get_column_letter(start_col)}{start_row + 1}"

    return start_row, last_row, col_letters


def add_tier_cf(ws: Worksheet, cell_range: str) -> None:
    ws.conditional_formatting.add(
        cell_range,
        CellIsRule(
            operator="equal",
            formula=['"High Concentration"'],
            fill=PatternFill("solid", fgColor=RED_BG),
            font=Font(name="Calibri", size=10, bold=True, color=RED_FG),
        ),
    )
    ws.conditional_formatting.add(
        cell_range,
        CellIsRule(
            operator="equal",
            formula=['"Moderate"'],
            fill=PatternFill("solid", fgColor=AMBER_BG),
            font=Font(name="Calibri", size=10, bold=True, color=AMBER_FG),
        ),
    )
    ws.conditional_formatting.add(
        cell_range,
        CellIsRule(
            operator="equal",
            formula=['"Diversified"'],
            fill=PatternFill("solid", fgColor=GREEN_BG),
            font=Font(name="Calibri", size=10, bold=True, color=GREEN_FG),
        ),
    )


def add_shock_cf(ws: Worksheet, cell_range: str) -> None:
    ws.conditional_formatting.add(
        cell_range,
        CellIsRule(
            operator="equal",
            formula=['"Extreme Shock"'],
            fill=PatternFill("solid", fgColor=RED_BG),
            font=Font(name="Calibri", size=10, bold=True, color=RED_FG),
        ),
    )
    ws.conditional_formatting.add(
        cell_range,
        CellIsRule(
            operator="equal",
            formula=['"Moderate Shock"'],
            fill=PatternFill("solid", fgColor=AMBER_BG),
            font=Font(name="Calibri", size=10, bold=True, color=AMBER_FG),
        ),
    )


def load_gold_data(gold_dir: Path) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    required_csvs = [
        "price_volume_decomposition",
        "pv_sector_summary",
        "export_shock_alerts",
        "partner_ttm_baseline",
        "partner_shock_simulation",
        "hhi_trend_monthly",
        "hhi_summary_latest",
    ]
    dfs: dict[str, pd.DataFrame] = {}
    for stem in required_csvs:
        path = gold_dir / f"{stem}.csv"
        if not path.exists():
            raise FileNotFoundError(f"Artefak Gold tidak ditemukan: {path}")
        df = pd.read_csv(path)
        for col in ("period_date", "ttm_start", "ttm_end"):
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce")
        dfs[stem] = df

    summary_path = gold_dir / "analysis_summary.json"
    if not summary_path.exists():
        raise FileNotFoundError(f"File ringkasan tidak ditemukan: {summary_path}")
    with summary_path.open("r", encoding="utf-8") as f:
        meta = json.load(f)
    return dfs, meta


def build_hhi_summary_sheet(wb: Workbook, df: pd.DataFrame) -> tuple[int, int, dict[str, str]]:
    ws = wb.create_sheet("HHI_Summary")
    ws.sheet_properties.tabColor = STEEL
    write_sheet_banner(
        ws,
        "HHI Concentration Summary (TTM vs Prior TTM)",
        "Skor HHI excl. residual 'Lainnya' (0–10.000): <1.500 Diversified | 1.500–2.500 Moderate | >2.500 High Concentration",
        14,
    )

    view = df.copy()
    view["slice_label"] = view["dimension_type"] + " | " + view["flow"] + " | " + view["commodity_scope"]
    cols_order = [
        "slice_label",
        "dimension_type",
        "flow",
        "commodity_scope",
        "ttm_window",
        "ttm_avg_hhi_excl",
        "prior_ttm_avg_hhi_excl",
        "ttm_hhi_delta",
        "ttm_avg_effective_n",
        "ttm_avg_top1_pct",
        "ttm_avg_top3_pct",
        "ttm_avg_residual_pct",
        "latest_top1_entity",
        "latest_risk_tier",
    ]
    view = view[cols_order]

    headers = {
        "slice_label": "Slice (Dim | Flow | Scope)",
        "dimension_type": "Dimension",
        "flow": "Flow",
        "commodity_scope": "Scope",
        "ttm_window": "TTM Window",
        "ttm_avg_hhi_excl": "TTM Avg HHI\n(excl. Other)",
        "prior_ttm_avg_hhi_excl": "Prior TTM\nAvg HHI",
        "ttm_hhi_delta": "Δ HHI\n(Formula)",
        "ttm_avg_effective_n": "Effective N\n(10000/HHI)",
        "ttm_avg_top1_pct": "Top-1 Share\n(%)",
        "ttm_avg_top3_pct": "Top-3 Share\n(%)",
        "ttm_avg_residual_pct": "Residual 'Other'\nShare (%)",
        "latest_top1_entity": "Latest Top-1 Entity",
        "latest_risk_tier": "Risk Tier",
    }
    formats = {
        "ttm_avg_hhi_excl": "#,##0.0",
        "prior_ttm_avg_hhi_excl": "#,##0.0",
        "ttm_hhi_delta": "+#,##0.0;-#,##0.0;0.0",
        "ttm_avg_effective_n": "0.00",
        "ttm_avg_top1_pct": "0.0",
        "ttm_avg_top3_pct": "0.0",
        "ttm_avg_residual_pct": "0.0",
    }
    widths = {
        "slice_label": 31,
        "dimension_type": 16,
        "flow": 9,
        "commodity_scope": 11,
        "ttm_window": 17,
        "ttm_avg_hhi_excl": 13,
        "prior_ttm_avg_hhi_excl": 13,
        "ttm_hhi_delta": 11,
        "ttm_avg_effective_n": 12,
        "ttm_avg_top1_pct": 12,
        "ttm_avg_top3_pct": 12,
        "ttm_avg_residual_pct": 14,
        "latest_top1_entity": 22,
        "latest_risk_tier": 19,
    }
    formula_cols = {
        "ttm_hhi_delta": lambda r, c: f"={c['ttm_avg_hhi_excl']}{r}-{c['prior_ttm_avg_hhi_excl']}{r}",
    }

    hdr_r, last_r, col_map = write_table(
        ws, view, start_row=4, headers=headers, formats=formats, widths=widths, formula_cols=formula_cols
    )
    add_tier_cf(ws, f"{col_map['latest_risk_tier']}{hdr_r + 1}:{col_map['latest_risk_tier']}{last_r}")
    ws.conditional_formatting.add(
        f"{col_map['ttm_avg_hhi_excl']}{hdr_r + 1}:{col_map['ttm_avg_hhi_excl']}{last_r}",
        CellIsRule(operator="greaterThan", formula=["2500"], fill=PatternFill("solid", fgColor=RED_BG), font=Font(color=RED_FG, bold=True)),
    )
    ws.conditional_formatting.add(
        f"{col_map['ttm_avg_hhi_excl']}{hdr_r + 1}:{col_map['ttm_avg_hhi_excl']}{last_r}",
        CellIsRule(operator="between", formula=["1500", "2500"], fill=PatternFill("solid", fgColor=AMBER_BG), font=Font(color=AMBER_FG, bold=True)),
    )
    ws.conditional_formatting.add(
        f"{col_map['ttm_avg_hhi_excl']}{hdr_r + 1}:{col_map['ttm_avg_hhi_excl']}{last_r}",
        CellIsRule(operator="lessThan", formula=["1500"], fill=PatternFill("solid", fgColor=GREEN_BG), font=Font(color=GREEN_FG, bold=True)),
    )

    # Bar chart comparing TTM vs Prior TTM HHI
    chart = BarChart()
    chart.type = "bar"
    chart.grouping = "clustered"
    chart.title = "TTM vs Prior TTM Average HHI (excl. Residual 'Lainnya')"
    chart.x_axis.title = None
    chart.y_axis.title = "HHI Score"
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.x_axis.tickLblPos = "low"
    chart.legend.position = "b"
    chart.width = 27
    chart.height = 11.5

    data_ref = Reference(ws, min_col=6, max_col=7, min_row=hdr_r, max_row=last_r)
    cat_ref = Reference(ws, min_col=1, min_row=hdr_r + 1, max_row=last_r)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cat_ref)
    chart.series[0].graphicalProperties.solidFill = NAVY
    chart.series[1].graphicalProperties.solidFill = "8FB8DE"
    ws.add_chart(chart, f"A{last_r + 2}")

    ws.cell(
        row=last_r + 24,
        column=1,
        value="Catatan: Pada 'port | import | migas', porsi residual 'Lainnya' mencapai ~42,8% sehingga entitas terbesar tampil sebagai 'Lainnya (JAWA)'.",
    ).font = FONT_MUTED
    setup_print(ws, landscape=True, fit_height=1)
    return hdr_r, last_r, col_map


def build_hhi_trend_sheet(wb: Workbook, df: pd.DataFrame) -> None:
    ws = wb.create_sheet("HHI_Monthly_Trend")
    ws.sheet_properties.tabColor = "3D7EA6"
    write_sheet_banner(
        ws,
        "Monthly HHI Trend (Partner Country, Port & Province)",
        "Data deret waktu bulanan dari marts.mart_hhi_monthly (2022-01 s.d. 2026-09)",
        16,
    )

    cols_order = [
        "period_date",
        "dimension_type",
        "flow",
        "commodity_scope",
        "n_entities_all",
        "n_entities_excl_other",
        "total_usd_mn",
        "residual_share_pct",
        "hhi_all",
        "hhi_excl_other",
        "effective_n_excl_other",
        "top1_entity_name",
        "top1_share_pct",
        "top3_share_pct",
        "hhi_risk_tier",
        "hhi_key",
    ]
    view = df[[c for c in cols_order if c in df.columns]].copy()

    headers = {
        "period_date": "Period",
        "dimension_type": "Dimension",
        "flow": "Flow",
        "commodity_scope": "Scope",
        "n_entities_all": "N (All)",
        "n_entities_excl_other": "N (excl. Other)",
        "total_usd_mn": "Total (US$ Mn)",
        "residual_share_pct": "Residual (%)",
        "hhi_all": "HHI (All)",
        "hhi_excl_other": "HHI (excl. Other)",
        "effective_n_excl_other": "Effective N",
        "top1_entity_name": "Top-1 Entity",
        "top1_share_pct": "Top-1 (%)",
        "top3_share_pct": "Top-3 (%)",
        "hhi_risk_tier": "Risk Tier",
        "hhi_key": "Key",
    }
    formats = {
        "period_date": "yyyy-mm-dd",
        "n_entities_all": "#,##0",
        "n_entities_excl_other": "#,##0",
        "total_usd_mn": "#,##0.0",
        "residual_share_pct": "0.0",
        "hhi_all": "#,##0.0",
        "hhi_excl_other": "#,##0.0",
        "effective_n_excl_other": "0.00",
        "top1_share_pct": "0.0",
        "top3_share_pct": "0.0",
    }
    widths = {
        "period_date": 12,
        "dimension_type": 15,
        "flow": 9,
        "commodity_scope": 10,
        "total_usd_mn": 15,
        "top1_entity_name": 21,
        "hhi_risk_tier": 18,
        "hhi_key": 16,
    }

    hdr_r, last_r, col_map = write_table(
        ws, view, start_row=4, headers=headers, formats=formats, widths=widths
    )
    add_tier_cf(ws, f"{col_map['hhi_risk_tier']}{hdr_r + 1}:{col_map['hhi_risk_tier']}{last_r}")

    # Dynamic chart helper table on the right (Cols S:W) for Partner Country HHI
    helper_hdr_r = 21
    helper_cols = [
        ("Period", "yyyy-mm"),
        ("Export Nonmigas", "#,##0.0"),
        ("Export Migas", "#,##0.0"),
        ("Import Nonmigas", "#,##0.0"),
        ("Import Migas", "#,##0.0"),
    ]
    ws.cell(row=helper_hdr_r - 1, column=19, value="Helper Series: Partner Country Monthly HHI (Dynamic SUMIFS)").font = FONT_BODY_BOLD
    for idx, (label, _) in enumerate(helper_cols):
        cell = ws.cell(row=helper_hdr_r, column=19 + idx, value=label)
        cell.font = FONT_TBL_HDR
        cell.fill = FILL_STEEL
        cell.alignment = ALIGN_CENTER
        cell.border = HEADER_BORDER
        ws.column_dimensions[get_column_letter(19 + idx)].width = 15

    dates = sorted(view["period_date"].dropna().unique())
    dt_col = col_map["period_date"]
    dim_col = col_map["dimension_type"]
    fl_col = col_map["flow"]
    sc_col = col_map["commodity_scope"]
    hhi_col = col_map["hhi_excl_other"]

    combos = [
        ("export", "nonmigas"),
        ("export", "migas"),
        ("import", "nonmigas"),
        ("import", "migas"),
    ]
    for i, d_val in enumerate(dates, start=1):
        rr = helper_hdr_r + i
        c_dt = ws.cell(row=rr, column=19, value=clean_val(pd.Timestamp(d_val)))
        c_dt.number_format = "yyyy-mm"
        c_dt.font = FONT_BODY
        c_dt.border = CELL_BORDER
        c_dt.alignment = ALIGN_CENTER
        for j, (flow, scope) in enumerate(combos, start=1):
            formula = (
                f"=SUMIFS(${hhi_col}${hdr_r + 1}:${hhi_col}${last_r},"
                f"${dt_col}${hdr_r + 1}:${dt_col}${last_r},S{rr},"
                f"${dim_col}${hdr_r + 1}:${dim_col}${last_r},\"partner_country\","
                f"${fl_col}${hdr_r + 1}:${fl_col}${last_r},\"{flow}\","
                f"${sc_col}${hdr_r + 1}:${sc_col}${last_r},\"{scope}\")"
            )
            c = ws.cell(row=rr, column=19 + j, value=formula)
            c.number_format = "#,##0.0"
            c.font = FONT_BODY
            c.border = CELL_BORDER
            c.alignment = ALIGN_RIGHT

    helper_last_r = helper_hdr_r + len(dates)
    line_chart = LineChart()
    line_chart.title = "Partner Country Export & Import HHI Trend (excl. Other)"
    line_chart.y_axis.title = "HHI Score"
    line_chart.x_axis.number_format = "yyyy-mm"
    line_chart.x_axis.delete = False
    line_chart.y_axis.delete = False
    line_chart.legend.position = "b"
    line_chart.width = 21
    line_chart.height = 9.0

    data_ref = Reference(ws, min_col=20, max_col=23, min_row=helper_hdr_r, max_row=helper_last_r)
    cats_ref = Reference(ws, min_col=19, min_row=helper_hdr_r + 1, max_row=helper_last_r)
    line_chart.add_data(data_ref, titles_from_data=True)
    line_chart.set_categories(cats_ref)
    line_colors = [NAVY, "C5221F", "3D7EA6", "D97706"]
    for series, color in zip(line_chart.series, line_colors, strict=True):
        series.graphicalProperties.line.solidFill = color
        series.graphicalProperties.line.width = 22000
    ws.add_chart(line_chart, "S4")
    setup_print(ws, landscape=True, fit_height=0)


def build_pv_sector_sheet(wb: Workbook, df: pd.DataFrame, max_err: float) -> tuple[int, int, dict[str, str]]:
    ws = wb.create_sheet("PV_Sector_Summary")
    ws.sheet_properties.tabColor = TEAL
    write_sheet_banner(
        ws,
        "LMDI Price vs Volume Decomposition — Sector Summary (TTM)",
        f"Exact attribution: Price (pp) + Volume (pp) = YoY (%) | Max identity error across detail rows: {max_err:.2e} pp",
        14,
    )

    view = df.copy()
    view["yoy_formula_pct"] = 0.0
    view["identity_check_pp"] = 0.0

    headers = {
        "commodity_scope": "Sector Scope",
        "ttm_start": "TTM Start",
        "ttm_end": "TTM End",
        "n_commodities": "# Commodities",
        "n_obs": "# Obs",
        "ttm_value_usd_mn": "TTM Value\n(US$ Mn)",
        "ttm_prev_usd_mn": "Prior TTM\n(US$ Mn)",
        "ttm_yoy_pct": "YoY Growth\n(%)",
        "weighted_price_pp": "Price Contrib.\n(pp)",
        "weighted_volume_pp": "Volume Contrib.\n(pp)",
        "pct_obs_price_driven": "Price-Driven\nObs (%)",
        "pct_obs_volume_driven": "Volume-Driven\nObs (%)",
        "yoy_formula_pct": "YoY Check\n(Formula)",
        "identity_check_pp": "LMDI Err\n(pp)",
    }
    formats = {
        "ttm_start": "yyyy-mm-dd",
        "ttm_end": "yyyy-mm-dd",
        "n_commodities": "#,##0",
        "n_obs": "#,##0",
        "ttm_value_usd_mn": "#,##0.0",
        "ttm_prev_usd_mn": "#,##0.0",
        "ttm_yoy_pct": "+0.00;-0.00;0.00",
        "weighted_price_pp": "+0.00;-0.00;0.00",
        "weighted_volume_pp": "+0.00;-0.00;0.00",
        "pct_obs_price_driven": "0.0",
        "pct_obs_volume_driven": "0.0",
        "yoy_formula_pct": "+0.00%;-0.00%;0.00%",
        "identity_check_pp": "0.00E+00",
    }
    formula_cols = {
        "yoy_formula_pct": lambda r, c: f"=({c['ttm_value_usd_mn']}{r}-{c['ttm_prev_usd_mn']}{r})/{c['ttm_prev_usd_mn']}{r}",
        "identity_check_pp": lambda r, c: f"=({c['weighted_price_pp']}{r}+{c['weighted_volume_pp']}{r})-{c['ttm_yoy_pct']}{r}",
    }

    hdr_r, last_r, col_map = write_table(
        ws, view, start_row=4, headers=headers, formats=formats, formula_cols=formula_cols
    )

    chart = BarChart()
    chart.type = "col"
    chart.grouping = "clustered"
    chart.title = "TTM Sector YoY Growth: Price vs Volume Contribution (pp)"
    chart.y_axis.title = "Percentage Points (pp)"
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.legend.position = "b"
    chart.width = 20
    chart.height = 10.5

    data_ref = Reference(ws, min_col=9, max_col=10, min_row=hdr_r, max_row=last_r)
    cat_ref = Reference(ws, min_col=1, min_row=hdr_r + 1, max_row=last_r)
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cat_ref)
    chart.series[0].graphicalProperties.solidFill = NAVY
    chart.series[1].graphicalProperties.solidFill = "5B9BD5"
    ws.add_chart(chart, f"A{last_r + 3}")

    ws.cell(
        row=last_r + 23,
        column=1,
        value="Catatan: Kontribusi Price dan Volume ditimbang berdasarkan nilai ekspor tahun sebelumnya (prev_year_value_usd_mn). Selisih LMDI_Err berasal dari pembulatan 2 desimal pada ringkasan CSV; error eksak detail <= 7.28e-12 pp.",
    ).font = FONT_MUTED
    setup_print(ws, landscape=True, fit_height=1)
    return hdr_r, last_r, col_map


def build_pv_detail_sheet(wb: Workbook, df: pd.DataFrame) -> None:
    ws = wb.create_sheet("PV_Decomposition")
    ws.sheet_properties.tabColor = SLATE
    write_sheet_banner(
        ws,
        "LMDI Price vs Volume Decomposition — Commodity Detail",
        "Observasi komoditas–bulan dengan pasangan nilai & berat bersih valid (match_status = 'matched')",
        len(df.columns),
    )

    headers = {
        "period_date": "Period",
        "commodity_scope": "Sector",
        "commodity_key": "Commodity Key",
        "commodity_name_clean": "Commodity Name",
        "value_usd_mn": "Value (US$ Mn)",
        "weight_k_ton": "Weight (kTon)",
        "unit_value_usd_per_ton": "Unit Value ($/Ton)",
        "prev_year_value_usd_mn": "Prev Yr Value ($Mn)",
        "prev_year_weight_k_ton": "Prev Yr Weight (kT)",
        "prev_year_uv_usd_per_ton": "Prev Yr UV ($/Ton)",
        "ln_value_yoy": "Δln(V)",
        "ln_uv_yoy": "Δln(UV)",
        "ln_weight_yoy": "Δln(Q)",
        "value_yoy_pct": "YoY Value (%)",
        "price_contrib_pp": "Price Contrib (pp)",
        "volume_contrib_pp": "Volume Contrib (pp)",
        "lmdi_check_err": "LMDI Err (pp)",
        "price_dominance_share": "Price Dom. Share",
        "driver_label": "Primary Driver",
    }
    formats = {
        "period_date": "yyyy-mm-dd",
        "value_usd_mn": "#,##0.00",
        "weight_k_ton": "#,##0.00",
        "unit_value_usd_per_ton": "#,##0.0",
        "prev_year_value_usd_mn": "#,##0.00",
        "prev_year_weight_k_ton": "#,##0.00",
        "prev_year_uv_usd_per_ton": "#,##0.0",
        "ln_value_yoy": "0.0000",
        "ln_uv_yoy": "0.0000",
        "ln_weight_yoy": "0.0000",
        "value_yoy_pct": "+0.00;-0.00;0.00",
        "price_contrib_pp": "+0.00;-0.00;0.00",
        "volume_contrib_pp": "+0.00;-0.00;0.00",
        "lmdi_check_err": "0.00E+00",
        "price_dominance_share": "0.0%",
    }
    widths = {
        "commodity_name_clean": 34,
        "driver_label": 20,
        "commodity_key": 16,
    }
    hdr_r, last_r, col_map = write_table(
        ws, df, start_row=4, headers=headers, formats=formats, widths=widths
    )
    ws.conditional_formatting.add(
        f"{col_map['value_yoy_pct']}{hdr_r + 1}:{col_map['value_yoy_pct']}{last_r}",
        ColorScaleRule(
            start_type="num", start_value=-50, start_color=RED_BG,
            mid_type="num", mid_value=0, mid_color=WHITE,
            end_type="num", end_value=50, end_color=GREEN_BG,
        ),
    )
    setup_print(ws, landscape=True, fit_height=0)


def build_shock_alerts_sheet(
    wb: Workbook,
    df: pd.DataFrame,
    meta: dict[str, Any],
    include_all: bool,
) -> tuple[int, int, dict[str, str]]:
    ws = wb.create_sheet("Shock_Alerts")
    ws.sheet_properties.tabColor = "334E68"

    if include_all:
        view = df.copy()
        sub_txt = f"Menampilkan seluruh {len(view):,} baris evaluasi STL (seasonal=13, robust=True)"
    else:
        view = df[df["shock_tier"].isin(["Extreme Shock", "Moderate Shock"])].copy()
        sub_txt = (
            f"Menampilkan {len(view):,} alert actionable (Extreme + Moderate) dari {meta['total_rows']:,} baris / "
            f"{meta['total_series_evaluated']} seri (shock rate {meta['total_shock_rate_pct']}%)"
        )

    view = view.assign(_abs_z=view["robust_z"].abs()).sort_values("_abs_z", ascending=False).drop(columns=["_abs_z"])
    cols_order = [
        "period_date",
        "series_type",
        "commodity_scope",
        "entity_name",
        "actual_value",
        "expected_baseline",
        "impact_vs_baseline",
        "impact_pct_vs_baseline",
        "robust_z",
        "sigma_used",
        "resid_log",
        "is_observed",
        "is_material",
        "shock_tier",
        "shock_direction",
    ]
    view = view[[c for c in cols_order if c in view.columns]]

    write_sheet_banner(ws, "Export Shock Radar — STL + Robust Z-Score Alerts", sub_txt, len(view.columns))

    info_row = 3
    ws.row_dimensions[info_row].height = 18
    style_merged_box(ws, info_row, 1, info_row, len(view.columns), fill=FILL_ICE)
    ws.cell(
        row=info_row,
        column=1,
        value=(
            f"Dual-Gate Threshold: Moderate |Z| >= 2.5 | Extreme |Z| >= 3.5 | "
            f"Total Evaluated: {meta['total_series_evaluated']} seri | Extreme Material: {meta['extreme_shocks_material']}"
        ),
    ).font = Font(name="Calibri", size=9, bold=True, color=STEEL)

    headers = {
        "period_date": "Period",
        "series_type": "Series Type",
        "commodity_scope": "Scope",
        "entity_name": "Entity / Commodity",
        "actual_value": "Actual",
        "expected_baseline": "Expected\nBaseline",
        "impact_vs_baseline": "Impact\n(Abs)",
        "impact_pct_vs_baseline": "Impact\n(%)",
        "robust_z": "Robust\nZ-Score",
        "sigma_used": "Sigma\n(Log)",
        "resid_log": "Resid\n(Log)",
        "is_observed": "Observed?",
        "is_material": "Material?",
        "shock_tier": "Shock Tier",
        "shock_direction": "Direction",
    }
    formats = {
        "period_date": "yyyy-mm-dd",
        "actual_value": "#,##0.00",
        "expected_baseline": "#,##0.00",
        "impact_vs_baseline": "+#,##0.00;-#,##0.00;0.00",
        "impact_pct_vs_baseline": "+#,##0.0;-#,##0.0;0.0",
        "robust_z": "+0.00;-0.00;0.00",
        "sigma_used": "0.000",
        "resid_log": "+0.000;-0.000;0.000",
    }
    widths = {
        "series_type": 24,
        "entity_name": 34,
        "shock_tier": 16,
        "shock_direction": 12,
    }
    hdr_r, last_r, col_map = write_table(
        ws, view, start_row=5, headers=headers, formats=formats, widths=widths
    )
    add_shock_cf(ws, f"{col_map['shock_tier']}{hdr_r + 1}:{col_map['shock_tier']}{last_r}")
    ws.conditional_formatting.add(
        f"{col_map['shock_direction']}{hdr_r + 1}:{col_map['shock_direction']}{last_r}",
        CellIsRule(operator="equal", formula=['"Downside"'], font=Font(color=RED_FG, bold=True)),
    )
    ws.conditional_formatting.add(
        f"{col_map['shock_direction']}{hdr_r + 1}:{col_map['shock_direction']}{last_r}",
        CellIsRule(operator="equal", formula=['"Upside"'], font=Font(color=GREEN_FG, bold=True)),
    )
    setup_print(ws, landscape=True, fit_height=0)
    return hdr_r, last_r, col_map


def build_partner_baseline_sheet(wb: Workbook, df: pd.DataFrame) -> tuple[int, int, dict[str, str]]:
    ws = wb.create_sheet("Partner_TTM_Baseline")
    ws.sheet_properties.tabColor = "4E6E81"
    view = df.sort_values(["commodity_scope", "ttm_usd_mn"], ascending=[True, False]).copy()
    view["share_formula_pct"] = 0.0
    cols_order = [
        "commodity_scope",
        "partner_name_clean",
        "region_group",
        "partner_granularity",
        "is_residual_other",
        "ttm_usd_mn",
        "scope_total_usd_mn",
        "share_of_total_pct",
        "share_formula_pct",
        "ttm_window",
    ]
    view = view[[c for c in cols_order if c in view.columns]]
    write_sheet_banner(
        ws,
        "Partner Country Export Baseline (Trailing 12 Months)",
        "Baseline nilai ekspor TTM per negara/kawasan untuk total, nonmigas, dan migas (basis simulasi syok)",
        len(view.columns),
    )

    headers = {
        "commodity_scope": "Scope",
        "partner_name_clean": "Partner / Entity",
        "region_group": "Region Group",
        "partner_granularity": "Granularity",
        "is_residual_other": "Residual?",
        "ttm_usd_mn": "TTM Export\n(US$ Mn)",
        "scope_total_usd_mn": "Scope Total\n(US$ Mn)",
        "share_of_total_pct": "Share CSV\n(%)",
        "share_formula_pct": "Share Check\n(Formula)",
        "ttm_window": "TTM Window",
    }
    formats = {
        "ttm_usd_mn": "#,##0.00",
        "scope_total_usd_mn": "#,##0.00",
        "share_of_total_pct": "0.00",
        "share_formula_pct": "0.00%",
    }
    widths = {
        "partner_name_clean": 24,
        "region_group": 19,
        "partner_granularity": 20,
        "ttm_usd_mn": 15,
        "scope_total_usd_mn": 15,
        "ttm_window": 17,
    }
    formula_cols = {
        "share_formula_pct": lambda r, c: f"={c['ttm_usd_mn']}{r}/{c['scope_total_usd_mn']}{r}",
    }
    hdr_r, last_r, col_map = write_table(
        ws, view, start_row=4, headers=headers, formats=formats, widths=widths, formula_cols=formula_cols
    )

    # Top 10 Sovereign Export Partners helper + chart (Cols L:M)
    top10 = (
        view[(view["commodity_scope"] == "total") & (view["partner_granularity"] == "country")]
        .sort_values("ttm_usd_mn", ascending=False)
        .head(10)
    )
    hlp_r = 22
    ws.cell(row=hlp_r - 1, column=12, value="Top 10 Sovereign Export Partners (Total TTM, US$ Mn)").font = FONT_BODY_BOLD
    for idx, label in enumerate(("Country", "TTM Export (US$ Mn)")):
        c = ws.cell(row=hlp_r, column=12 + idx, value=label)
        c.font = FONT_TBL_HDR
        c.fill = FILL_STEEL
        c.alignment = ALIGN_CENTER
        c.border = HEADER_BORDER
    ws.column_dimensions["L"].width = 20
    ws.column_dimensions["M"].width = 18

    for i, rec in enumerate(top10.to_dict(orient="records"), start=1):
        rr = hlp_r + i
        c_nm = ws.cell(row=rr, column=12, value=rec["partner_name_clean"])
        c_nm.font = FONT_BODY
        c_nm.border = CELL_BORDER
        c_val = ws.cell(
            row=rr,
            column=13,
            value=(
                f"=SUMIFS(${col_map['ttm_usd_mn']}${hdr_r + 1}:${col_map['ttm_usd_mn']}${last_r},"
                f"${col_map['commodity_scope']}${hdr_r + 1}:${col_map['commodity_scope']}${last_r},\"total\","
                f"${col_map['partner_name_clean']}${hdr_r + 1}:${col_map['partner_name_clean']}${last_r},L{rr})"
            ),
        )
        c_val.number_format = "#,##0.0"
        c_val.font = FONT_BODY
        c_val.border = CELL_BORDER
        c_val.alignment = ALIGN_RIGHT

    chart = BarChart()
    chart.type = "bar"
    chart.title = "Top 10 Export Partners (Total TTM, US$ Mn)"
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    chart.legend = None
    chart.width = 18
    chart.height = 9.5
    data_ref = Reference(ws, min_col=13, min_row=hlp_r, max_row=hlp_r + len(top10))
    cat_ref = Reference(ws, min_col=12, min_row=hlp_r + 1, max_row=hlp_r + len(top10))
    chart.add_data(data_ref, titles_from_data=True)
    chart.set_categories(cat_ref)
    chart.series[0].graphicalProperties.solidFill = STEEL
    ws.add_chart(chart, "L4")

    setup_print(ws, landscape=True, fit_height=0)
    return hdr_r, last_r, col_map


def build_shock_sim_sheet(wb: Workbook, df: pd.DataFrame) -> tuple[int, int, dict[str, str]]:
    ws = wb.create_sheet("Shock_Simulation")
    ws.sheet_properties.tabColor = "274472"
    view = df.sort_values(["commodity_scope", "export_loss_usd_mn"], ascending=[True, True]).copy()
    write_sheet_banner(
        ws,
        "Partner & Regional Demand Shock Stress Test (TTM)",
        "Simulasi statis penurunan ekspor -10%/-20%/-30% (negara tunggal Top-10) dan kontagion kawasan beserta dampak HHI",
        len(view.columns),
    )

    headers = {
        "ttm_window": "TTM Window",
        "commodity_scope": "Scope",
        "scenario_type": "Scenario Type",
        "scenario_name": "Scenario Name",
        "target_entity": "Target Entity",
        "shock_pct": "Shock\n(%)",
        "baseline_exposed_usd_mn": "Exposed Value\n(US$ Mn)",
        "baseline_scope_total_usd_mn": "Baseline Total\n(US$ Mn)",
        "export_loss_usd_mn": "Export Loss\n(US$ Mn)",
        "export_impact_pct": "Impact on Total\n(Formula)",
        "baseline_hhi_excl": "Baseline HHI\n(excl. Other)",
        "post_shock_hhi_excl": "Post-Shock HHI\n(excl. Other)",
        "hhi_delta": "Δ HHI\n(Formula)",
    }
    formats = {
        "shock_pct": "0.0",
        "baseline_exposed_usd_mn": "#,##0.0",
        "baseline_scope_total_usd_mn": "#,##0.0",
        "export_loss_usd_mn": "+#,##0.0;-#,##0.0;0.0",
        "export_impact_pct": "+0.00%;-0.00%;0.00%",
        "baseline_hhi_excl": "#,##0.0",
        "post_shock_hhi_excl": "#,##0.0",
        "hhi_delta": "+#,##0.0;-#,##0.0;0.0",
    }
    widths = {
        "scenario_type": 19,
        "scenario_name": 24,
        "target_entity": 19,
        "export_loss_usd_mn": 15,
        "baseline_exposed_usd_mn": 15,
        "baseline_scope_total_usd_mn": 15,
    }
    formula_cols = {
        "export_impact_pct": lambda r, c: f"={c['export_loss_usd_mn']}{r}/{c['baseline_scope_total_usd_mn']}{r}",
        "hhi_delta": lambda r, c: f"={c['post_shock_hhi_excl']}{r}-{c['baseline_hhi_excl']}{r}",
    }

    hdr_r, last_r, col_map = write_table(
        ws, view, start_row=4, headers=headers, formats=formats, widths=widths, formula_cols=formula_cols
    )
    ws.conditional_formatting.add(
        f"{col_map['export_loss_usd_mn']}{hdr_r + 1}:{col_map['export_loss_usd_mn']}{last_r}",
        ColorScaleRule(start_type="min", start_color=RED_BG, mid_type="percentile", mid_value=50, mid_color=AMBER_BG, end_type="max", end_color=WHITE),
    )
    ws.conditional_formatting.add(
        f"{col_map['hhi_delta']}{hdr_r + 1}:{col_map['hhi_delta']}{last_r}",
        ColorScaleRule(start_type="min", start_color=GREEN_BG, mid_type="num", mid_value=0, mid_color=WHITE, end_type="max", end_color=RED_BG),
    )
    setup_print(ws, landscape=True, fit_height=0)
    return hdr_r, last_r, col_map


def build_methodology_sheet(wb: Workbook, meta: dict[str, Any]) -> None:
    ws = wb.create_sheet("Methodology_Notes")
    ws.sheet_properties.tabColor = "5C6F82"
    ws.views.sheetView[0].showGridLines = False
    write_sheet_banner(
        ws,
        "Methodology, Pipeline Architecture & Data Limitations",
        "Dokumentasi teknis id-trade-shock-radar untuk transparansi analitik dan audit portofolio",
        4,
    )

    diag = meta.get("diagnostics", {})
    rows = [
        ("Arsitektur Pipeline", "Sumber Data", "BPS Web API (domain nasional 0000), diekstrak ke Parquet Bronze, dimodelkan di DuckDB via dbt (17 models, 34 data tests, CI PASS=51)."),
        ("Arsitektur Pipeline", "Tabel Inti BPS", "Partner trade (2380, 2382, 2389, 2390), Commodity P/V (2310–2311 dkk.), HS2 Unit Value Index (2538, 2023=100), Logistics/Port/Province (2341, 2343, 2346, 2347, 2365, 2366), Benchmark rekonsiliasi (2409)."),
        ("Metodologi", "Dekomposisi LMDI", "Identitas Δln(V) = Δln(UV) + Δln(Q); faktor LMDI = (exp(ΔlnV) − 1) / ΔlnV. Error maksimum detail = " + f"{meta['pv_max_lmdi_err_pp']:.2e} pp."),
        ("Metodologi", "Konsentrasi HHI", "Σ(share_i²) berbasis pangsa 0–100 pada entitas non-residual (excl. 'Lainnya'). Ambang DOJ/FTC: <1.500 Diversified, 1.500–2.500 Moderate, >2.500 High Concentration. Effective N = 10.000 / HHI."),
        ("Metodologi", "Export Shock Radar", "Transformasi log1p (atau log untuk indeks HS2) -> STL(period=12, seasonal=13, robust=True) -> Robust Z-score berbasis MAD dengan sigma floor. Dual-gate materiality: |Z| >= 2.5 (Moderate) / >= 3.5 (Extreme) + dampak abs & % minimum."),
        ("Metodologi", "Partner Stress Test", "Berbasis Trailing 12 Months (TTM) guna menghindari bias musiman/tahun kalender parsial. Menguji -10%/-20%/-30% pada Top-10 negara berdaulat serta 5 skenario kontagion kawasan."),
        ("Diagnostik STL", "Partner Export", str(diag.get("partner", {}))),
        ("Diagnostik STL", "Commodity Export", str(diag.get("commodity", {}))),
        ("Diagnostik STL", "HS2 Unit Value Index", str(diag.get("hs2_uv", {}))),
        ("Keterbatasan Data", "Residual 'Lainnya' Pelabuhan", "Pada 'port | import | migas', porsi 'Lainnya' mencapai ~42,8%, sehingga entitas terbesar tampil sebagai 'Lainnya (JAWA)'."),
        ("Keterbatasan Data", "Weight-Only Anomaly", "1 baris pada fct_commodity_pv_monthly (Bijih Tembaga, 2025-01) hanya memuat berat 0.0 tanpa nilai US$ dari BPS dan dikecualikan dari LMDI."),
        ("Keterbatasan Data", "Noise Pembulatan Residual", "2 baris 'c. Lainnya' di var_id=2343 (Kalimantan, Feb & Agu 2022) bernilai -0.1 Ribu US$ (-0.0001 Juta US$) dari payload BPS; dijepit ke 0 khusus bobot pangsa HHI."),
        ("Keterbatasan Data", "Distribusi Fat-Tailed STL", f"Total shock rate {meta['total_shock_rate_pct']}% dengan Extreme ({meta['extreme_shocks_all']}) > Moderate ({meta['moderate_shocks']}) mencerminkan distribusi perdagangan bulanan berekor tebal."),
        ("Keterbatasan Data", "Agregat Benua Afrika", "Baris 'Afrika' di tabel negara BPS merupakan agregat benua, sehingga sengaja dikecualikan dari simulasi syok negara tunggal agar tidak bias."),
    ]

    col_hdrs = [("Kategori", 22), ("Aspek", 26), ("Detail Teknis / Catatan", 92), ("Versi / Status", 18)]
    ws.row_dimensions[4].height = 24
    for idx, (label, width) in enumerate(col_hdrs, start=1):
        c = ws.cell(row=4, column=idx, value=label)
        c.font = FONT_TBL_HDR
        c.fill = FILL_NAVY
        c.alignment = ALIGN_CENTER
        c.border = HEADER_BORDER
        ws.column_dimensions[get_column_letter(idx)].width = width

    for i, (cat, aspect, detail) in enumerate(rows, start=1):
        r = 4 + i
        fill = FILL_ZEBRA if i % 2 == 0 else FILL_WHITE
        ws.row_dimensions[r].height = 30
        c1 = ws.cell(row=r, column=1, value=cat)
        c2 = ws.cell(row=r, column=2, value=aspect)
        c3 = ws.cell(row=r, column=3, value=detail)
        c4 = ws.cell(row=r, column=4, value="Verified")
        for c, align, fnt in (
            (c1, ALIGN_LEFT, FONT_BODY_BOLD),
            (c2, ALIGN_LEFT, FONT_BODY_BOLD),
            (c3, ALIGN_LEFT_WRAP, FONT_BODY),
            (c4, ALIGN_CENTER, Font(name="Calibri", size=9, bold=True, color=GREEN_FG)),
        ):
            c.fill = fill
            c.border = CELL_BORDER
            c.alignment = align
            c.font = fnt

    ws.cell(
        row=len(rows) + 6,
        column=1,
        value=f"Generated automatically by src/build_excel_workbook.py at {datetime.now(UTC):%Y-%m-%d %H:%M UTC}",
    ).font = FONT_MUTED
    setup_print(ws, landscape=True, fit_height=1)


def build_executive_summary(
    wb: Workbook,
    dfs: dict[str, pd.DataFrame],
    meta: dict[str, Any],
    refs: dict[str, tuple[int, int, dict[str, str]]],
) -> None:
    ws = wb.active
    ws.title = "Executive_Summary"
    ws.sheet_properties.tabColor = NAVY
    ws.views.sheetView[0].showGridLines = False

    # Layout columns A (margin) + B..M (12 balanced columns)
    ws.column_dimensions["A"].width = 2.5
    for c_idx in range(2, 14):
        ws.column_dimensions[get_column_letter(c_idx)].width = 14.5

    ws.row_dimensions[1].height = 8
    ws.row_dimensions[2].height = 34
    ws.row_dimensions[3].height = 20
    ws.row_dimensions[4].height = 10

    style_merged_box(ws, 2, 2, 2, 13, fill=FILL_NAVY)
    t_cell = ws.cell(row=2, column=2, value="INDONESIA TRADE CONCENTRATION & EXPORT SHOCK RADAR")
    t_cell.font = FONT_TITLE
    t_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)

    ttm_win = str(meta.get("pv_ttm_window", "2025-10..2026-09"))
    style_merged_box(ws, 3, 2, 3, 13, fill=FILL_STEEL)
    s_cell = ws.cell(
        row=3,
        column=2,
        value=(
            f"Executive Workbook  |  TTM Window: {ttm_win}  |  Source: BPS Web API -> DuckDB/dbt (PASS=51)  |  "
            f"LMDI Max Err: {meta['pv_max_lmdi_err_pp']:.2e} pp"
        ),
    )
    s_cell.font = FONT_SUBTITLE
    s_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)

    # Dynamic formula helpers referencing detail sheets
    hhi_hdr, hhi_last, hhi_c = refs["HHI_Summary"]
    pv_hdr, pv_last, pv_c = refs["PV_Sector_Summary"]
    pt_hdr, pt_last, pt_c = refs["Partner_TTM_Baseline"]
    sim_hdr, sim_last, sim_c = refs["Shock_Simulation"]
    shk_hdr, shk_last, shk_c = refs["Shock_Alerts"]

    sim_total_20 = (
        dfs["partner_shock_simulation"]
        .query("commodity_scope == 'total' and scenario_type == 'single_country' and shock_pct == -20.0")
        .sort_values("export_loss_usd_mn")
    )
    worst_country_row = sim_total_20.iloc[0]
    worst_country_name = str(worst_country_row["scenario_name"])

    # 6 KPI Cards across B5:M7 (each 2 columns wide)
    ws.row_dimensions[5].height = 17
    ws.row_dimensions[6].height = 28
    ws.row_dimensions[7].height = 15
    ws.row_dimensions[8].height = 11

    kpis = [
        (
            "TOTAL EXPORT (TTM)",
            (
                f"=SUMIFS('Partner_TTM_Baseline'!${pt_c['ttm_usd_mn']}${pt_hdr + 1}:${pt_c['ttm_usd_mn']}${pt_last},"
                f"'Partner_TTM_Baseline'!${pt_c['commodity_scope']}${pt_hdr + 1}:${pt_c['commodity_scope']}${pt_last},\"total\")"
            ),
            "#,##0\" Mn\"",
            f"US$ Mn ({ttm_win})",
        ),
        (
            "EXPORT NONMIGAS HHI",
            (
                f"=SUMIFS('HHI_Summary'!${hhi_c['ttm_avg_hhi_excl']}${hhi_hdr + 1}:${hhi_c['ttm_avg_hhi_excl']}${hhi_last},"
                f"'HHI_Summary'!${hhi_c['dimension_type']}${hhi_hdr + 1}:${hhi_c['dimension_type']}${hhi_last},\"partner_country\","
                f"'HHI_Summary'!${hhi_c['flow']}${hhi_hdr + 1}:${hhi_c['flow']}${hhi_last},\"export\","
                f"'HHI_Summary'!${hhi_c['commodity_scope']}${hhi_hdr + 1}:${hhi_c['commodity_scope']}${hhi_last},\"nonmigas\")"
            ),
            "#,##0.0",
            "Partner | Moderate Risk",
        ),
        (
            "EXPORT MIGAS HHI",
            (
                f"=SUMIFS('HHI_Summary'!${hhi_c['ttm_avg_hhi_excl']}${hhi_hdr + 1}:${hhi_c['ttm_avg_hhi_excl']}${hhi_last},"
                f"'HHI_Summary'!${hhi_c['dimension_type']}${hhi_hdr + 1}:${hhi_c['dimension_type']}${hhi_last},\"partner_country\","
                f"'HHI_Summary'!${hhi_c['flow']}${hhi_hdr + 1}:${hhi_c['flow']}${hhi_last},\"export\","
                f"'HHI_Summary'!${hhi_c['commodity_scope']}${hhi_hdr + 1}:${hhi_c['commodity_scope']}${hhi_last},\"migas\")"
            ),
            "#,##0.0",
            "High Conc. (Singapura)",
        ),
        (
            "INDUSTRY YOY (TTM)",
            (
                f"=SUMIFS('PV_Sector_Summary'!${pv_c['ttm_yoy_pct']}${pv_hdr + 1}:${pv_c['ttm_yoy_pct']}${pv_last},"
                f"'PV_Sector_Summary'!${pv_c['commodity_scope']}${pv_hdr + 1}:${pv_c['commodity_scope']}${pv_last},\"industry\")/100"
            ),
            "+0.00%;-0.00%;0.00%",
            "Volume-driven (+8.30 pp)",
        ),
        (
            f"TOP -20%: {worst_country_row['target_entity'].upper()}",
            (
                f"=SUMIFS('Shock_Simulation'!${sim_c['export_loss_usd_mn']}${sim_hdr + 1}:${sim_c['export_loss_usd_mn']}${sim_last},"
                f"'Shock_Simulation'!${sim_c['commodity_scope']}${sim_hdr + 1}:${sim_c['commodity_scope']}${sim_last},\"total\","
                f"'Shock_Simulation'!${sim_c['scenario_name']}${sim_hdr + 1}:${sim_c['scenario_name']}${sim_last},\"{worst_country_name}\")"
            ),
            "+#,##0\" Mn\";-#,##0\" Mn\";0",
            f"Single-country shock ({worst_country_row['export_impact_pct']:.2f}%)",
        ),
        (
            "EXTREME SHOCK ALERTS",
            (
                f"=COUNTIFS('Shock_Alerts'!${shk_c['shock_tier']}${shk_hdr + 1}:${shk_c['shock_tier']}${shk_last},\"Extreme Shock\","
                f"'Shock_Alerts'!${shk_c['is_material']}${shk_hdr + 1}:${shk_c['is_material']}${shk_last},TRUE)"
            ),
            "#,##0",
            f"Material dari {meta['total_series_evaluated']} seri",
        ),
    ]

    for idx, (lbl, formula, num_fmt, sub) in enumerate(kpis):
        c_start = 2 + idx * 2
        c_end = c_start + 1
        card_border = Border(left=MED_NAVY_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
        style_merged_box(ws, 5, c_start, 5, c_end, fill=FILL_ICE, border=Border(left=MED_NAVY_SIDE, right=THIN_SIDE, top=THIN_SIDE))
        style_merged_box(ws, 6, c_start, 6, c_end, fill=FILL_ICE, border=Border(left=MED_NAVY_SIDE, right=THIN_SIDE))
        style_merged_box(ws, 7, c_start, 7, c_end, fill=FILL_ICE, border=Border(left=MED_NAVY_SIDE, right=THIN_SIDE, bottom=THIN_SIDE))
        _ = card_border

        cl = ws.cell(row=5, column=c_start, value=lbl)
        cl.font = FONT_KPI_LBL
        cl.alignment = Alignment(horizontal="center", vertical="bottom")

        cv = ws.cell(row=6, column=c_start, value=formula)
        cv.font = FONT_KPI_VAL
        cv.number_format = num_fmt
        cv.alignment = Alignment(horizontal="center", vertical="center")

        cs = ws.cell(row=7, column=c_start, value=sub)
        cs.font = FONT_KPI_SUB
        cs.alignment = Alignment(horizontal="center", vertical="top")

    # Section A (Left: B9:G13) — LMDI Sector Snapshot
    style_merged_box(ws, 9, 2, 9, 7, fill=FILL_STEEL)
    sh_a = ws.cell(row=9, column=2, value="  1. LMDI Price vs Volume Decomposition Snapshot (TTM)")
    sh_a.font = FONT_SEC_HDR
    sh_a.alignment = ALIGN_LEFT
    ws.row_dimensions[9].height = 22

    lmdi_hdrs = ["Sector", "TTM Value ($Mn)", "YoY (%)", "Price (pp)", "Volume (pp)", "Check Err"]
    ws.row_dimensions[10].height = 22
    for i, h in enumerate(lmdi_hdrs):
        c = ws.cell(row=10, column=2 + i, value=h)
        c.font = FONT_TBL_HDR
        c.fill = FILL_NAVY
        c.alignment = ALIGN_CENTER
        c.border = HEADER_BORDER

    for r_idx, sector in enumerate(("industry", "mining", "agriculture"), start=11):
        ws.row_dimensions[r_idx].height = 20
        fill = FILL_ZEBRA if r_idx % 2 == 0 else FILL_WHITE
        c_sec = ws.cell(row=r_idx, column=2, value=sector.capitalize())
        c_val = ws.cell(row=r_idx, column=3, value=f"=SUMIFS('PV_Sector_Summary'!${pv_c['ttm_value_usd_mn']}${pv_hdr + 1}:${pv_c['ttm_value_usd_mn']}${pv_last},'PV_Sector_Summary'!${pv_c['commodity_scope']}${pv_hdr + 1}:${pv_c['commodity_scope']}${pv_last},\"{sector}\")")
        c_yoy = ws.cell(row=r_idx, column=4, value=f"=SUMIFS('PV_Sector_Summary'!${pv_c['ttm_yoy_pct']}${pv_hdr + 1}:${pv_c['ttm_yoy_pct']}${pv_last},'PV_Sector_Summary'!${pv_c['commodity_scope']}${pv_hdr + 1}:${pv_c['commodity_scope']}${pv_last},\"{sector}\")")
        c_prc = ws.cell(row=r_idx, column=5, value=f"=SUMIFS('PV_Sector_Summary'!${pv_c['weighted_price_pp']}${pv_hdr + 1}:${pv_c['weighted_price_pp']}${pv_last},'PV_Sector_Summary'!${pv_c['commodity_scope']}${pv_hdr + 1}:${pv_c['commodity_scope']}${pv_last},\"{sector}\")")
        c_vol = ws.cell(row=r_idx, column=6, value=f"=SUMIFS('PV_Sector_Summary'!${pv_c['weighted_volume_pp']}${pv_hdr + 1}:${pv_c['weighted_volume_pp']}${pv_last},'PV_Sector_Summary'!${pv_c['commodity_scope']}${pv_hdr + 1}:${pv_c['commodity_scope']}${pv_last},\"{sector}\")")
        c_err = ws.cell(row=r_idx, column=7, value=f"=(E{r_idx}+F{r_idx})-D{r_idx}")

        for cell, fmt, align, fnt in (
            (c_sec, "@", ALIGN_LEFT, FONT_BODY_BOLD),
            (c_val, "#,##0.0", ALIGN_RIGHT, FONT_BODY),
            (c_yoy, "+0.00;-0.00;0.00", ALIGN_RIGHT, FONT_BODY_BOLD),
            (c_prc, "+0.00;-0.00;0.00", ALIGN_RIGHT, FONT_BODY),
            (c_vol, "+0.00;-0.00;0.00", ALIGN_RIGHT, FONT_BODY),
            (c_err, "0.00E+00", ALIGN_RIGHT, FONT_MUTED),
        ):
            cell.fill = fill
            cell.border = CELL_BORDER
            cell.number_format = fmt
            cell.alignment = align
            cell.font = fnt

    # Section B (Right: H9:M13) — Top 3 Concentration Risks
    style_merged_box(ws, 9, 8, 9, 13, fill=FILL_STEEL)
    sh_b = ws.cell(row=9, column=8, value="  2. Highest Concentration Risks (TTM HHI ex-Other)")
    sh_b.font = FONT_SEC_HDR
    sh_b.alignment = ALIGN_LEFT

    hhi_top_hdrs = ["Dimension | Flow | Scope", "TTM HHI", "Δ HHI", "Top-1", "Top-1 %", "Risk Tier"]
    for i, h in enumerate(hhi_top_hdrs):
        c = ws.cell(row=10, column=8 + i, value=h)
        c.font = FONT_TBL_HDR
        c.fill = FILL_NAVY
        c.alignment = ALIGN_CENTER
        c.border = HEADER_BORDER

    top_hhi = dfs["hhi_summary_latest"].sort_values("ttm_avg_hhi_excl", ascending=False).head(3)
    for r_idx, rec in enumerate(top_hhi.to_dict(orient="records"), start=11):
        fill = FILL_ZEBRA if r_idx % 2 == 0 else FILL_WHITE
        slc = f"{rec['dimension_type']} | {rec['flow']} | {rec['commodity_scope']}"
        c1 = ws.cell(row=r_idx, column=8, value=slc)
        c2 = ws.cell(row=r_idx, column=9, value=f"=SUMIFS('HHI_Summary'!${hhi_c['ttm_avg_hhi_excl']}${hhi_hdr + 1}:${hhi_c['ttm_avg_hhi_excl']}${hhi_last},'HHI_Summary'!${hhi_c['slice_label']}${hhi_hdr + 1}:${hhi_c['slice_label']}${hhi_last},H{r_idx})")
        c3 = ws.cell(row=r_idx, column=10, value=f"=SUMIFS('HHI_Summary'!${hhi_c['ttm_hhi_delta']}${hhi_hdr + 1}:${hhi_c['ttm_hhi_delta']}${hhi_last},'HHI_Summary'!${hhi_c['slice_label']}${hhi_hdr + 1}:${hhi_c['slice_label']}${hhi_last},H{r_idx})")
        c4 = ws.cell(row=r_idx, column=11, value=rec["latest_top1_entity"])
        c5 = ws.cell(row=r_idx, column=12, value=f"=SUMIFS('HHI_Summary'!${hhi_c['ttm_avg_top1_pct']}${hhi_hdr + 1}:${hhi_c['ttm_avg_top1_pct']}${hhi_last},'HHI_Summary'!${hhi_c['slice_label']}${hhi_hdr + 1}:${hhi_c['slice_label']}${hhi_last},H{r_idx})")
        c6 = ws.cell(row=r_idx, column=13, value=rec["latest_risk_tier"])

        for cell, fmt, align, fnt in (
            (c1, "@", ALIGN_LEFT, FONT_BODY),
            (c2, "#,##0.0", ALIGN_RIGHT, FONT_BODY_BOLD),
            (c3, "+#,##0.0;-#,##0.0;0.0", ALIGN_RIGHT, FONT_BODY),
            (c4, "@", ALIGN_LEFT, FONT_BODY),
            (c5, "0.0", ALIGN_RIGHT, FONT_BODY),
            (c6, "@", ALIGN_CENTER, FONT_BODY_BOLD),
        ):
            cell.fill = fill
            cell.border = CELL_BORDER
            cell.number_format = fmt
            cell.alignment = align
            cell.font = fnt

    add_tier_cf(ws, "M11:M13")
    ws.row_dimensions[14].height = 10

    # Section C (Full width B15:M22) — Key Stress Test Scenarios
    style_merged_box(ws, 15, 2, 15, 13, fill=FILL_STEEL)
    sh_c = ws.cell(row=15, column=2, value="  3. Key Export Stress-Test Scenarios (Total Export TTM — Static Shock Impact)")
    sh_c.font = FONT_SEC_HDR
    sh_c.alignment = ALIGN_LEFT
    ws.row_dimensions[15].height = 22

    # Merged columns cleanly so chart references single contiguous value column
    scen_headers = [
        (2, 4, "Scenario Name"),
        (5, 6, "Scenario Type"),
        (7, 8, "Exposed Value (US$ Mn)"),
        (9, 10, "Export Loss (US$ Mn)"),
        (11, 11, "Impact (%)"),
        (12, 13, "HHI Δ (excl. Other)"),
    ]
    ws.row_dimensions[16].height = 22
    for c_s, c_e, label in scen_headers:
        style_merged_box(ws, 16, c_s, 16, c_e, fill=FILL_NAVY, border=HEADER_BORDER)
        cell = ws.cell(row=16, column=c_s, value=label)
        cell.font = FONT_TBL_HDR
        cell.alignment = ALIGN_CENTER

    key_scenarios = [
        "US + Tiongkok (-15%)",
        "Tiongkok (-20%)",
        "Asia Non-ASEAN (-15%)",
        "Amerika Serikat (-20%)",
        "ASEAN (-10%)",
        "UNI EROPA (-15%)",
    ]
    sim_total = dfs["partner_shock_simulation"].query("commodity_scope == 'total'")
    existing_scens = [s for s in key_scenarios if s in set(sim_total["scenario_name"])]

    # Put clean unmerged chart data copy in rows 47..53 (hidden print area) for crisp chart binding
    for i, sc_name in enumerate(existing_scens, start=1):
        rr = 16 + i
        ws.row_dimensions[rr].height = 19
        fill = FILL_ZEBRA if i % 2 == 0 else FILL_WHITE
        sc_type = str(sim_total.loc[sim_total["scenario_name"] == sc_name, "scenario_type"].iloc[0])

        for c_s, c_e in ((2, 4), (5, 6), (7, 8), (9, 10), (11, 11), (12, 13)):
            if c_e > c_s:
                style_merged_box(ws, rr, c_s, rr, c_e, fill=fill, border=CELL_BORDER)
            else:
                cell = ws.cell(row=rr, column=c_s)
                cell.fill = fill
                cell.border = CELL_BORDER

        c_nm = ws.cell(row=rr, column=2, value=sc_name)
        c_nm.font = FONT_BODY_BOLD
        c_nm.alignment = ALIGN_LEFT

        c_tp = ws.cell(row=rr, column=5, value=sc_type.replace("_", " ").title())
        c_tp.font = FONT_BODY
        c_tp.alignment = ALIGN_CENTER

        c_ex = ws.cell(
            row=rr,
            column=7,
            value=(
                f"=SUMIFS('Shock_Simulation'!${sim_c['baseline_exposed_usd_mn']}${sim_hdr + 1}:${sim_c['baseline_exposed_usd_mn']}${sim_last},"
                f"'Shock_Simulation'!${sim_c['commodity_scope']}${sim_hdr + 1}:${sim_c['commodity_scope']}${sim_last},\"total\","
                f"'Shock_Simulation'!${sim_c['scenario_name']}${sim_hdr + 1}:${sim_c['scenario_name']}${sim_last},B{rr})"
            ),
        )
        c_ex.font = FONT_BODY
        c_ex.number_format = "#,##0.0"
        c_ex.alignment = ALIGN_RIGHT

        c_ls = ws.cell(
            row=rr,
            column=9,
            value=(
                f"=SUMIFS('Shock_Simulation'!${sim_c['export_loss_usd_mn']}${sim_hdr + 1}:${sim_c['export_loss_usd_mn']}${sim_last},"
                f"'Shock_Simulation'!${sim_c['commodity_scope']}${sim_hdr + 1}:${sim_c['commodity_scope']}${sim_last},\"total\","
                f"'Shock_Simulation'!${sim_c['scenario_name']}${sim_hdr + 1}:${sim_c['scenario_name']}${sim_last},B{rr})"
            ),
        )
        c_ls.font = Font(name="Calibri", size=10, bold=True, color=RED_FG)
        c_ls.number_format = "+#,##0.0;-#,##0.0;0.0"
        c_ls.alignment = ALIGN_RIGHT

        c_ip = ws.cell(
            row=rr,
            column=11,
            value=(
                f"=SUMIFS('Shock_Simulation'!${sim_c['export_impact_pct']}${sim_hdr + 1}:${sim_c['export_impact_pct']}${sim_last},"
                f"'Shock_Simulation'!${sim_c['commodity_scope']}${sim_hdr + 1}:${sim_c['commodity_scope']}${sim_last},\"total\","
                f"'Shock_Simulation'!${sim_c['scenario_name']}${sim_hdr + 1}:${sim_c['scenario_name']}${sim_last},B{rr})"
            ),
        )
        c_ip.font = FONT_BODY_BOLD
        c_ip.number_format = "+0.00%;-0.00%;0.00%"
        c_ip.alignment = ALIGN_RIGHT

        c_hd = ws.cell(
            row=rr,
            column=12,
            value=(
                f"=SUMIFS('Shock_Simulation'!${sim_c['hhi_delta']}${sim_hdr + 1}:${sim_c['hhi_delta']}${sim_last},"
                f"'Shock_Simulation'!${sim_c['commodity_scope']}${sim_hdr + 1}:${sim_c['commodity_scope']}${sim_last},\"total\","
                f"'Shock_Simulation'!${sim_c['scenario_name']}${sim_hdr + 1}:${sim_c['scenario_name']}${sim_last},B{rr})"
            ),
        )
        c_hd.font = FONT_BODY
        c_hd.number_format = "+#,##0.0;-#,##0.0;0.0"
        c_hd.alignment = ALIGN_RIGHT

    scen_last_r = 16 + len(existing_scens)
    ws.row_dimensions[scen_last_r + 1].height = 10

    # Chart 1 (Left, B24): LMDI Price vs Volume (references unmerged B10:F13 cleanly!)
    ch_lmdi = BarChart()
    ch_lmdi.type = "col"
    ch_lmdi.grouping = "clustered"
    ch_lmdi.title = "LMDI Decomposition: Price vs Volume (pp, TTM)"
    ch_lmdi.y_axis.title = "pp"
    ch_lmdi.x_axis.delete = False
    ch_lmdi.y_axis.delete = False
    ch_lmdi.legend.position = "b"
    ch_lmdi.width = 15.6
    ch_lmdi.height = 8.2

    lmdi_data = Reference(ws, min_col=5, max_col=6, min_row=10, max_row=13)
    lmdi_cats = Reference(ws, min_col=2, min_row=11, max_row=13)
    ch_lmdi.add_data(lmdi_data, titles_from_data=True)
    ch_lmdi.set_categories(lmdi_cats)
    ch_lmdi.series[0].graphicalProperties.solidFill = NAVY
    ch_lmdi.series[1].graphicalProperties.solidFill = "6BAED6"
    ws.add_chart(ch_lmdi, f"B{scen_last_r + 2}")

    # Clean unmerged helper block in rows 50..56 (outside print area) for Stress-Test Bar Chart
    hlp_start = 50
    ws.cell(row=hlp_start, column=2, value="Scenario").font = FONT_MUTED
    ws.cell(row=hlp_start, column=3, value="Loss (US$ Mn)").font = FONT_MUTED
    for i in range(1, len(existing_scens) + 1):
        ws.cell(row=hlp_start + i, column=2, value=f"=B{16 + i}").font = FONT_MUTED
        ws.cell(row=hlp_start + i, column=3, value=f"=I{16 + i}").font = FONT_MUTED
    ws.print_area = "A1:M43"

    ch_sim = BarChart()
    ch_sim.type = "bar"
    ch_sim.title = "Export Shock Loss by Scenario (US$ Mn)"
    ch_sim.x_axis.delete = False
    ch_sim.y_axis.delete = False
    ch_sim.x_axis.tickLblPos = "low"
    ch_sim.legend = None
    ch_sim.width = 15.6
    ch_sim.height = 8.2

    sim_data_ref = Reference(ws, min_col=3, min_row=hlp_start, max_row=hlp_start + len(existing_scens))
    sim_cats_ref = Reference(ws, min_col=2, min_row=hlp_start + 1, max_row=hlp_start + len(existing_scens))
    ch_sim.add_data(sim_data_ref, titles_from_data=True)
    ch_sim.set_categories(sim_cats_ref)
    ch_sim.series[0].graphicalProperties.solidFill = STEEL
    ws.add_chart(ch_sim, f"H{scen_last_r + 2}")

    # Executive Notes Footer (rows 40..42)
    style_merged_box(ws, 40, 2, 42, 13, fill=FILL_ICE, border=CELL_BORDER)
    note_cell = ws.cell(
        row=40,
        column=2,
        value=(
            "KEY TAKEAWAYS & DATA LIMITATIONS:\n"
            f"• Semua angka terhubung ke sheet detail via rumus Excel dinamis (SUMIFS/COUNTIFS) untuk auditabilitas penuh.\n"
            f"• Rekonsiliasi dbt: 17 model & 34 data tests PASS (Impor Nonmigas diff = 0.0000%). Catatan residual 'Lainnya (JAWA)' 42,8% pada port import migas "
            f"& sifat fat-tailed STL (shock rate {meta['total_shock_rate_pct']}%) didokumentasikan lengkap di sheet Methodology_Notes."
        ),
    )
    note_cell.font = Font(name="Calibri", size=9, color=TEXT_DARK)
    note_cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
    ws.row_dimensions[40].height = 17
    ws.row_dimensions[41].height = 17
    ws.row_dimensions[42].height = 18

    setup_print(ws, landscape=True, fit_height=1)


def build_workbook(gold_dir: Path, out_path: Path, include_all_shock_rows: bool = False) -> Path:
    dfs, meta = load_gold_data(gold_dir)
    wb = Workbook()

    refs: dict[str, tuple[int, int, dict[str, str]]] = {}
    refs["HHI_Summary"] = build_hhi_summary_sheet(wb, dfs["hhi_summary_latest"])
    build_hhi_trend_sheet(wb, dfs["hhi_trend_monthly"])
    refs["PV_Sector_Summary"] = build_pv_sector_sheet(wb, dfs["pv_sector_summary"], float(meta["pv_max_lmdi_err_pp"]))
    build_pv_detail_sheet(wb, dfs["price_volume_decomposition"])
    refs["Shock_Alerts"] = build_shock_alerts_sheet(wb, dfs["export_shock_alerts"], meta, include_all_shock_rows)
    refs["Partner_TTM_Baseline"] = build_partner_baseline_sheet(wb, dfs["partner_ttm_baseline"])
    refs["Shock_Simulation"] = build_shock_sim_sheet(wb, dfs["partner_shock_simulation"])
    build_methodology_sheet(wb, meta)

    build_executive_summary(wb, dfs, meta, refs)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Executive Excel Workbook from Gold CSV artifacts")
    parser.add_argument("--gold-dir", type=Path, default=GOLD_DIR)
    parser.add_argument("--out", type=Path, default=GOLD_DIR / "id_trade_shock_radar_executive.xlsx")
    parser.add_argument("--include-all-shock-rows", action="store_true")
    args = parser.parse_args()

    out_path = build_workbook(args.gold_dir, args.out, args.include_all_shock_rows)
    size_kb = out_path.stat().st_size / 1024.0
    print(f"[OK] Executive workbook siap -> {out_path} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
