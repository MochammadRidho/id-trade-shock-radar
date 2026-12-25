# Indonesia Trade Concentration & Export Shock Radar

End-to-end trade analytics pipeline and monitoring suite tracking Indonesia's export/import concentration, price–volume decomposition, and statistical trade shock alerts built from official **BPS (Badan Pusat Statistik)** Web API data.

**[Executive Overview PDF](docs/reports/executive_overview.pdf)** · **[Executive Summary PDF](docs/reports/executive_summary.pdf)** · **[CI Workflow](.github/workflows/ci.yml)**

![Executive Overview](docs/assets/executive_overview.png)

---

## Key Findings (TTM `2025-10`–`2026-09`)

| Metric | Value | Detail |
| :--- | :--- | :--- |
| **Total Export (TTM)** | **US$293,780 Mn** | Exact: `$293,779.76 Mn`; Top-1 partner **Tiongkok** (`25.3%` share, `$74,307.21 Mn`) |
| **Export Nonmigas HHI** | **1,663.8** | `Δ +99.2` vs prior TTM · **Moderate** concentration (`1,500–2,500`) |
| **Export Migas HHI** | **2,705.6** | `Δ +426.0` vs prior TTM · **High Concentration** (`>2,500`) |
| **Industry YoY (TTM)** | **+9.31%** | LMDI split: `+1.01 pp` Price · `+8.30 pp` Volume |
| **Mining YoY (TTM)** | **-1.31%** | LMDI split: `+9.98 pp` Price · `-11.29 pp` Volume |
| **Agriculture YoY (TTM)** | **-15.47%** | LMDI split: `-6.06 pp` Price · `-9.41 pp` Volume |
| **Extreme Shock Alerts** | **357** | Material extreme alerts (`6.13%` non-normal across `8,282` observed rows; `360` extreme, `148` moderate, `1` imputed ignored) |

* **Pipeline Quality Gates:** DuckDB + dbt checks passing (`PASS=51`) with automated unit tests (`tests/test_trade_pipeline.py`) and GitHub Actions CI.
* **LMDI Reconciliation Precision:** Maximum absolute error of **`7.28e-12 pp`** across `2,049` commodity-month rows.

---

## HHI Concentration Snapshot (Latest TTM, excl. Residual Groupings)

| Dimension | Flow | Scope | TTM Avg HHI | Δ HHI | Top-1 Entity | Risk Tier |
| :--- | :--- | :--- | ---: | ---: | :--- | :--- |
| Partner Country | Export | Migas | 2,705.6 | +426.0 | Singapura | High Concentration |
| Partner Country | Export | Nonmigas | 1,663.8 | +99.2 | Tiongkok | Moderate |
| Partner Country | Import | Migas | 2,776.4 | +123.5 | Singapura | High Concentration |
| Partner Country | Import | Nonmigas | 2,997.0 | +290.3 | Tiongkok | High Concentration |
| Port | Export | Migas | 1,783.4 | +162.7 | Bintuni, Irian Jaya | Moderate |
| Port | Export | Nonmigas | 1,258.7 | +72.8 | Tanjung Priok | Diversified |
| Port | Import | Migas | 2,082.2 | -135.6 | Lainnya (JAWA) | Moderate |
| Port | Import | Nonmigas | 3,651.9 | -66.2 | Tanjung Priok | High Concentration |
| Province | Export | Migas | 1,676.5 | +68.5 | PAPUA BARAT | Moderate |
| Province | Export | Nonmigas | 723.8 | +4.5 | JAWA BARAT | Diversified |

---

## Counterfactual Partner Shock Simulation (Total Scope)

Baseline TTM export: **`$293,779.76 Mn`** · Baseline HHI (excl. residual): **`1,605.17`**

| Scenario | Export Loss (US$ Mn) | Impact (%) | Post-Shock HHI | Δ HHI |
| :--- | ---: | ---: | ---: | ---: |
| Tiongkok (-10%) | -7,430.72 | -2.53% | 1,488.07 | -117.10 |
| Tiongkok (-20%) | -14,861.44 | -5.06% | 1,375.66 | -229.51 |
| Tiongkok (-30%) | -22,292.16 | -7.59% | 1,269.99 | -335.18 |
| Amerika Serikat (-10%) | -3,332.07 | -1.13% | 1,610.08 | +4.91 |
| Amerika Serikat (-20%) | -6,664.13 | -2.27% | 1,619.38 | +14.21 |
| Amerika Serikat (-30%) | -9,996.20 | -3.40% | 1,633.48 | +28.31 |

*Note the asymmetry:* a shock to the largest partner (**Tiongkok**) reduces headline concentration (`Δ HHI < 0`), whereas a shock to **Amerika Serikat** slightly increases concentration (`Δ HHI > 0`) as export share tilts further toward Tiongkok.

---

## Architecture

```mermaid
flowchart LR
    A[BPS Web API] --> B[Python Ingestion]
    B --> C[DuckDB Warehouse]
    C --> D["dbt Models & CI Gates<br/>(PASS=51)"]
    D --> E["Gold Marts (7 CSVs)"]
    E --> F["LMDI · HHI · STL<br/>Analytical Layer"]
    F --> G["Executive Overview<br/>(PNG 300 DPI + PDF)"]
    F --> H["Executive Summary PDF<br/>& Local Excel Workbook"]
```

### Gold Data Marts (`data/gold/`, gitignored)

* `partner_ttm_baseline.csv` (`98` rows) — TTM export/import baselines by partner, granularity, and scope
* `hhi_summary_latest.csv` (`10` rows) — Latest TTM HHI, prior-window delta, effective-N, top-1 entity, and risk tier
* `hhi_trend_monthly.csv` (`570` rows) — Monthly HHI time series excluding residual groupings
* `pv_sector_summary.csv` (`3` rows) — Sector-level weighted LMDI price and volume contributions (pp)
* `price_volume_decomposition.csv` (`2,049` rows) — Commodity-month LMDI decomposition and reconciliation errors
* `partner_shock_simulation.csv` (`105` rows) — Counterfactual partner shock scenarios and post-shock HHI shifts
* `export_shock_alerts.csv` (`8,283` rows) — STL-based anomaly flags, robust z-scores, materiality, and shock tiers

---

## Repository Structure

```text
id-trade-shock-radar/
├── .github/workflows/ci.yml              # Automated CI workflow
├── dbt_project/                          # dbt transformation & quality tests
├── docs/
│   ├── assets/executive_overview.png     # Publication-grade 16:9 overview (300 DPI)
│   └── reports/
│       ├── executive_overview.pdf        # 1-page vector overview export
│       └── executive_summary.pdf         # Executive summary report
├── src/
│   ├── audit_trade_catalog.py            # BPS trade catalog audit
│   ├── bps_client.py                     # BPS Web API client
│   ├── build_ci_fixture.py               # CI test fixture builder
│   ├── build_excel_workbook.py           # Local executive Excel workbook builder
│   ├── config.py                         # Configuration loader
│   ├── discover_trade_api.py             # API endpoint discovery
│   ├── generate_overview.py              # Reproducible PNG/PDF overview generator
│   ├── ingest_bps_trade.py               # Raw BPS data ingestion
│   ├── init_warehouse.py                 # DuckDB warehouse initialization
│   ├── analyze_trade_shocks.py           # LMDI, HHI, STL shock & simulation layer
│   └── trade_manifest.py                 # Dataset manifest helpers
├── tests/test_trade_pipeline.py          # Pipeline unit tests
├── pyproject.toml
├── requirements.txt
└── .env.example
```

---

## Regenerating the Executive Overview

Raw warehouse artifacts and Gold CSVs (`data/`) are excluded from Git. Once the 7 Gold CSVs are available in `data/gold/`:

```bash
pip install -r requirements.txt
python src/generate_overview.py
```

Outputs are written directly to `docs/assets/executive_overview.png` (`300 DPI`) and `docs/reports/executive_overview.pdf`.

---

## Methodological Notes & Limitations

* **Residual Grouping Exposure:** `port` / `import` / `migas` contains residual category `'Lainnya (JAWA)'` with an average TTM share of **42.8%**. Concentration metrics are reported excluding residual groupings (`excl. Other`) where applicable to avoid artificial distortion.
* **Heavy-Tailed Anomaly Distribution:** STL-derived export shock residuals exhibit heavy tails (`6.13%` non-normal across `8,282` observed rows). Alert triage prioritizes the **357** material extreme shock alerts rather than raw anomaly counts alone.
* **Reporting Tooling Decision:** Executive visuals are generated programmatically via Python (`matplotlib`) directly from Gold CSV marts to ensure deterministic, locale-independent reproducibility across operating systems. A Power BI `.pbix` draft is excluded from version control.

---

## Author

**Mochammad Ridho Darmawan** — Economics Undergraduate, Universitas Airlangga  
GitHub: [@MochammadRidho](https://github.com/MochammadRidho)