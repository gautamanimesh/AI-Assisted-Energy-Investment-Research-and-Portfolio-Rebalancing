"""Daily covariance estimators. GJR parameters refit monthly, states update daily."""

from dataclasses import dataclass
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.covariance import LedoitWolf


def positive_definite(matrix, floor=1e-12):
    matrix = (np.asarray(matrix) + np.asarray(matrix).T) / 2
    values, vectors = np.linalg.eigh(matrix)
    return (vectors * np.maximum(values, floor)) @ vectors.T


def correlation(q):
    scale = np.sqrt(np.diag(q))
    return positive_definite(q / np.outer(scale, scale))


def ledoit_wolf(history, window=252):
    if len(history) < window:
        raise ValueError(f"Ledoit-Wolf requires {window} observations")
    cov = LedoitWolf().fit(history.iloc[-window:].to_numpy()).covariance_
    return pd.DataFrame(positive_definite(cov), index=history.columns, columns=history.columns)


def _dcc_recursion(z, qbar, a, b, likelihood=False):
    q = qbar.copy()
    loss = 0.0
    for residual in z:
        if likelihood:
            r = correlation(q)
            sign, logdet = np.linalg.slogdet(r)
            if sign <= 0:
                return float("inf"), q
            loss += logdet + residual @ np.linalg.solve(r, residual)
        q = (1 - a - b) * qbar + a * np.outer(residual, residual) + b * q
    return loss / len(z), q  # state for the NEXT observation


@dataclass
class GJRDCC:
    """Two-stage Gaussian DCC QML with Student-t GJR marginal fits.

    Marginal inputs are multiplied by 100 for numerical scaling. Returned
    covariances use decimal daily returns. Optimizer failures stop the run.
    """
    min_history: int = 126

    def fit(self, history):
        from arch import arch_model
        if len(history) < self.min_history:
            raise ValueError("Insufficient GJR-DCC training history")
        z, means, parameters, variances = [], [], [], []
        for name in history.columns:
            fitted = arch_model(history[name] * 100, mean="Constant", vol="GARCH", p=1, o=1, q=1, dist="t", rescale=False).fit(disp="off", show_warning=False)
            if fitted.convergence_flag != 0:
                raise RuntimeError(f"GJR fit did not converge for {name}")
            p = fitted.params
            z.append(np.asarray(fitted.std_resid))
            means.append(p["mu"])
            parameters.append([p["omega"], p["alpha[1]"], p["gamma[1]"], p["beta[1]"]])
            variances.append(fitted.forecast(horizon=1, reindex=False).variance.iloc[-1, 0])
        residuals = np.column_stack(z)
        if not np.isfinite(residuals).all():
            raise RuntimeError("Non-finite standardized GJR residuals")
        qbar = positive_definite(residuals.T @ residuals / len(residuals), 1e-8)
        fit = minimize(lambda ab: _dcc_recursion(residuals, qbar, *ab, likelihood=True)[0],
                       [.02, .95], method="SLSQP", bounds=[(0, .999), (0, .999)],
                       constraints=[{"type": "ineq", "fun": lambda ab: .999 - ab.sum()}],
                       options={"maxiter": 150, "ftol": 1e-8})
        if not fit.success or fit.x.sum() >= 1:
            raise RuntimeError(f"DCC fit failed: {fit.message}")
        self.a, self.b = fit.x
        self.qbar = qbar
        self.q = _dcc_recursion(residuals, qbar, *fit.x)[1]
        self.variance = np.asarray(variances)
        self.means = np.asarray(means)
        self.parameters = np.asarray(parameters).T
        self.columns = history.columns
        self.last_at = history.index[-1]
        self.fit_at = self.last_at
        self.refit_count = getattr(self, "refit_count", 0) + 1
        return self

    def update(self, timestamp, values):
        if timestamp <= self.last_at:
            raise ValueError("DCC updates must advance in time")
        residual = np.asarray(values) * 100 - self.means
        z = residual / np.sqrt(self.variance)
        self.q = (1 - self.a - self.b) * self.qbar + self.a * np.outer(z, z) + self.b * self.q
        omega, alpha, gamma, beta = self.parameters
        self.variance = np.maximum(omega + (alpha + gamma * (residual < 0)) * residual**2 + beta * self.variance, 1e-12)
        self.last_at = timestamp

    def covariance(self):
        scale = np.sqrt(self.variance) / 100
        matrix = positive_definite(correlation(self.q) * np.outer(scale, scale))
        return pd.DataFrame(matrix, index=self.columns, columns=self.columns)


def gjr_dcc_path(history, min_history=126, start=None):
    """Covariances indexed by decision time, forecasting the next observation.

    The model is refitted from scratch on all history at the first session of each month and
    only updated within it. So a path that begins at the first session of ``start``'s month
    gives exactly the same covariances from there on, without refitting every earlier month.
    """
    model = GJRDCC(min_history)
    first = min_history - 1
    if start is not None:
        stamp = pd.Timestamp(start)
        stamp = stamp.tz_convert(history.index.tz) if stamp.tzinfo else stamp.tz_localize(history.index.tz)
        first = max(first, int(history.index.searchsorted(stamp.normalize().replace(day=1))))
    for i in range(first, len(history)):
        stamp = history.index[i]
        if i == first or (stamp.year, stamp.month) != (model.fit_at.year, model.fit_at.month):
            model.fit(history.iloc[:i + 1])
        else:
            model.update(stamp, history.iloc[i].to_numpy())
        yield stamp, model.covariance()


def gjr_dcc_covariance(history, min_history=126):
    result = None
    for _, result in gjr_dcc_path(history, min_history):
        pass
    if result is None:
        raise ValueError("Insufficient GJR-DCC observations")
    return result
