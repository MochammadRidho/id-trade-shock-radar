from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.analyze_trade_shocks import calc_hhi_excl, detect_stl_series_shocks
from src.bps_client import BpsApiError, BpsClient
from src.ingest_bps_trade import decode_bps_payload, parse_numeric
from src.trade_manifest import TradeVarSpec


class _DummyResponse:
    def __init__(self, status_code: int, text: str = "", json_data: dict | None = None):
        self.status_code = status_code
        self.text = text
        self._json = json_data or {}
        self.headers: dict[str, str] = {}

    def json(self) -> dict:
        return self._json


def test_parse_numeric_edge_cases() -> None:
    assert parse_numeric("1,234.5") == pytest.approx(1234.5)
    assert parse_numeric(-0.1) == pytest.approx(-0.1)
    for missing in (None, "", "-", "--", "...", "NA", True, False):
        assert parse_numeric(missing) is None


def test_bps_client_redacts_api_key_on_error(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "SUPER_SECRET_KEY_123"
    client = BpsClient(api_key=secret, max_retries=1)
    monkeypatch.setattr(
        client.session,
        "get",
        lambda *args, **kwargs: _DummyResponse(400, text=f"Invalid request for key={secret}"),
    )
    with pytest.raises(BpsApiError) as exc_info:
        client.get_json("list/model/var/domain/0000")
    assert secret not in str(exc_info.value)
    assert "***" in str(exc_info.value)


def test_decode_bps_payload_exact_match() -> None:
    spec = TradeVarSpec(
        2380, "export_nonmigas_by_country", "partner_trade",
        "export", "nonmigas", "monthly", "Ribu US$", "core_hhi",
    )
    payload = {
        "data-availability": "available",
        "last_update": "2026-10-01",
        "labelvervar": "Negara",
        "var": [{"val": 2380, "label": "Ekspor Nonmigas", "unit": "Ribu US$"}],
        "vervar": [{"val": 1, "label": "Tiongkok"}, {"val": 2, "label": "Jepang"}],
        "turvar": [],
        "tahun": [{"val": 125, "label": "2025"}],
        "turtahun": [{"val": 1, "label": "Januari"}, {"val": 2, "label": "Februari"}],
        "datacontent": {
            "123801251": 100.5,
            "123801252": 110.0,
            "223801251": 50.0,
            "223801252": 55.0,
        },
    }
    rows, stats = decode_bps_payload(payload, spec, requested_th_id="125")
    assert len(rows) == 4
    assert stats["matched_keys"] == 4
    assert stats["unmatched_keys"] == 0


def test_calc_hhi_excl_properties() -> None:
    vals = np.array([25.0, 25.0, 25.0, 25.0, 50.0])
    resid = np.array([False, False, False, False, True])
    assert calc_hhi_excl(vals, resid) == pytest.approx(2500.0)
    assert calc_hhi_excl(np.array([100.0, 20.0]), np.array([False, True])) == pytest.approx(10000.0)


def test_detect_stl_shocks_catches_single_spike_without_false_positive_flood() -> None:
    rng = np.random.default_rng(42)
    dates = pd.date_range("2021-01-01", periods=60, freq="MS")
    seasonal = 10.0 * np.sin(2.0 * np.pi * np.arange(60) / 12.0)
    values = 100.0 + seasonal + rng.normal(0.0, 1.5, size=60)
    values[48] *= 1.60

    df = pd.DataFrame({
        "period_date": dates,
        "commodity_scope": "nonmigas",
        "entity_name": "TestPartner",
        "value_usd_mn": values,
    })
    out, diag = detect_stl_series_shocks(
        df,
        group_cols=["commodity_scope", "entity_name"],
        value_col="value_usd_mn",
        series_type="partner_export_usd_mn",
        log_sigma_floor=0.05,
        min_pct_impact=20.0,
        min_abs_impact=20.0,
    )
    assert diag["evaluated"] == 1
    flagged = out[out["shock_tier"].isin(["Moderate Shock", "Extreme Shock"])]
    assert len(flagged) <= 2
    spike_row = out[out["period_date"] == pd.Timestamp("2025-01-01")].iloc[0]
    assert spike_row["shock_tier"] == "Extreme Shock"
    assert spike_row["shock_direction"] == "Upside"


def test_detect_stl_shocks_excludes_intermittent_series() -> None:
    dates = pd.date_range("2022-01-01", periods=48, freq="MS")
    values = np.where(np.arange(48) % 4 == 0, 50.0, 0.0)
    df = pd.DataFrame({
        "period_date": dates,
        "commodity_scope": "migas",
        "entity_name": "LumpyPartner",
        "value_usd_mn": values,
    })
    out, diag = detect_stl_series_shocks(
        df,
        group_cols=["commodity_scope", "entity_name"],
        value_col="value_usd_mn",
        series_type="partner_export_usd_mn",
    )
    assert out.empty
    assert diag["excluded_intermittent"] == 1
