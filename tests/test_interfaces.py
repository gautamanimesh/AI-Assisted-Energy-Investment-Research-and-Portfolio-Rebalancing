from dataclasses import replace
import pytest
from stat_core.interfaces import View, ViewSet
from stat_core.timing import utc


def sample_view():
    return View("v", "a", {"XOM": 1}, .03, .02, 21, "2026-11-06T21:00:00Z", ["EIA:1"], ["2026-11-05T15:30:00Z"], True)


@pytest.mark.parametrize("change", [
    {"gate_passed": False}, {"available_at": "2026-11-08T00:00:00Z"},
    {"assets": {"USO": 1}}, {"horizon_days": 63}, {"sample_std": float("nan")},
    {"assets": {"XOM": .7, "CVX": .3}}, {"evidence_available_at": ["2026-11-07T00:00:00Z"]},
    {"origin": "llm"}, {"origin": "llm", "model_id": "fixed-model", "model_training_cutoff": "2027-01-01T00:00:00Z"}
])
def test_rejects_unusable_views(change):
    with pytest.raises(ValueError):
        replace(sample_view(), **change).validate("2026-11-07T00:00:00Z", ["XOM", "CVX"], 21)


def test_rejects_weights_in_json():
    with pytest.raises(TypeError):
        ViewSet.from_dict({"available_at": "2026-11-07T00:00:00Z", "portfolio_weights": {"XOM": .2}})


def test_accepts_valid_relative_view():
    replace(sample_view(), assets={"XOM": 1, "CVX": -1}).validate("2026-11-07T00:00:00Z", ["XOM", "CVX"], 21)


@pytest.mark.parametrize("assets", [{"XOM": .5, "CVX": .5, "COP": -1}, {"XOM": 1, "COP": -.5, "VLO": -.5}])
def test_accepts_equal_weighted_group_views(assets):
    replace(sample_view(), assets=assets).validate("2026-11-07T00:00:00Z", ["XOM", "CVX", "COP", "VLO"], 21)


@pytest.mark.parametrize("assets", [
    {"XOM": .5, "CVX": .5},                # long-only basket: looks like weights
    {"XOM": .6, "CVX": .4, "COP": -1},     # unequal within a side
    {"XOM": .5, "CVX": .5, "COP": -.5},    # short side does not total -1
    {"XOM": 1, "CVX": 0, "COP": -1},       # zero coefficient
])
def test_rejects_group_views_that_carry_sizes(assets):
    with pytest.raises(ValueError):
        replace(sample_view(), assets=assets).validate("2026-11-07T00:00:00Z", ["XOM", "CVX", "COP", "VLO"], 21)


def test_flags_alone_cannot_bypass_cutoff():
    with pytest.raises(ValueError):
        ViewSet("2020-01-01T00:00:00Z", regime_flags=["high_vol"], origin="llm").validate("2020-01-01T00:00:00Z", ["XOM"], 21)


def test_naive_timestamps_are_rejected():
    with pytest.raises(ValueError):
        utc("2026-11-07")
