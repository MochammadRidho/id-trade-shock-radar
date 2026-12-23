from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class TradeVarSpec:
    var_id: int
    slug: str
    domain_group: str
    flow: str              # export | import | both
    commodity_scope: str   # nonmigas | migas | total | agriculture | industry | mining | hs2 | sitc
    frequency: str         # monthly | annual | check_probe
    expected_unit: str
    role: str


TRADE_MANIFEST: tuple[TradeVarSpec, ...] = (
    # 1. Partner Country Concentration (Core HHI & Partner Shock)
    TradeVarSpec(2380, "export_nonmigas_by_country", "partner_trade", "export", "nonmigas", "monthly", "Ribu US$", "core_hhi"),
    TradeVarSpec(2382, "export_migas_by_country", "partner_trade", "export", "migas", "monthly", "Ribu US$", "core_hhi"),
    TradeVarSpec(2389, "import_nonmigas_by_country", "partner_trade", "import", "nonmigas", "monthly", "Ribu US$", "core_hhi"),
    TradeVarSpec(2390, "import_migas_by_country", "partner_trade", "import", "migas", "monthly", "Ribu US$", "core_hhi"),

    # 2. Exact Value vs Net Weight Decomposition (Monthly Sectoral Commodities)
    TradeVarSpec(2310, "export_value_agriculture", "commodity_pv", "export", "agriculture", "monthly", "Juta US$", "pv_value"),
    TradeVarSpec(2311, "export_weight_agriculture", "commodity_pv", "export", "agriculture", "monthly", "Ribu Ton", "pv_weight"),
    TradeVarSpec(2312, "export_value_industry", "commodity_pv", "export", "industry", "monthly", "Juta US$", "pv_value"),
    TradeVarSpec(2316, "export_weight_industry", "commodity_pv", "export", "industry", "monthly", "Ribu Ton", "pv_weight"),
    TradeVarSpec(2323, "export_value_mining_nonmigas", "commodity_pv", "export", "mining", "monthly", "Juta US$", "pv_value"),
    TradeVarSpec(2324, "export_weight_mining_nonmigas", "commodity_pv", "export", "mining", "monthly", "Ribu Ton", "pv_weight"),

    # 3. HS 2-Digit Unit Value & Price Indices (2023=100)
    TradeVarSpec(2538, "export_unit_value_idx_hs2", "price_indices", "export", "hs2", "monthly", "Index (2023=100)", "unit_value_idx"),
    TradeVarSpec(2493, "export_price_idx_hs2", "price_indices", "export", "hs2", "check_probe", "Index (2023=100)", "wholesale_price_idx"),
    TradeVarSpec(2494, "import_price_idx_hs2", "price_indices", "import", "hs2", "check_probe", "Index (2023=100)", "wholesale_price_idx"),

    # 4. Port & Province Logistics Concentration (Monthly)
    TradeVarSpec(2341, "export_nonmigas_by_port", "logistics_geo", "export", "nonmigas", "monthly", "Ribu US$", "port_hhi"),
    TradeVarSpec(2343, "export_migas_by_port", "logistics_geo", "export", "migas", "monthly", "Ribu US$", "port_hhi"),
    TradeVarSpec(2365, "import_nonmigas_by_port", "logistics_geo", "import", "nonmigas", "monthly", "Ribu US$", "port_hhi"),
    TradeVarSpec(2366, "import_migas_by_port", "logistics_geo", "import", "migas", "monthly", "Ribu US$", "port_hhi"),
    TradeVarSpec(2346, "export_nonmigas_by_province", "logistics_geo", "export", "nonmigas", "monthly", "Ribu US$", "province_hhi"),
    TradeVarSpec(2347, "export_migas_by_province", "logistics_geo", "export", "migas", "monthly", "Ribu US$", "province_hhi"),

    # 5. Benchmarks, Reconciliation & Long-Horizon SITC
    TradeVarSpec(2409, "export_summary_migas_nonmigas", "benchmarks_sitc", "export", "total", "monthly", "Juta US$", "reconciliation"),
    TradeVarSpec(2309, "export_value_sitc_monthly", "benchmarks_sitc", "export", "sitc", "monthly", "Juta US$", "sitc_monthly"),
    TradeVarSpec(2359, "import_value_sitc_monthly", "benchmarks_sitc", "import", "sitc", "monthly", "Juta US$", "sitc_monthly"),
    TradeVarSpec(1494, "export_value_sitc_annual", "benchmarks_sitc", "export", "sitc", "annual", "Juta US$", "sitc_annual_val"),
    TradeVarSpec(1492, "export_volume_sitc_annual", "benchmarks_sitc", "export", "sitc", "annual", "Ribu Ton", "sitc_annual_vol"),
    TradeVarSpec(1495, "import_value_sitc_annual", "benchmarks_sitc", "import", "sitc", "annual", "Juta US$", "sitc_annual_val"),
    TradeVarSpec(1493, "import_volume_sitc_annual", "benchmarks_sitc", "import", "sitc", "annual", "Ribu Ton", "sitc_annual_vol"),
)