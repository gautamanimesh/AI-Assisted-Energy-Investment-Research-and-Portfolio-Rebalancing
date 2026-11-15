import copy
from dataclasses import asdict
import json
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from stat_core.config import load_config
from stat_core.data import read_returns
from stat_core.demo import new_york, synthetic_eia, synthetic_returns
from stat_core.engine import propose
from stat_core.interfaces import ViewSet
from stat_core.timing import utc, weekly_decisions
from stat_core.views_eia import (_asof_frame, basket_targets, check_spec, eia_view_history, eia_view_report,
                                 freeze_spec, load_eia, load_spec, newey_west_ols, rule_signals, spec_hash)

FAR = utc("2100-01-01T00:00:00Z")
REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def long_returns():
    return synthetic_returns(periods=900, config=load_config())


@pytest.fixture(scope="module")
def eia():
    return synthetic_eia()


def records(frame):
    return frame.astype(object).where(frame.notna(), None).to_dict("records")


def test_newey_west_matches_statsmodels():
    rng = np.random.default_rng(1)
    x = rng.normal(size=300)
    y = np.convolve(.3 * x + rng.normal(size=300), np.ones(4) / 4, mode="same")  # overlapping-target autocorrelation
    beta, cov = newey_west_ols(x, y, 5)
    fit = sm.OLS(y, sm.add_constant(x)).fit(cov_type="HAC", cov_kwds={"maxlags": 5, "use_correction": True})
    np.testing.assert_allclose(beta, fit.params, rtol=0, atol=1e-12)
    np.testing.assert_allclose(cov, fit.cov_params(), rtol=1e-10, atol=0)


def test_basket_target_is_buy_and_hold_after_the_next_close_fill():
    index = pd.date_range("2024-01-01", periods=30, freq="D", tz="UTC")
    returns = pd.DataFrame({"A": np.linspace(.001, .03, 30), "B": np.linspace(-.02, .01, 30)}, index=index)
    out = basket_targets(returns, {"A": 1.0, "B": -1.0}, index[[3, 26]], horizon=5, lag=1)
    # Decision at row 3, filled at row 4's close, earns rows 5..9.
    expected = np.prod(1 + returns["A"].iloc[5:10]) - np.prod(1 + returns["B"].iloc[5:10])
    assert out["target"].iloc[0] == pytest.approx(expected, abs=1e-14)
    assert out["complete_at"].iloc[0] == index[9]
    assert np.isnan(out["target"].iloc[1]) and pd.isna(out["complete_at"].iloc[1])  # window runs past the data


def test_weekly_signal_is_deviation_from_same_week_and_waits_for_release():
    spec = load_spec()
    rule = spec["views"]["eia_crude_inventory"]
    weeks = pd.date_range("2019-01-04", "2025-12-26", freq="W-FRI")
    frame = pd.DataFrame({"period_end": weeks, "available_at": new_york(weeks + pd.Timedelta(days=5), 10, 30),
                          "crude_stocks_ex_spr": np.where(weeks.year == 2025, 110.0, 100.0)})
    frame = _asof_frame(frame, "weekly_petroleum", FAR)
    stamps = pd.DatetimeIndex([utc("2023-06-09T20:00:00Z"),   # 2023 needs 2018, which is missing
                               utc("2025-06-10T20:00:00Z"),   # Tue 16:00 ET: week ending 06-06 not out yet
                               utc("2025-06-11T14:29:00Z"),   # Wed 10:29 ET: still not out
                               utc("2025-06-11T14:30:00Z"),   # Wed 10:30 ET: released
                               utc("2026-03-02T21:00:00Z")])  # last report too old
    out = rule_signals(frame, rule, spec, stamps)
    assert np.isnan(out["signal"].iloc[0]) and np.isnan(out["signal"].iloc[4])
    assert out["signal"].iloc[1:4].tolist() == pytest.approx([10.0, 10.0, 10.0])
    assert [str(p.date()) for p in out["evidence_period"].iloc[1:4]] == ["2025-05-30", "2025-05-30", "2025-06-06"]


def test_daily_signal_ignores_prices_published_after_the_decision():
    spec = load_spec()
    days = pd.bdate_range("2025-03-03", "2025-03-14")
    values = np.full(len(days), .01)
    values[-1] = 5.0  # Friday 03-14, published at 17:00 ET
    frame = _asof_frame(pd.DataFrame({"date": days, "available_at": new_york(days, 17), "wti_log_c1_over_c2": values}),
                        "derived_daily", FAR)
    stamps = new_york(pd.DatetimeIndex(["2025-03-14", "2025-03-14"]), 16) + pd.TimedeltaIndex(["0h", "1h"])
    out = rule_signals(frame, spec["views"]["eia_wti_slope"], spec, stamps)
    assert out["signal"].tolist() == pytest.approx([.01, (4 * .01 + 5) / 5])
    assert str(out["evidence_period"].iloc[0].date()) == "2025-03-13"


def test_daily_seasonal_signal_subtracts_the_same_window_in_prior_years():
    spec = load_spec()
    days = pd.bdate_range("2019-01-01", "2025-07-01")
    frame = _asof_frame(pd.DataFrame({"date": days, "available_at": new_york(days, 17),
                                      "crack_321_nyh_spot": np.where(days.year == 2025, 15.0, 10.0)}), "derived_daily", FAR)
    out = rule_signals(frame, spec["views"]["eia_crack_spread"], spec, [utc("2025-06-13T20:00:00Z")])
    assert out["signal"].iloc[0] == pytest.approx(5.0)


def test_fits_use_only_targets_that_matured_before_the_decision(config, long_returns, eia):
    spec = load_spec()
    fridays = weekly_decisions(long_returns.index)
    stamp = fridays[-1]
    _, details = eia_view_report(long_returns, eia, stamp, config)
    row = {t: i for i, t in enumerate(long_returns.index)}
    reach = spec["execution_lag_sessions"] + spec["horizon_days"]
    matured = [f for f in fridays if f < stamp and row[f] + reach <= row[stamp]]
    crude = next(d for d in details if d["agent_id"] == "eia_crude_inventory")
    assert crude["status"] == "view" and crude["n_train"] == len(matured)
    assert utc(crude["last_target_complete"]) <= stamp


def test_views_meet_the_contract_and_feed_the_engine(config, long_returns, eia):
    spec = load_spec()
    stamp = weekly_decisions(long_returns.index)[-1]
    view_set, details = eia_view_report(long_returns, eia, stamp, config)
    assert [d["agent_id"] for d in details] == list(spec["views"])  # at most one view per rule
    assert [v.agent_id for v in view_set.views] == [d["agent_id"] for d in details if d["status"] == "view"]
    assert len(view_set.views) == 3  # synthetic curve data end in 2025, so no slope view
    for view in view_set.views:
        assert view.origin == "statistical" and view.horizon_days == spec["horizon_days"] and view.sample_std > 0
        assert sum(view.assets.values()) == pytest.approx(0)
    ViewSet.from_dict(json.loads(json.dumps(asdict(view_set)))).validate(stamp, list(config.equities), 21)
    proposal = propose(long_returns, stamp, {name: 0.0 for name in long_returns}, config,
                       view_set=view_set, initial_allocation=True)
    assert proposal.diagnostics["view_ids"] == [v.view_id for v in view_set.views]


def test_slope_rule_stops_when_the_curve_data_end(config, long_returns, eia):
    fridays = weekly_decisions(long_returns.index)
    before = fridays[fridays <= utc("2025-06-13T23:00:00Z")][-1]
    by_status = {}
    for stamp in (before, fridays[-1]):
        _, details = eia_view_report(long_returns, eia, stamp, config)
        by_status[stamp] = next(d for d in details if d["agent_id"] == "eia_wti_slope")
    assert by_status[before]["status"] == "view"
    assert by_status[fridays[-1]]["reason"] == "signal_unavailable"


def test_too_little_history_gives_no_view(config, long_returns, eia):
    stamp = weekly_decisions(long_returns.index)[50]
    view_set, details = eia_view_report(long_returns, eia, stamp, config)
    assert view_set.views == [] and {d["reason"] for d in details} == {"insufficient_history"}


def test_history_matches_separate_as_of_calls(config, long_returns, eia):
    fridays = weekly_decisions(long_returns.index)
    picks = [fridays[60], fridays[130], fridays[-1]]
    table = eia_view_history(long_returns, eia, config, decisions=picks)
    for stamp in picks:
        _, details = eia_view_report(long_returns, eia, stamp, config)
        got = table[table["decision_at"] == stamp.isoformat()].reset_index(drop=True)
        assert records(got) == records(pd.DataFrame(details))


def test_rules_file_is_valid_and_frozen_copies_never_overwrite(tmp_path):
    spec = load_spec()
    freeze_spec(spec, tmp_path / "eia_views_frozen.json")
    with pytest.raises(FileExistsError):
        freeze_spec(spec, tmp_path / "eia_views_frozen.json")
    assert json.loads((tmp_path / "eia_views_frozen.json").read_text())["sha256"] == spec_hash(spec)
    bad = copy.deepcopy(spec)
    bad["views"]["eia_crude_inventory"]["transform"] = "daily_level"  # weekly file, daily transform
    with pytest.raises(ValueError):
        check_spec(bad)


@pytest.mark.skipif(not (REPO / "data/processed/eia/weekly_petroleum.csv").exists(), reason="processed data not present")
def test_real_data_respects_the_holiday_shifted_release(config):
    returns = read_returns(REPO / "data/processed/hedging_engine/returns.csv")
    eia = load_eia(REPO / "data/processed/eia")
    _, close = eia_view_report(returns, eia, "2026-11-13T21:00:00Z", config)  # Friday 16:00 ET
    _, noon = eia_view_report(returns, eia, "2026-11-13T16:59:00Z", config)   # Friday 11:59 ET
    close, noon = ({d["agent_id"]: d for d in x} for x in (close, noon))
    # Veterans Day (Wed 2026-11-11) moved both weekly reports to Friday 12:00 ET.
    assert close["eia_crude_inventory"]["evidence_period"] == "2026-11-06"
    assert close["eia_gas_storage"]["evidence_period"] == "2026-11-06"
    assert noon["eia_crude_inventory"]["evidence_period"] == "2026-10-30"
    assert noon["eia_gas_storage"]["evidence_period"] == "2026-10-30"
    assert close["eia_wti_slope"]["reason"] == "signal_unavailable"  # EIA's curve ends 2024-04-05


def test_view_carries_only_the_signal_part_of_the_forecast(config, long_returns, eia):
    stamp = weekly_decisions(long_returns.index)[-1]
    spec = load_spec()
    _, details = eia_view_report(long_returns, eia, stamp, config, spec)
    with_mean = copy.deepcopy(spec)
    with_mean["include_intercept"] = True
    _, alternative = eia_view_report(long_returns, eia, stamp, config, with_mean)
    for detail, other in zip(details, alternative):
        if detail["status"] != "view":
            continue
        signal_part = detail["slope"] * (detail["signal"] - detail["signal_mean"])
        assert detail["expected_return"] == pytest.approx(signal_part, abs=1e-15)
        assert other["expected_return"] == pytest.approx(signal_part + detail["intercept"], abs=1e-15)
        assert detail["sample_std"] == other["sample_std"] > 0  # same uncertainty either way
