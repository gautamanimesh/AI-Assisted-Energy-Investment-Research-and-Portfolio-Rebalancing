"""Black-Litterman posterior, consistently in daily excess-return units."""

import numpy as np


def equilibrium_returns(covariance, reference_weights, risk_aversion=2.5):
    return risk_aversion * np.asarray(covariance) @ np.asarray(reference_weights)


def posterior(covariance, prior, p=None, q=None, omega=None, tau=.05):
    sigma, pi = np.asarray(covariance), np.asarray(prior)
    if sigma.shape != (len(pi), len(pi)) or not np.isfinite(sigma).all() or not np.isfinite(pi).all() or tau <= 0:
        raise ValueError("Invalid prior, covariance or tau")
    if not np.allclose(sigma, sigma.T) or np.linalg.eigvalsh(sigma).min() <= 0:
        raise ValueError("Covariance must be symmetric positive definite")
    if p is None or len(p) == 0:
        return pi.copy()
    p, q = np.asarray(p), np.asarray(q)
    if p.shape != (len(q), len(pi)) or not np.isfinite(p).all() or not np.isfinite(q).all():
        raise ValueError("Invalid view matrix or returns")
    scaled = tau * sigma
    omega = np.diag(np.diag(p @ scaled @ p.T)) if omega is None else np.asarray(omega)
    if omega.shape != (len(q), len(q)) or not np.isfinite(omega).all() or not np.allclose(omega, omega.T) or np.linalg.eigvalsh(omega).min() <= 0:
        raise ValueError("Omega must be symmetric positive definite")
    # Algebraically equal to the precision formula; avoids explicit inverses.
    return pi + scaled @ p.T @ np.linalg.solve(p @ scaled @ p.T + omega, q - p @ pi)
