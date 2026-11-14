import numpy as np
from pypfopt.black_litterman import BlackLittermanModel
from stat_core.bl import posterior


SIGMA = np.array([[.0004, .0001], [.0001, .0003]])
PI = np.array([.0002, .0001])
P = np.array([[1., -1.]])
Q = np.array([.001])


def test_high_uncertainty_recovers_prior():
    np.testing.assert_allclose(posterior(SIGMA, PI, P, Q, np.array([[1e8]])), PI, atol=1e-12)


def test_low_uncertainty_recovers_view():
    mu = posterior(SIGMA, PI, P, Q, np.array([[1e-15]]))
    np.testing.assert_allclose(P @ mu, Q, atol=1e-10)


def test_matches_pyportfolioopt():
    omega = np.array([[1e-5]])
    expected = BlackLittermanModel(SIGMA, pi=PI, P=P, Q=Q, omega=omega, tau=.05).bl_returns()
    np.testing.assert_allclose(posterior(SIGMA, PI, P, Q, omega), expected, atol=1e-8, rtol=0)


def test_no_views_equals_prior():
    np.testing.assert_array_equal(posterior(SIGMA, PI), PI)
