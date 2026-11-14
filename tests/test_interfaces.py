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


def test_flags_alone_cannot_bypass_cutoff():
    with pytest.raises(ValueError):
        ViewSet("2020-01-01T00:00:00Z", regime_flags=["high_vol"], origin="llm").validate("2020-01-01T00:00:00Z", ["XOM"], 21)


def test_naive_timestamps_are_rejected():
    with pytest.raises(ValueError):
        utc("2026-11-07")
