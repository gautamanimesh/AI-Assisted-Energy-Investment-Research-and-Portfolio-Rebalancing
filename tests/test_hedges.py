from dataclasses import replace
import numpy as np
import pandas as pd
import statsmodels.api as sm
from stat_core.hedges import ols_coefficients, bounded_adjustment, hedge_matrix
from stat_core.evaluate import effectiveness
from stat_core.risk import GJRDCC


def test_ols_matches_statsmodels_and_he_r_squared(returns):
    x = returns[["USO", "UNG"]]
    y = returns.XOM
    h = ols_coefficients(y, x)
    fit = sm.OLS(y, sm.add_constant(x)).fit()
    np.testing.assert_allclose(h, fit.params.iloc[1:], atol=1e-10, rtol=0)
    assert abs(effectiveness(y, y - x.to_numpy() @ h) - fit.rsquared) < 1e-12


def test_static_training_is_fixed(returns, config):
    cfg = replace(config, static_window=126)
    end = returns.index[150]
    first = hedge_matrix(returns.iloc[:200], ["XOM"], cfg.hedges, "static_ols", cfg, end)
    later = hedge_matrix(returns, ["XOM"], cfg.hedges, "static_ols", cfg, end)
    np.testing.assert_array_equal(first, later)


def test_negative_and_zero_hedge_bands():
    np.testing.assert_allclose(bounded_adjustment(np.array([-2., 0., 2.]), [2., 2., 2.]), [-2.5, 0, 2.5])
    np.testing.assert_allclose(bounded_adjustment(np.array([-2., 2.]), [.1, .1]), [-1.5, 1.5])


def test_gjr_dcc_one_step_update_matches_marginal_formula(returns):
    model = GJRDCC(126).fit(returns[["XOM", "USO", "UNG"]].iloc[:126])
    v = model.variance.copy()
    p = model.parameters.copy()
    residual = returns[["XOM", "USO", "UNG"]].iloc[126].to_numpy() * 100 - model.means
    expected = p[0] + (p[1] + p[2] * (residual < 0)) * residual**2 + p[3] * v
    model.update(returns.index[126], returns[["XOM", "USO", "UNG"]].iloc[126])
    np.testing.assert_allclose(model.variance, expected)
    assert np.linalg.eigvalsh(model.covariance()).min() > 0
