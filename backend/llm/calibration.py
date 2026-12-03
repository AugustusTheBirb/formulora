"""Platt scaling hook: y ~ sigmoid(a * logit(p) + b), fitted on (p, outcome) pairs from the
statistical engine's backtests. A small ridge penalty pulls (a, b) toward the identity (1, 0),
because backtest sets here are tiny (tens of events) and unpenalised Platt overfits.

Leave-one-out log loss / Brier are reported for raw vs calibrated, and `use` is set to True
only if calibration improves LOO log loss. apply_calibration() is a no-op unless use=True."""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone

from . import config

EPS = 1e-6


def logit(p: float) -> float:
    p = min(max(p, EPS), 1 - EPS)
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1 / (1 + math.exp(-x))
    e = math.exp(x)
    return e / (1 + e)


def _fit(xs: list[float], ys: list[int], lam: float, iters: int = 50) -> tuple[float, float]:
    a, b = 1.0, 0.0
    for _ in range(iters):
        ga, gb = 2 * lam * (a - 1), 2 * lam * b
        haa, hab, hbb = 2 * lam, 0.0, 2 * lam
        for x, y in zip(xs, ys):
            p = sigmoid(a * x + b)
            r = p - y
            w = p * (1 - p)
            ga += r * x; gb += r
            haa += w * x * x; hab += w * x; hbb += w
        det = haa * hbb - hab * hab
        if abs(det) < 1e-12:
            break
        da = (hbb * ga - hab * gb) / det
        db = (haa * gb - hab * ga) / det
        a, b = a - da, b - db
        if abs(da) + abs(db) < 1e-9:
            break
    return a, b


def _logloss(p: float, y: int) -> float:
    p = min(max(p, EPS), 1 - EPS)
    return -(y * math.log(p) + (1 - y) * math.log(1 - p))


def fit_platt(pairs, horizon: str = "default", lam: float = 1.0, save: bool = True,
              path=None) -> dict:
    """pairs: iterable of (p, outcome) with outcome in {0,1}. Returns the params dict and, if
    save, merges it into calibration.json under `horizon`."""
    pairs = [(float(p), int(bool(y))) for p, y in pairs]
    if len(pairs) < 3:
        raise ValueError("need at least 3 (p, outcome) pairs")
    xs = [logit(p) for p, _ in pairs]
    ys = [y for _, y in pairs]
    a, b = _fit(xs, ys, lam)
    raw_ll = raw_br = cal_ll = cal_br = 0.0
    for i in range(len(pairs)):
        ai, bi = _fit(xs[:i] + xs[i + 1:], ys[:i] + ys[i + 1:], lam)
        q = sigmoid(ai * xs[i] + bi)
        p, y = pairs[i]
        raw_ll += _logloss(p, y); raw_br += (p - y) ** 2
        cal_ll += _logloss(q, y); cal_br += (q - y) ** 2
    n = len(pairs)
    params = {"a": round(a, 6), "b": round(b, 6), "n": n, "lam": lam,
              "loo": {"raw_logloss": round(raw_ll / n, 5), "cal_logloss": round(cal_ll / n, 5),
                      "raw_brier": round(raw_br / n, 5), "cal_brier": round(cal_br / n, 5)},
              "use": cal_ll < raw_ll,
              "fitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    if save:
        p = path or config.CALIBRATION_PATH
        try:
            data = json.loads(open(p).read())
        except (OSError, ValueError):
            data = {}
        data[horizon] = params
        with open(p, "w") as f:
            json.dump(data, f, indent=2)
    return params


def load_calibration(path=None) -> dict:
    try:
        return json.loads(open(path or config.CALIBRATION_PATH).read())
    except (OSError, ValueError):
        return {}


def apply_calibration(p: float, horizon: str = "default", calib: dict | None = None) -> tuple[float, bool]:
    """Returns (p', applied). Uses the horizon's params, else 'default', only if use=True."""
    calib = load_calibration() if calib is None else calib
    params = calib.get(horizon) or calib.get("default")
    if not params or not params.get("use"):
        return p, False
    return sigmoid(params["a"] * logit(p) + params["b"]), True
