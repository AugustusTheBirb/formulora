"""Regenerate docs/calibration/calibration.json: rolling-origin reliability for the current engine and,
as "before", the engine at f1a0e51 (scripts/calib/forecast_before.py). Pure point-in-time backtest
(app.backtest.run_backtest); act-grouped CV / hold-out scores come from scripts/calib/eval.py."""
import importlib.util
import json
import math
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
import app.backtest as bt  # noqa: E402
from app.forecast import add_months  # noqa: E402

TODAY = date(2026, 12, 3)
ORIGINS = [date(y, m, 1) for y in range(2018, 2026) for m in (1, 7)]
HOLD = date(2024, 1, 1)
EV = json.loads((ROOT / "data/history.json").read_text())["events"]


def act(r):
    a = r.get("act") or r["substance_id"]
    m = re.search(r"TBT/N/EU/\d+|\d{4}/\d+|No \d+/\d{4}", a)
    return m.group(0) if m else a


def wilson(k, n, z=1.645):
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; w = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - w), 3), round(min(1, c + w), 3)]


def rows():
    out = []
    for o in ORIGINS:
        for p in bt.run_backtest(EV, o, today=TODAY)["predictions"]:
            if p["legally_fixed"] or p["stage"] is None:
                continue
            p["origin"] = o
            out.append(p)
    return out


def summarise(rs):
    res = {}
    for h in (12, 24, 36):
        r = [x for x in rs if add_months(x["origin"], h) <= TODAY]
        ps = [x[f"p_ban_{h}m"] for x in r]; ys = [int(x[f"actual_{h}m"]) for x in r]
        n = len(r); base = sum(ys) / n
        bins = []
        for i in range(10):
            lo = i / 10
            idx = [j for j, p in enumerate(ps) if lo <= p < lo + 0.1 or (i == 9 and p >= 1)]
            if idx:
                k = sum(ys[j] for j in idx)
                bins.append({"lo": lo, "n": len(idx), "pred": round(sum(ps[j] for j in idx) / len(idx), 3),
                             "obs": round(k / len(idx), 3), "ci": wilson(k, len(idx)),
                             "acts": len({act(r[j]) for j in idx}), "subs": len({r[j]["substance_id"] for j in idx})})
        cl = lambda p: min(max(p, 1e-3), 1 - 1e-3)  # noqa: E731
        res[str(h)] = {"n": n, "subs": len({x["substance_id"] for x in r}), "acts": len({act(x) for x in r}),
                       "brier": round(sum((p - y) ** 2 for p, y in zip(ps, ys)) / n, 3),
                       "clim": round(sum((base - y) ** 2 for y in ys) / n, 3), "base": round(base, 3),
                       "logloss": round(-sum(y * math.log(cl(p)) + (1 - y) * math.log(1 - cl(p)) for p, y in zip(ps, ys)) / n, 3),
                       "bins": bins}
    return res


new = summarise(rows())
spec = importlib.util.spec_from_file_location("app.forecast_before", ROOT / "scripts/calib/forecast_before.py")
old_mod = importlib.util.module_from_spec(spec); sys.modules[spec.name] = old_mod; spec.loader.exec_module(old_mod)
bt.LeadModel, bt.forecast, bt.known_stages = old_mod.LeadModel, old_mod.forecast, old_mod.known_stages
old = summarise(rows())
cand = json.loads((ROOT / "scripts/calib/results_candidates.json").read_text())   # scored against the f1a0e51 engine
fin = json.loads((ROOT / "scripts/calib/results_final.json").read_text())        # scored with the shipped engine
pick = [("before (f1a0e51)", cand, "baseline"), ("Platt recalibration", cand, "platt"),
        ("hazard logistic", cand, "hazard_lr"), ("analog cells", cand, "analog"),
        ("Kaplan-Meier leads", cand, "km"), ("CLP-date rule", cand, "struct"),
        ("CLP-date rule + semi-Markov RAC (shipped)", fin, "ship")]
ev = {name: {sp: {h: {m: src[k][sp][h][m] for m in ("n", "brier", "logloss", "bss")} for h in ("12", "24", "36")}
             for sp in ("dev", "holdout")} for name, src, k in pick}
out = {**new, "before": old, "eval": ev,
       "method": "Rolling origins every 6 months 2018-01..2025-07; scores by act-grouped, point-in-time CV "
                 "(dev origins < 2024-01) and an untouched-by-fitting hold-out (origins >= 2024-01)."}
(ROOT / "docs/calibration/calibration.json").write_text(json.dumps(out, indent=1))
for h in ("12", "24", "36"):
    print(h, "before", old[h]["brier"], old[h]["logloss"], "after", new[h]["brier"], new[h]["logloss"], new[h]["n"])
