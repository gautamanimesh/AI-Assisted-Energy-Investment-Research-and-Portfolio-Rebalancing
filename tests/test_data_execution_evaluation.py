from dataclasses import replace
import numpy as np
import pandas as pd
import pytest
from stat_core.data import adjusted_prices_to_returns, cache_input
from stat_core.backtest import simulate_hedges, equal_weight_monthly
from stat_core.evaluate import bootstrap_intervals, max_drawdown, summarize
from stat_core.config import freeze_config, config_hash
from stat_core.stress import run_stress


def test_inception_logging_and_no_backfill():
    index = pd.date_range("2020-01-01", periods=4, tz="UTC")
    prices = pd.DataFrame({"A": [10, 11, 12, 13], "B": [np.nan, 20, 21, 22]}, index=index)
    returns, log = adjusted_prices_to_returns(prices, index[-1])
    assert returns.index[0] == index[2]
    assert not returns.isna().any().any()
    assert log["first_valid_dates"]["B"] == index[1].isoformat()
    prices.loc[index[2], "B"] = np.nan
    with pytest.raises(ValueError, match="Missing"):
        adjusted_prices_to_returns(prices, index[-1])


def test_jumps_require_explanation():
    index = pd.date_range("2020-01-01", periods=3, tz="UTC")
    prices = pd.DataFrame({"A": [10, 20, 21]}, index=index)
    with pytest.raises(ValueError, match="jump"):
        adjusted_prices_to_returns(prices, index[-1])
    _, log = adjusted_prices_to_returns(prices, index[-1], {f"A|{index[1].isoformat()}": "verified corporate action"})
    assert len(log["jumps"]) == 1


def test_next_close_fill_cannot_earn_fill_day_return():
    idx = pd.bdate_range("2026-11-06", periods=3, tz="UTC")
    returns = pd.DataFrame({"equity": [0, .1, .05], "USO": [0, .1, .05], "UNG": 0}, index=idx)
    schedule = pd.DataFrame({"USO": [1], "UNG": [0]}, index=idx[1:2])
    result, active = simulate_hedges(returns, schedule, ["USO", "UNG"])
    assert active.USO.tolist() == [0, 0, 1]
    assert result.net_hedged.iloc[1] == pytest.approx(.1 - .0005)
    assert result.net_hedged.iloc[2] == pytest.approx(0)
    assert result.cost.sum() == pytest.approx(.0005)


def test_equal_weight_drifts_between_monthly_rebalances():
    idx = pd.bdate_range("2026-11-02", periods=2, tz="UTC")
    result = equal_weight_monthly(pd.DataFrame({"A": [.1, .1], "B": [0, 0]}, index=idx))
    assert result.equity.iloc[1] == pytest.approx((.55 / 1.05) * .1)


def test_paired_identical_hedges_have_zero_difference_interval():
    rng = np.random.default_rng(7)
    base = rng.normal(0, .01, size=120)
    result = bootstrap_intervals(base, base * .7, base * .7, reps=100)
    np.testing.assert_allclose(result["delta_he_ci"], [0, 0])
    np.testing.assert_allclose(result["he_ci"], [.51, .51])


def test_first_day_loss_is_in_drawdown():
    assert max_drawdown([-.1, .02]) == pytest.approx(-.1)


def test_static_turnover_counts_zero_trade_weeks():
    idx = pd.bdate_range("2026-11-02", periods=10, tz="UTC")
    frame = pd.DataFrame({"unhedged": np.linspace(-.01, .01, 10), "net_hedged": np.linspace(-.005, .005, 10),
                          "turnover": [1.] + [0.] * 9, "cost": 0}, index=idx)
    assert summarize(frame)["mean_weekly_hedge_turnover"] == pytest.approx(.5)


def test_freeze_and_cache_never_overwrite(tmp_path, config, returns):
    path = tmp_path / "frozen.json"
    freeze_config(config, path)
    assert config_hash(config) in path.read_text()
    with pytest.raises(FileExistsError):
        freeze_config(config, path)
    cache_input(returns, tmp_path / "prices.parquet", "synthetic", returns.index[-1].isoformat())
    with pytest.raises(FileExistsError):
        cache_input(returns, tmp_path / "prices.parquet", "synthetic", returns.index[-1].isoformat())


def test_stress_runner_generates_paired_results(tmp_path, config, returns):
    cfg = replace(config, static_window=126, bootstrap_reps=20, stress_windows={"synthetic": [str(returns.index[290].date()), str(returns.index[320].date())]})
    result = run_stress(returns, cfg, tmp_path / "study", methods=["none", "static_ols", "rolling_ols_126", "ewma_094"])
    assert len(result) == 4
    assert (tmp_path / "study" / "frozen_config.json").exists()
    assert result.loc[result.method == "static_ols", "delta_he_vs_static"].iloc[0] == pytest.approx(0)
