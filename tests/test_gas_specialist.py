import numpy as np
import pandas as pd
import pytest
from fakes import FakeCrude, prices_daily
from stat_core.config import load_config
from stat_core.demo import new_york, synthetic_eia, synthetic_returns
from stat_core.engine import propose
from stat_core.timing import utc, weekly_decisions
from stat_core.views_eia import asof_frame, basket
from stat_core.views_llm import spread_beta, specialist_view_set
from src.research import crude_specialist
from src.research.gas_specialist import GasAnswer, build_packet, load_settings, net_change_vs_norm, prompt_hash, run_agent

FAR = utc("2100-01-01T00:00:00Z")
PINNED = {"provider": "gemini", "model_id": "gas-001", "model_training_cutoff": "2024-01-31T23:59:59Z"}


@pytest.fixture(scope="module")
def returns():
    return synthetic_returns(periods=900, config=load_config())


@pytest.fixture(scope="module")
def eia():
    return {**synthetic_eia(), "prices_daily": prices_daily()}


@pytest.fixture
def settings():
    return {**load_settings(), **PINNED}


def storage_frame():
    """Prior years flat at 2000 Bcf (no weekly change); 2025 starts at 2100 and adds 20 Bcf a week."""
    weeks = pd.date_range("2019-01-04", "2025-12-26", freq="W-FRI")
    this_year = weeks.year == 2025
    values = np.where(this_year, 2100 + 20 * np.cumsum(this_year) - 20, 2000.0)
    return asof_frame(pd.DataFrame({"period_end": weeks, "available_at": new_york(weeks + pd.Timedelta(days=6), 10, 30),
                                    "gas_storage_lower48": values}), FAR, "period_end", "weekly_gas_storage")


def test_storage_report_counts_from_its_thursday_release_with_both_seasonal_comparisons(settings):
    frame = storage_frame()
    eia = {"weekly_gas_storage": frame}
    thursday = new_york(pd.DatetimeIndex(["2025-06-12"]), 10, 30)[0]  # report for the week ending Fri 2025-06-06
    latest = []
    for stamp in (thursday - pd.Timedelta(minutes=1), thursday):
        packet = build_packet(_returns_to(stamp), eia, stamp, settings)
        reports = [item for item in packet["items"] if item["id"].startswith("EIA:WNGSR")]
        assert all(utc(item["available_at"]) <= stamp for item in packet["items"])
        latest.append(reports[-1])
    assert [r["week_ending"] for r in latest] == ["2025-05-30", "2025-06-06"]
    newest = latest[1]
    level = newest["values"]["gas_storage_lower48"]["value"]
    assert newest["values"]["gas_storage_lower48"]["net_change_1w"] == 20
    assert newest["pct_vs_5yr_same_week_mean"] == pytest.approx(100 * (level / 2000 - 1), abs=1e-3)
    assert newest["net_change_vs_5yr_same_week_mean_bcf"] == pytest.approx(20)  # 20 Bcf this week vs 0 in past years


def _returns_to(stamp):
    """Synthetic UNG returns ending just before the stamp, enough for the volatility item."""
    index = pd.bdate_range(end=stamp.tz_convert("America/New_York").tz_localize(None).normalize() - pd.Timedelta(days=1),
                           periods=40, tz="America/New_York") + pd.Timedelta(hours=16)
    return pd.DataFrame({"UNG": np.random.default_rng(0).normal(0, .03, 40)}, index=index.tz_convert("UTC"))


def test_net_change_needs_every_prior_year():
    frame = storage_frame()
    short = frame[frame["period_end"] >= "2022-01-01"].reset_index(drop=True)  # only 3 prior years
    assert net_change_vs_norm(short, "gas_storage_lower48", 5) is None
    assert net_change_vs_norm(frame[frame["period_end"] <= "2025-06-06"], "gas_storage_lower48", 5) == pytest.approx(20)


def test_packet_lists_what_it_lacks_and_holds_no_unpublished_price(returns, eia, settings):
    friday = weekly_decisions(returns.index)[-10]
    packet = build_packet(returns, eia, friday, settings)
    hub = [item for item in packet["items"] if item["id"].startswith("EIA:RNGWHHD")][0]
    assert hub["date"] < friday.tz_convert("America/New_York").date().isoformat()  # Friday's 17:00 price not yet out
    assert any(item["id"].startswith("returns:UNG:vol21") for item in packet["items"])
    missing = " ".join(packet["not_in_packet"])
    assert "NG_C1_C2_LOG" in missing and "weather" in missing and "LNG" in missing


def test_gas_forecast_becomes_a_gas_producer_vs_oil_producers_view_by_formula(returns, eia, settings):
    config, stamp = load_config(), weekly_decisions(returns.index)[-1]
    _, _, _, forecast = run_agent(returns, eia, stamp, FakeCrude(), settings)
    assert forecast["status"] == "ok" and forecast["commodity"] == "henry_hub" and forecast["clean_test"]
    view_set = specialist_view_set(forecast, returns, config, group=settings["view_group"], proxy="UNG", window=252,
                                   flag_threshold=.5, horizon_days=21)
    coefficients = basket(config, {"long": "gas_ep", "short": "oil_ep"})
    beta = spread_beta(returns, stamp, coefficients, "UNG", 252)[0]
    view = view_set.views[0]
    assert view.assets == coefficients and view.agent_id == "gas_specialist"
    assert view.expected_return == pytest.approx(beta * forecast["henry_hub_21d_mean_pct"] / 100)
    assert propose(returns, stamp, {n: 0.0 for n in returns}, config, view_set=view_set,
                   initial_allocation=True).status == "ready_for_risk_and_pm_review"


def test_future_data_cannot_change_the_gas_packet_forecast_or_view(returns, eia, settings):
    config, cutoff = load_config(), weekly_decisions(returns.index)[-15]
    altered_returns = returns.copy()
    altered_returns.loc[altered_returns.index > cutoff] = .40
    altered = {}
    for name, frame in eia.items():
        frame = frame.copy()
        later = frame["available_at"] > cutoff
        values = [c for c in frame if c not in ("period_end", "date", "available_at")]
        frame.loc[later, values] = frame.loc[later, values] * 10
        altered[name] = frame
    storage = eia["weekly_gas_storage"]
    assert ((storage["period_end"] <= cutoff.tz_convert(None)) & (storage["available_at"] > cutoff)).any()
    first = run_agent(returns, eia, cutoff, FakeCrude(), settings)
    second = run_agent(altered_returns, altered, cutoff, FakeCrude(), settings)
    assert first[0] == second[0] and first[3] == second[3]
    kwargs = dict(group=settings["view_group"], proxy="UNG", window=252, flag_threshold=.5, horizon_days=21)
    assert specialist_view_set(first[3], returns, config, **kwargs) == specialist_view_set(second[3], altered_returns,
                                                                                           config, **kwargs)


def test_prompts_are_pinned_and_real_runs_need_a_pinned_model(returns, eia):
    # Changing a prompt changes its hash: that needs a new prompt version and a project-log entry.
    assert crude_specialist.prompt_hash() == "9bf3ebb95a4e250a391741b5ba4bf167054bd09e81e8f968c84b3b5090054c06"
    assert prompt_hash() == "e8ce6555566f21d0b0d4452f8ceed88953deb212dded0e7a8abb01dd507f2a4f"
    fields = list(GasAnswer.model_fields)
    assert fields.index("bull_case") < fields.index("expected_pct") and fields.index("bear_case") < fields.index("expected_pct")
    with pytest.raises(ValueError):
        run_agent(returns, eia, weekly_decisions(returns.index)[-1], FakeCrude(), {**load_settings(), **{"provider": None, "model_id": None, "model_training_cutoff": None}})
