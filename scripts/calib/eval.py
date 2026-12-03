"""Calibration harness for the Banwatch forecast engine.

Rolling origins every 6 months 2018-01..2025-07. Dev = origins < 2024-01, hold-out = origins >= 2024-01.
For each origin: substances with >=1 visible stage, not yet banned, legally fixed dates excluded.
Outcome = ban applies in (origin, origin+h].

Candidates are fitted strictly point-in-time: at origin t a model is trained on "pseudo-origin" rows
o' (monthly) whose label window has closed (o'+h <= t), using only stages known at o'. Act-grouped:
when scoring a substance from act A, every event of act A is removed from the training set.

Run: .venv-calib/bin/python scripts/calib/eval.py [--worst]
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.forecast import (BAN_OUTCOMES, LeadModel, add_months, forecast, known_stages,  # noqa: E402
                          stages_from_event)
from app import hazard  # noqa: E402

TODAY = date(2026, 12, 3)
HS = (12, 24, 36)
ORIGINS = [date(y, m, 1) for y in range(2018, 2026) for m in (1, 7)]
HOLDOUT_FROM = date(2024, 1, 1)
PSEUDO = [date(y, m, 1) for y in range(2011, 2026) for m in range(1, 13)]


def act_group(ev: dict) -> str:
    a = ev.get("act") or ev.get("substance_id")
    m = re.search(r"TBT/N/EU/\d+|\d{4}/\d+|No \d+/\d{4}", a)
    return m.group(0) if m else a


def load():
    ev = json.loads((ROOT / "data/history.json").read_text())["events"]
    out = []
    for e in ev:
        if str(e.get("status") or "").startswith("pending"):
            continue
        st = stages_from_event(e)
        if not st:
            continue
        is_ban = (e.get("outcome") or "").lower() in BAN_OUTCOMES
        ban = st.get("ban_applies") if is_ban else None
        if is_ban and ban is None:
            continue
        out.append({"ev": e, "st": st, "ban": ban, "grp": act_group(e), "route": e.get("route"),
                    "resolved": ban if is_ban else max(st.values()), "id": e["substance_id"]})
    return ev, out


_models: dict = {}


def base_model(raw, o):
    if o not in _models:
        _models[o] = LeadModel.from_history(raw, as_of=o)
    return _models[o]


def make_rows(raw, events, origins):
    """One row per (origin, event) eligible at that origin. Features use only stages known at origin."""
    rows = []
    for o in origins:
        m = base_model(raw, o)
        for x in events:
            if x["resolved"] <= o:
                continue
            vis = known_stages(x["st"], o)
            if not vis or "ban_applies" in vis:
                continue
            fc = forecast(vis, o, m, route=x["route"])
            r = {"o": o, "id": x["id"], "grp": x["grp"], "route": fc["route"], "stage": fc["stage"],
                 "vis": vis, "e": fc.get("months_since_stage", 0.0),
                 "base": {h: fc[f"p_ban_{h}m"] for h in HS}}
            for h in HS:
                r[f"y{h}"] = int(bool(x["ban"] and o < x["ban"] <= add_months(o, h)))
            r["vis"], r["stg"], r["align"] = vis, fc["stage"], m.alignment()[0]
            r["x"] = {h: hazard.features(vis, o, h, fc["route"], r["base"][h]) for h in HS}
            rows.append(r)
    return rows


# ----------------------------------------------------------------------------- learners
def fit_logit(X, y, lam=1.0, iters=30):
    X = np.asarray(X, float); y = np.asarray(y, float)
    w = np.zeros(X.shape[1])
    R = lam * np.eye(X.shape[1]); R[0, 0] = 1e-6   # don't penalise intercept
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(X @ w, -30, 30)))
        g = X.T @ (p - y) + R @ w
        H = (X * (p * (1 - p))[:, None]).T @ X + R
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    return w


def lg(p):
    p = min(max(p, 1e-3), 1 - 1e-3)
    return math.log(p / (1 - p))


def sig(z):
    return 1 / (1 + math.exp(-z))


def candidates(train, test_rows, h, km_train=None):
    """Return {name: [p per test row]} for one (origin, horizon, held-out act) fold."""
    out = {"baseline": [r["base"][h] for r in test_rows]}
    out["km"] = [hazard.km_probs(r["vis"], r["o"], r["route"], r["stg"], km_train, r["base"], r["align"],
                                 hs=(h,))[h] for r in test_rows]
    out["atp_rule"] = [hazard.km_probs(r["vis"], r["o"], r["route"], r["stg"], [], r["base"], r["align"],
                                       hs=(h,))[h] for r in test_rows]
    def _a(r):
        return hazard.align_rate(km_train, r["o"], hazard.exemption_flag(r["vis"], r["route"]))
    out["atp_excl"] = [hazard.km_probs(r["vis"], r["o"], r["route"], r["stg"], [], r["base"], _a(r),
                                       hs=(h,))[h] *
                       (1.0 if not hazard.exemption_flag(r["vis"], r["route"]) or r["vis"].get("clp_atp_applies") else 0.5)
                       for r in test_rows]
    out["struct"] = [hazard.km_probs(r["vis"], r["o"], r["route"], r["stg"], [], r["base"], _a(r),
                                     hs=(h,), resid=0.5)[h] for r in test_rows]
    sm = []
    for r, ps in zip(test_rows, out["struct"]):
        v = hazard.semi_markov_rac(r["vis"], r["o"], km_train, h, _a(r), r["base"][h])
        sm.append(ps if v is None else v)
    out["struct+sm"] = sm
    # shipped variant: semi-Markov for 12/24 months, stage model at 36 months, cumulative probs kept monotone
    if h < 36:
        out["ship"] = []
        for r, ps in zip(test_rows, out["baseline"]):
            v = hazard.semi_markov_rac(r["vis"], r["o"], km_train, h, _a(r), r["base"][h])
            out["ship"].append(ps if v is None else v)
    else:
        ship = []
        for r, ps in zip(test_rows, out["baseline"]):
            v = hazard.semi_markov_rac(r["vis"], r["o"], km_train, 24, _a(r), r["base"][24])
            ship.append(ps if v is None else max(ps, v))
        out["ship"] = ship
    out["struct+sm/2"] = [0.5 * a + 0.5 * b for a, b in zip(sm, out["struct"])]
    out["struct_noflag"] = [hazard.km_probs(r["vis"], r["o"], r["route"], r["stg"], [], r["base"],
                                            hazard.align_rate(km_train, r["o"], False), hs=(h,), resid=0.5)[h]
                            for r in test_rows]
    out["struct+km"] = [hazard.km_probs(r["vis"], r["o"], r["route"], r["stg"], km_train, r["base"], _a(r),
                                        hs=(h,), resid=0.5)[h] for r in test_rows]
    out["km+base"] = [0.5 * a + 0.5 * b for a, b in zip(out["km"], out["baseline"])]
    out["atp+km+base"] = [0.5 * a + 0.5 * b for a, b in zip(out["km"], out["atp_rule"])]
    ytr = [r[f"y{h}"] for r in train]
    if len(train) < 30 or sum(ytr) < 3:
        for k in ("platt", "hazard_lr", "hazard_lr_nobase", "analog", "ens"):
            out[k] = out["baseline"]
        return out
    # Platt recalibration of the baseline
    Xp = [[1.0, lg(r["base"][h])] for r in train]
    w = fit_logit(Xp, ytr, lam=0.1)
    out["platt"] = [sig(w[0] + w[1] * lg(r["base"][h])) for r in test_rows]
    # discrete-time hazard logistic on structural features (+ base logit)
    for name, use_base in (("hazard_lr", True), ("hazard_lr_nobase", False)):
        X = [hazard.vec(r["x"][h], use_base) for r in train]
        w = fit_logit(X, ytr, lam=1.0)
        out[name] = [sig(float(np.dot(w, hazard.vec(r["x"][h], use_base)))) for r in test_rows]
    # analog / empirical-cell model
    cells = defaultdict(lambda: [0, 0]); grp = defaultdict(lambda: [0, 0])
    for r in train:
        c = hazard.cell(r["x"][h]); cells[c][0] += r[f"y{h}"]; cells[c][1] += 1
        grp[c[:2]][0] += r[f"y{h}"]; grp[c[:2]][1] += 1
    tot = sum(ytr) / len(ytr)
    an = []
    for r in test_rows:
        c = hazard.cell(r["x"][h]); gk, gn = grp[c[:2]]
        pg = (gk + 2 * tot) / (gn + 2)
        k, n = cells[c]
        an.append((k + 4 * pg) / (n + 4))
    out["analog"] = an
    out["ens"] = [sig(0.5 * lg(a) + 0.5 * lg(b)) for a, b in zip(out["hazard_lr"], an)]
    Xk = [[1.0, lg(p)] for p in [hazard.km_probs(r["vis"], r["o"], r["route"], r["stg"], km_train, r["base"],
                                                  r["align"], hs=(h,))[h] for r in train]] if False else None
    return out


def metrics(ps, ys):
    n = len(ys)
    if not n:
        return None
    ps = np.clip(np.asarray(ps, float), 1e-3, 1 - 1e-3); ys = np.asarray(ys, float)
    br = float(((ps - ys) ** 2).mean()); base = ys.mean()
    clim = float(((base - ys) ** 2).mean())
    ll = float(-(ys * np.log(ps) + (1 - ys) * np.log(1 - ps)).mean())
    bins = []
    for lo in np.arange(0, 1, 0.1):
        msk = (ps >= lo) & (ps < lo + 0.1 + (1e-9 if lo >= 0.9 else 0))
        if msk.sum():
            bins.append({"lo": round(float(lo), 1), "n": int(msk.sum()), "pred": round(float(ps[msk].mean()), 3),
                         "obs": round(float(ys[msk].mean()), 3)})
    return {"n": n, "base": round(float(base), 3), "brier": round(br, 4), "clim": round(clim, 4),
            "bss": round(1 - br / clim, 3) if clim else None, "logloss": round(ll, 4), "bins": bins}


WORST = "struct"


def main():
    raw, events = load()
    print(f"{len(events)} resolved events, {len({e['grp'] for e in events})} act groups", file=sys.stderr)
    test = make_rows(raw, events, ORIGINS)
    pseudo = make_rows(raw, events, PSEUDO)
    print(f"{len(test)} eval rows, {len(pseudo)} pseudo-origin rows", file=sys.stderr)
    preds = defaultdict(dict)   # (h) -> name -> list aligned to evaluated rows
    scored = {h: [] for h in HS}
    for h in HS:
        for o in ORIGINS:
            here = [r for r in test if r["o"] == o]
            if not here:
                continue
            avail = [r for r in pseudo if add_months(r["o"], h) <= o]   # label window closed by origin
            for g in sorted({r["grp"] for r in here}):
                tr = [r for r in avail if r["grp"] != g]               # act-grouped exclusion
                te = [r for r in here if r["grp"] == g]
                c = candidates(tr, te, h, [x for x in events if x["grp"] != g])
                for k, v in c.items():
                    preds[h].setdefault(k, []).extend(v)
                scored[h].extend(te)
    res = {}
    for h in HS:
        rows = scored[h]
        for split in ("dev", "holdout", "dev_obs", "all_obs"):
            def keep(r):
                obs_ok = add_months(r["o"], h) <= TODAY
                if split == "dev":
                    return r["o"] < HOLDOUT_FROM
                if split == "holdout":
                    return r["o"] >= HOLDOUT_FROM
                if split == "dev_obs":
                    return r["o"] < HOLDOUT_FROM and obs_ok
                return obs_ok
            idx = [i for i, r in enumerate(rows) if keep(r)]
            ys = [rows[i][f"y{h}"] for i in idx]
            for k, v in preds[h].items():
                res.setdefault(k, {}).setdefault(split, {})[h] = metrics([v[i] for i in idx], ys)
    print(f"{'model':18s} {'split':8s} " + " ".join(f"{h}m Brier/LL/BSS".rjust(24) for h in HS))
    for k in res:
        for split in ("all_obs", "dev", "holdout"):
            cells = []
            for h in HS:
                m = res[k][split][h]
                cells.append(f"{m['n']:5d} {m['brier']:.3f}/{m['logloss']:.3f}/{m['bss']:+.2f}" if m else "-")
            print(f"{k:18s} {split:8s} " + " ".join(c.rjust(24) for c in cells))
    out = ROOT / "scripts/calib/results.json"
    out.write_text(json.dumps(res, indent=1, default=str))
    if "--worst" in sys.argv:
        for h in (12, 24):
            rows = scored[h]
            errs = sorted(range(len(rows)), key=lambda i: -(abs(preds[h][WORST][i] - rows[i][f"y{h}"]) - abs(preds[h]["baseline"][i] - rows[i][f"y{h}"])) if rows[i]["o"] >= HOLDOUT_FROM else 0)[:15]
            print(f"\nworst {WORST} @ {h}m")
            for i in errs:
                r = rows[i]
                print(r["o"], r["id"][:30], r["route"], r["stage"], round(r["e"]), "y", r[f"y{h}"],
                      "base", r["base"][h], "ens", round(preds[h][WORST][i], 3))


if __name__ == "__main__":
    main()
