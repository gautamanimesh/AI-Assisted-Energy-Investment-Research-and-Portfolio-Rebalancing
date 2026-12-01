"""Weekly full-engine backtest: the whole proposal function, every Friday, on a drifting book.

At each Friday close t in the window:
1. ``views_for(t)`` gives the arm's ViewSet (views and regime flags, all public by t), or None;
2. ``propose`` runs with the book as it has drifted, in fractions of the equity sleeve's value;
3. a proposal that passes every check is traded at the NEXT close; one that fails a check,
   or that the optimizer can't solve, is not traded, and the book keeps drifting;
4. between decisions every position earns its own daily return.

Units follow the engine: equity weights sum to 1 of the equity sleeve, and a hedge position
of -0.4 USO is a short worth 40% of the sleeve. Hedge gains and losses and trading costs
(``cost_bps`` per unit of turnover across both sleeves, charged at the fill) build up beside
the sleeve. The book starts as cash worth 1; the first decision funds it.
"""
from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .engine import propose
from .evaluate import effectiveness, max_drawdown
from .interfaces import ViewSet
from .optimizer import InfeasiblePortfolio
from .timing import utc, weekly_decisions

NEW_YORK = "America/New_York"


def config_with_rules(config, rules):
    """Turn {flag: k} rules into the engine's flag_adjustments (same k for every hedge ETF)."""
    adjustments = {flag: {hedge: float(k) for hedge in config.hedges} for flag, k in rules.items() if k != 0}
    return replace(config, flag_adjustments=adjustments)


def with_flags(view_set, flags, stamp):
    """Add regime flags to an arm's ViewSet (or make one that carries only the flags)."""
    if view_set is None:
        return ViewSet(available_at=utc(stamp).isoformat(), regime_flags=sorted(set(flags))) if flags else None
    return replace(view_set, regime_flags=sorted(set(view_set.regime_flags) | set(flags)))


def run_engine_backtest(returns, config, start, end, views_for=None, outcomes_for=None, horizon_days=21):
    equities, hedges = list(config.equities), list(config.hedges)
    names = equities + hedges
    days = returns.index.tz_convert(NEW_YORK).strftime("%Y-%m-%d")
    sessions = returns.index[(days >= start) & (days <= end)]
    decisions = set(weekly_decisions(sessions))
    holdings = np.zeros(len(names))   # value of each position; the sleeve is holdings[:n_equities]
    book = 1.0                        # sleeve + accumulated hedge P&L - costs
    pending, funded = None, False
    daily, log = [], []
    for stamp in sessions:
        r = returns.loc[stamp, names].to_numpy(dtype=float)
        sleeve_before = holdings[:len(equities)].sum()
        pnl_equity = float(holdings[:len(equities)] @ r[:len(equities)])
        pnl_hedge = float(holdings[len(equities):] @ r[len(equities):])
        holdings = holdings * (1 + r)
        cost = turnover = 0.0
        if pending is not None:  # fill at this close what was decided at the previous one
            capital = holdings[:len(equities)].sum() if funded else book
            target = pending * capital
            turnover = float(np.abs(target - holdings).sum() / capital)
            cost = turnover * config.cost_bps / 10000 * capital
            holdings, pending, funded = target, None, True
        book_before = book
        book += pnl_equity + pnl_hedge - cost
        daily.append({"date": stamp, "equity_return": pnl_equity / sleeve_before if sleeve_before > 0 else 0.0,
                      "book_return": (pnl_equity + pnl_hedge - cost) / book_before, "cost": cost / book_before,
                      "turnover": turnover, "invested": sleeve_before > 0})
        if stamp in decisions:
            sleeve = holdings[:len(equities)].sum()
            current = {name: (float(value / sleeve) if sleeve > 0 else 0.0) for name, value in zip(names, holdings)}
            view_set = views_for(stamp) if views_for else None
            outcomes = outcomes_for(stamp) if outcomes_for else ()
            entry = {"decision": stamp.isoformat(), "views": len(view_set.views) if view_set else 0,
                     "flags": ";".join(view_set.regime_flags) if view_set else ""}
            try:
                proposal = propose(returns, stamp, current, config, view_set=view_set, outcomes=outcomes,
                                   horizon_days=horizon_days, initial_allocation=not funded)
                entry.update(status=proposal.status, reason="",
                             **{f"h_{h}": proposal.hedge_ratios[h] for h in hedges})
                if proposal.status == "ready_for_risk_and_pm_review":
                    pending = np.array([proposal.target_positions[name] for name in names])
                else:
                    entry["reason"] = ", ".join(name for name, check in proposal.checks.items() if not check["passed"])
            except (InfeasiblePortfolio, ValueError) as error:
                entry.update(status="not_traded", reason=f"{type(error).__name__}: {error}"[:300])
            log.append(entry)
    return pd.DataFrame(daily).set_index("date"), pd.DataFrame(log)


def summarize_backtest(daily, decisions, annualization=252):
    invested = daily[daily["invested"]]
    if len(invested) < 3:
        raise ValueError("Too few invested days to summarize")
    book, sleeve = invested["book_return"], invested["equity_return"]
    return {"days": len(invested), "decisions": len(decisions),
            "not_traded": int((decisions["status"] != "ready_for_risk_and_pm_review").sum()),
            "annual_return": float((1 + book).prod() ** (annualization / len(book)) - 1),
            "annual_volatility": float(book.std(ddof=1) * np.sqrt(annualization)),
            "max_drawdown": max_drawdown(book), "sleeve_annual_return": float((1 + sleeve).prod() ** (annualization / len(sleeve)) - 1),
            "sleeve_max_drawdown": max_drawdown(sleeve), "hedge_effectiveness": effectiveness(sleeve, book),
            "mean_weekly_turnover": float(invested["turnover"].resample("W-FRI").sum().mean()),
            "total_cost": float(invested["cost"].sum())}


def load_view_sets(root):
    """ViewSets written by the research replay: {'YYYY-MM-DD': ViewSet} from <root>/<date>/views.json."""
    found = {}
    for path in sorted(Path(root).glob("*/views.json")):
        found[path.parent.name] = ViewSet.from_dict(json.loads(path.read_text(encoding="utf-8")))
    return found
