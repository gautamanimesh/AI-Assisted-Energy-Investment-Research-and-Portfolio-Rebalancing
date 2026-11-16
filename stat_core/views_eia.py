"""EIA statistical views: the non-LLM views arm for Black-Litterman.

Each rule in ``eia_views.yaml`` turns one public EIA series into at most one
view: a relative view between two equal-weighted groups of the configured
equities. An expanding-window predictive regression of that group spread's
forward return on the signal sizes the view: slope x (signal - its training
mean). The intercept, the spread's average return over the training sample, is
left out (``include_intercept: false``): it is not EIA information, and with it
each view would mostly say "this spread keeps doing what it did on average".
The dispersion (``sample_std``) is the Newey-West standard error of the full
fitted mean at today's signal: the uncertainty of the mean forecast, as for the
momentum views. So a neutral signal gives a neutral view, not a certain one.

Look-ahead guards, in order:
1. every input is cut to the rows public at the decision time before any work;
2. each past signal value uses only rows that were public at that past date;
3. a (signal, target) pair enters a fit only once its whole target window has closed.
"""

from hashlib import sha256
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
from .interfaces import View, ViewSet
from .timing import history_asof, utc, weekly_decisions

NEW_YORK = "America/New_York"
FILES = {"weekly_petroleum": "period_end", "weekly_gas_storage": "period_end", "derived_daily": "date"}
TRANSFORMS = {"weekly_pct_dev_seasonal", "daily_level", "daily_dev_seasonal"}
SPEC_INTEGERS = ("horizon_days", "execution_lag_sessions", "min_training_weeks", "hac_lags", "seasonal_years",
                 "max_report_age_days", "daily_window_days", "daily_min_values")


# ---------------------------------------------------------------- rules (pre-registered)

def load_spec(path=None):
    path = Path(path) if path else Path(__file__).with_name("eia_views.yaml")
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    check_spec(spec)
    return spec


def check_spec(spec):
    for key in SPEC_INTEGERS:
        value = spec.get(key)
        smallest = 0 if key == "execution_lag_sessions" else 1
        if isinstance(value, bool) or not isinstance(value, int) or value < smallest:
            raise ValueError(f"EIA view rules: {key} must be an integer >= {smallest}")
    if spec["min_training_weeks"] < 3:
        raise ValueError("EIA view rules: a two-parameter fit needs at least 3 observations")
    if not isinstance(spec.get("include_intercept"), bool):
        raise ValueError("EIA view rules: include_intercept must be true or false")
    if not spec.get("views"):
        raise ValueError("EIA view rules list no views")
    for name, rule in spec["views"].items():
        if rule.get("file") not in FILES or rule.get("transform") not in TRANSFORMS:
            raise ValueError(f"{name}: unknown file or transform")
        if (rule["file"] == "derived_daily") != rule["transform"].startswith("daily"):
            raise ValueError(f"{name}: transform does not match the file's frequency")
        if not rule.get("column") or not rule.get("long") or not rule.get("short") or rule["long"] == rule["short"]:
            raise ValueError(f"{name}: needs a column and two different groups")
        if rule.get("expected_sign") not in {"positive", "negative"}:
            raise ValueError(f"{name}: expected_sign must be positive or negative")


def spec_hash(spec):
    return sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def freeze_spec(spec, path):
    """Exclusive creation, like freeze_config: a pre-registration is never replaced."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as out:
        json.dump({"sha256": spec_hash(spec), "spec": spec}, out, indent=2)


def basket(config, rule):
    """P row: +1/m on each name in the long group, -1/n on each in the short group."""
    long = [name for name, group in config.equities.items() if group == rule["long"]]
    short = [name for name, group in config.equities.items() if group == rule["short"]]
    if not long or not short:
        raise ValueError(f"No configured equities in group {rule['long']!r} or {rule['short']!r}")
    return {**{name: 1 / len(long) for name in long}, **{name: -1 / len(short) for name in short}}


# ---------------------------------------------------------------- inputs

def load_eia(directory):
    """Processed EIA files by name, each row keeping its public-availability time."""
    directory = Path(directory)
    return {name: pd.read_csv(directory / f"{name}.csv") for name in FILES}


def asof_frame(frame, cutoff, period, name="EIA"):
    """Any EIA-style file (a period column plus available_at) cut to rows public by the cutoff.

    Public so other readers (e.g. the LLM agents' evidence packets) use exactly this cut.
    """
    return _asof_frame(frame, name, utc(cutoff), period)


def _asof_frame(frame, name, cutoff, period=None):
    """Parse times, cut to rows public by the cutoff, THEN check what is left."""
    period = period or FILES[name]
    frame = frame.copy()
    stamps = pd.to_datetime(frame["available_at"], format="ISO8601") if frame["available_at"].dtype == object else frame["available_at"]
    if getattr(stamps.dt, "tz", None) is None:
        raise ValueError(f"{name}: available_at needs a timezone")
    frame["available_at"] = stamps.dt.tz_convert("UTC").astype("datetime64[ns, UTC]")
    frame[period] = pd.to_datetime(frame[period]).astype("datetime64[ns]")
    frame = frame.loc[frame["available_at"] <= cutoff].reset_index(drop=True)
    if frame[period].duplicated().any() or not frame[period].is_monotonic_increasing:
        raise ValueError(f"{name}: periods must be unique and sorted")
    if not frame["available_at"].is_monotonic_increasing:
        raise ValueError(f"{name}: release times must not go backwards")
    released_on = frame["available_at"].dt.tz_convert(NEW_YORK).dt.tz_localize(None).dt.normalize()
    if (released_on < frame[period]).any():
        raise ValueError(f"{name}: a row is public before its period ends")
    return frame


def _naive_utc(stamps):
    return pd.DatetimeIndex(stamps).tz_convert("UTC").tz_localize(None).to_numpy("datetime64[ns]")


def _new_york_days(stamps):
    return pd.DatetimeIndex(stamps).tz_convert(NEW_YORK).tz_localize(None).normalize()


# ---------------------------------------------------------------- signals

def rule_signals(frame, rule, spec, stamps):
    """Signal for one rule at each stamp, using only rows public at that stamp.

    Returns a frame indexed by stamp: ``signal``, plus ``evidence_period`` and
    ``evidence_at`` (the newest row the signal used, for the view's evidence).
    """
    stamps = pd.DatetimeIndex(stamps)
    if rule["transform"] == "weekly_pct_dev_seasonal":
        return _weekly_signal(frame, rule, spec, stamps)
    return _daily_signal(frame, rule, spec, stamps)


def _weekly_signal(frame, rule, spec, stamps):
    """Newest weekly report public at each stamp, as % deviation from its seasonal norm.

    Norm = mean of the same week (nearest period end within 3 days) in each of
    the prior ``seasonal_years`` years; missing any of them gives no signal.
    """
    column = rule["column"]
    rows = frame[["period_end", "available_at", column]].dropna(subset=[column]).reset_index(drop=True)
    lookup = rows[["period_end", column]].rename(columns={"period_end": "match", column: "past"})
    past = []
    for years in range(1, spec["seasonal_years"] + 1):
        target = pd.DataFrame({"target": (rows["period_end"] - pd.DateOffset(years=years)).astype("datetime64[ns]")})
        matched = pd.merge_asof(target, lookup, left_on="target", right_on="match",
                                direction="nearest", tolerance=pd.Timedelta(days=3))
        past.append(matched["past"].to_numpy(dtype=float))
    norm = np.vstack(past).mean(axis=0) if len(rows) else np.array([])
    rows["signal"] = 100 * (rows[column].to_numpy(dtype=float) / norm - 1)
    left = pd.DataFrame({"stamp": stamps.tz_convert("UTC").astype("datetime64[ns, UTC]")})
    latest = pd.merge_asof(left, rows, left_on="stamp", right_on="available_at", direction="backward")
    age = (_new_york_days(stamps) - pd.DatetimeIndex(latest["period_end"])).days
    fresh = np.asarray(age <= spec["max_report_age_days"])
    return pd.DataFrame({"signal": np.where(fresh, latest["signal"], np.nan),
                         "evidence_period": latest["period_end"].where(fresh).to_numpy(),
                         "evidence_at": latest["available_at"].where(fresh).to_numpy()}, index=stamps)


def _daily_signal(frame, rule, spec, stamps):
    """Mean over the ``daily_window_days`` calendar days ending on the decision day.

    Only values public at the decision count, so a price stamped 17:00 ET is not
    used by a 16:00 ET decision that day. ``daily_dev_seasonal`` subtracts the
    mean of the same window in each of the prior ``seasonal_years`` years.
    """
    column = rule["column"]
    rows = frame[["date", "available_at", column]].dropna(subset=[column]).reset_index(drop=True)
    dates = rows["date"].to_numpy("datetime64[ns]")
    public = _naive_utc(rows["available_at"]) if len(rows) else np.array([], dtype="datetime64[ns]")
    values = rows[column].to_numpy(dtype=float)
    window, needed = pd.Timedelta(days=spec["daily_window_days"]), spec["daily_min_values"]

    def window_mean(end, now):
        lo = np.searchsorted(dates, np.datetime64(end - window, "ns"), "right")
        hi = np.searchsorted(dates, np.datetime64(end, "ns"), "right")
        keep = np.flatnonzero(public[lo:hi] <= now) + lo
        return (values[keep].mean(), keep[-1]) if len(keep) >= needed else (np.nan, None)

    signal, period, at = [], [], []
    for day, now in zip(_new_york_days(stamps), _naive_utc(stamps)):
        level, newest = window_mean(day, now)
        if newest is not None and rule["transform"] == "daily_dev_seasonal":
            norms = [window_mean(day - pd.DateOffset(years=years), now)[0] for years in range(1, spec["seasonal_years"] + 1)]
            level = level - np.mean(norms)  # NaN if any prior year lacks enough values
        if newest is None or not math.isfinite(level):
            signal.append(np.nan); period.append(pd.NaT); at.append(pd.NaT)
        else:
            signal.append(level); period.append(rows["date"].iloc[newest]); at.append(rows["available_at"].iloc[newest])
    return pd.DataFrame({"signal": signal, "evidence_period": pd.to_datetime(period),
                         "evidence_at": pd.to_datetime(at, utc=True)}, index=stamps)


# ---------------------------------------------------------------- targets and fit

def basket_targets(returns, coefficients, stamps, horizon, lag):
    """Buy-and-hold return of the long-short basket over sessions i+lag+1 .. i+lag+horizon.

    i is the decision session. With lag 1 the basket is filled at the next close
    and earns from the session after it, as the engine's hedges do. ``complete_at``
    is when the last session of that window closed (NaT if it hasn't yet).
    """
    names = list(coefficients)
    weights = np.array([coefficients[name] for name in names])
    path = np.vstack([np.zeros(len(names)), np.log1p(returns[names].to_numpy(dtype=float)).cumsum(axis=0)])
    target, complete = [], []
    for stamp in pd.DatetimeIndex(stamps):
        i = returns.index.get_indexer([stamp])[0]
        start, end = i + lag + 1, i + lag + horizon
        if i < 0 or end >= len(returns):
            target.append(np.nan); complete.append(pd.NaT)
            continue
        growth = np.expm1(path[end + 1] - path[start])
        target.append(float(weights @ growth)); complete.append(returns.index[end])
    return pd.DataFrame({"target": target, "complete_at": pd.to_datetime(complete, utc=True)}, index=pd.DatetimeIndex(stamps))


def newey_west_ols(x, y, lags):
    """OLS of y on [1, x] with a Bartlett-kernel HAC covariance.

    Scaled by n / (n - k), slightly conservative; equals statsmodels' HAC with
    use_correction=True (tested).
    """
    design = np.column_stack([np.ones(len(x)), np.asarray(x, dtype=float)])
    n, k = design.shape
    bread = np.linalg.inv(design.T @ design)
    beta = bread @ design.T @ np.asarray(y, dtype=float)
    scores = design * (y - design @ beta)[:, None]
    meat = scores.T @ scores
    for lag in range(1, min(lags, n - 1) + 1):
        gamma = scores[lag:].T @ scores[:-lag]
        meat += (1 - lag / (lags + 1)) * (gamma + gamma.T)
    return beta, bread @ meat @ bread * n / (n - k)


# ---------------------------------------------------------------- views

def _tables(history, frames, config, spec, stamps):
    tables = {}
    for name, rule in spec["views"].items():
        coefficients = basket(config, rule)
        signals = rule_signals(frames[rule["file"]], rule, spec, stamps)
        targets = basket_targets(history, coefficients, stamps, spec["horizon_days"], spec["execution_lag_sessions"])
        tables[name] = (coefficients, signals.join(targets))
    return tables


def _view_at(name, rule, coefficients, table, stamp, spec, digest):
    detail = {"decision_at": stamp.isoformat(), "agent_id": name, "status": "skipped", "reason": None,
              "signal": None, "unit": rule["unit"], "n_train": 0, "signal_mean": None, "intercept": None,
              "slope": None, "slope_t": None, "expected_sign": rule["expected_sign"], "sign_agrees": None,
              "expected_return": None, "sample_std": None, "evidence_period": None, "last_target_complete": None,
              "spec_sha256": digest}
    current = table.loc[stamp]
    train = table.loc[(table.index < stamp) & (table["complete_at"] <= stamp)
                      & table["signal"].notna() & table["target"].notna()]
    detail["n_train"] = len(train)
    if not math.isfinite(current["signal"]):
        detail["reason"] = "signal_unavailable"
        return None, detail
    detail["signal"] = float(current["signal"])
    if len(train) < spec["min_training_weeks"]:
        detail["reason"] = "insufficient_history"
        return None, detail
    # Centred signal: the intercept is then the spread's training-sample mean return.
    centre = float(train["signal"].mean())
    beta, cov = newey_west_ols(train["signal"].to_numpy() - centre, train["target"].to_numpy(), spec["hac_lags"])
    point = np.array([1.0, current["signal"] - centre])
    std = float(np.sqrt(point @ cov @ point))
    q = float(beta[1] * point[1] + (beta[0] if spec["include_intercept"] else 0.0))
    last = train["complete_at"].max()
    evidence_period = pd.Timestamp(current["evidence_period"]).date().isoformat()
    view = View(view_id=f"{name}:{stamp.isoformat()}", agent_id=name, assets=coefficients,
                expected_return=q, sample_std=std, horizon_days=spec["horizon_days"], available_at=stamp.isoformat(),
                evidence_ids=[f"EIA:{rule['series_id']}:{evidence_period}",
                              f"returns:{'+'.join(coefficients)}:through:{last.isoformat()}"],
                evidence_available_at=[utc(current["evidence_at"]).isoformat(), last.isoformat()], gate_passed=True)
    slope_t = beta[1] / math.sqrt(cov[1, 1]) if cov[1, 1] > 0 else float("nan")
    detail.update(status="view", signal_mean=centre, intercept=float(beta[0]), slope=float(beta[1]), slope_t=float(slope_t),
                  sign_agrees=bool((beta[1] < 0) == (rule["expected_sign"] == "negative")),
                  expected_return=q, sample_std=std, evidence_period=evidence_period,
                  last_target_complete=last.isoformat())
    return view, detail


def _prepare(returns, eia, cutoff, config):
    history = history_asof(returns, cutoff, list(config.equities), 2)  # cut before anything else
    frames = {name: _asof_frame(eia[name], name, cutoff) for name in FILES if name in eia}
    return history, frames


def eia_view_report(returns, eia, decision_at, config, spec=None):
    """Views at one decision, plus one detail record per rule (made or skipped, and why)."""
    spec = spec or load_spec()
    check_spec(spec)
    stamp = utc(decision_at)
    history, frames = _prepare(returns, eia, stamp, config)
    fridays = weekly_decisions(history.index)
    stamps = fridays[fridays < stamp].append(pd.DatetimeIndex([stamp]))
    digest, views, details = spec_hash(spec), [], []
    for name, (coefficients, table) in _tables(history, frames, config, spec, stamps).items():
        view, detail = _view_at(name, spec["views"][name], coefficients, table, stamp, spec, digest)
        details.append(detail)
        if view is not None:
            views.append(view)
    view_set = ViewSet(available_at=stamp.isoformat(), views=views)
    view_set.validate(stamp, list(config.equities), spec["horizon_days"])
    return view_set, details


def eia_views(returns, eia, decision_at, config, spec=None):
    return eia_view_report(returns, eia, decision_at, config, spec)[0]


def eia_view_history(returns, eia, config, spec=None, decisions=None):
    """Detail records at every decision (default: every Friday close in the returns).

    One pass is equivalent to separate as-of calls: each signal uses only rows
    public at its own stamp and each fit only targets matured by its decision
    (a test checks the equivalence).
    """
    spec = spec or load_spec()
    check_spec(spec)
    history, frames = _prepare(returns, eia, returns.index[-1], config)
    fridays = weekly_decisions(history.index)
    targets = fridays if decisions is None else pd.DatetimeIndex([utc(t) for t in decisions])
    stamps = fridays.union(targets)
    digest, records = spec_hash(spec), []
    tables = _tables(history, frames, config, spec, stamps)
    for stamp in targets:
        for name, (coefficients, table) in tables.items():
            records.append(_view_at(name, spec["views"][name], coefficients, table, stamp, spec, digest)[1])
    return pd.DataFrame(records)
