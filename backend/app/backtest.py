"""Backtest: pretend it is `as_of`, forecast every historical substance using only what was
knowable then, and score against what actually happened afterwards."""
from __future__ import annotations

from datetime import date

from .forecast import (BAN_OUTCOMES, HORIZONS, LeadModel, add_months, forecast, known_stages,
                       months_between, parse_date, stages_from_event)

BINS = [(0.0, 0.1), (0.1, 0.3), (0.3, 0.5), (0.5, 0.7), (0.7, 0.9), (0.9, 1.0001)]


def score(rows: list[dict], threshold: float) -> dict:
    metrics = {}
    for h in HORIZONS:
        obs = [r for r in rows if r[f"actual_{h}m"] is not None]
        if not obs:
            metrics[f"{h}m"] = {"n": 0, "note": "horizon extends past today; not yet observable"}
            continue
        ps = [r[f"p_ban_{h}m"] for r in obs]
        ys = [1.0 if r[f"actual_{h}m"] else 0.0 for r in obs]
        n = len(obs)
        brier = sum((p - y) ** 2 for p, y in zip(ps, ys)) / n
        base = sum(ys) / n
        brier_clim = sum((base - y) ** 2 for y in ys) / n
        pos = [(p, y) for p, y in zip(ps, ys) if y == 1]
        hits = sum(1 for p, y in pos if p >= threshold)
        fa = sum(1 for p, y in zip(ps, ys) if y == 0 and p >= threshold)
        calib = []
        for lo, hi in BINS:
            b = [(p, y) for p, y in zip(ps, ys) if lo <= p < hi]
            if b:
                calib.append({"bin": f"{lo:.1f}-{min(hi, 1):.1f}", "n": len(b),
                              "mean_predicted": round(sum(p for p, _ in b) / len(b), 3),
                              "observed_rate": round(sum(y for _, y in b) / len(b), 3)})
        metrics[f"{h}m"] = {
            "n": n, "n_banned": len(pos), "base_rate": round(base, 3),
            "hits": hits, "misses": len(pos) - hits, "false_alarms": fa,
            "hit_rate": round(hits / len(pos), 3) if pos else None,
            "precision": round(hits / (hits + fa), 3) if (hits + fa) else None,
            "brier": round(brier, 4), "brier_climatology": round(brier_clim, 4),
            "brier_skill": round(1 - brier / brier_clim, 3) if brier_clim > 0 else None,
            "calibration": calib}

    return metrics


def _sample_bias(events: list[dict], rows: list[dict], m: dict) -> dict:
    realised = [e for e in events if not str(e.get("status") or "").startswith("pending")]
    n_ban = sum((e.get("outcome") or "").lower() in BAN_OUTCOMES for e in realised)
    n_neg = len(realised) - n_ban
    share = n_ban / len(realised) if realised else None
    m24 = m.get("24m", {})
    fa = [r for r in rows if not r["legally_fixed"] and r["p_ban_24m"] >= 0.5 and not r["actual_24m"]]
    fa_timing = sum(r["outcome"] in BAN_OUTCOMES for r in fa)
    return {"n_history_events": len(realised), "n_ending_in_ban": n_ban, "n_negatives": n_neg,
            "share_ending_in_ban": round(share, 3) if share is not None else None,
            "negatives_are": "Art. 15 exemptions (CMR kept with limits instead of banned)",
            "n_predictions_with_negative_outcome": sum(r["outcome"] not in BAN_OUTCOMES for r in rows),
            "precision_24m": m24.get("precision"), "false_alarms_24m": len(fa),
            "false_alarms_24m_ban_came_later": fa_timing,
            "note": (f"{share:.0%} of the historical sample ended in a ban, because the history was built from adopted "
                     "acts: substances that entered the pipeline and then stalled, or got a 'safe' SCCS opinion without "
                     "any measure, are mostly missing. Precision here is therefore an upper bound; in the live "
                     "pipeline more signals will fizzle out than this sample suggests. "
                     f"Of {len(fa)} false alarms at 24 months, {fa_timing} were timing errors (the ban came, after the horizon).") if share is not None else None}


def run_backtest(events: list[dict], as_of: date, today: date | None = None, threshold: float = 0.5) -> dict:
    today = today or date.today()
    # Model trained ONLY on events resolved by as_of, using only their stage dates <= as_of.
    model = LeadModel.from_history(events, as_of=as_of)
    rows = []
    for ev in events:
        if str(ev.get("status") or "").startswith("pending"):
            continue                                   # outcome not yet realised -> cannot be scored
        st = stages_from_event(ev)
        if not st:
            continue
        is_ban = (ev.get("outcome") or "").lower() in BAN_OUTCOMES
        ban_d = st.get("ban_applies") if is_ban else None
        if is_ban and ban_d is None:
            continue
        resolved = ban_d if is_ban else max(st.values())
        if resolved <= as_of:
            continue                                   # already resolved -> in training set, not a prediction
        visible = known_stages(st, as_of)              # LEAKAGE GATE
        fc = forecast(visible, as_of, model, route=ev.get("route"))
        row = {"substance_id": ev.get("substance_id"), "name": ev.get("name"), "route": ev.get("route"),
               "outcome": ev.get("outcome"), "act": ev.get("act"),
               "actual_ban_date": ban_d.isoformat() if ban_d else None,
               "visible_stages": {k: v.isoformat() for k, v in sorted(visible.items(), key=lambda x: x[1])},
               "stage": fc["stage"], "p_ban_12m": fc["p_ban_12m"], "p_ban_24m": fc["p_ban_24m"],
               "p_ban_36m": fc["p_ban_36m"], "expected_date": fc["expected_date"],
               "interval_80": fc["interval_80"], "risk": fc["risk"], "method": fc["method"],
               "reason": fc["reason"]}
        row["legally_fixed"] = fc["method"] == "legally_fixed"
        for h in HORIZONS:
            # history events are resolved (ban date fixed in an adopted act, or exemption), so the
            # outcome at every horizon is determined even when as_of + h is after today.
            row[f"actual_{h}m"] = bool(ban_d and as_of < ban_d <= add_months(as_of, h))
        if ban_d and fc["expected_date"]:
            exp = parse_date(fc["expected_date"])
            row["date_error_months"] = round(months_between(ban_d, exp), 1)
            lo, hi = (parse_date(x) for x in fc["interval_80"])
            row["in_interval_80"] = bool(lo <= ban_d.replace(day=1) <= hi)
        rows.append(row)

    metrics = score(rows, threshold)
    fc_rows = [r for r in rows if r["method"] != "legally_fixed"]
    metrics_forecast = score(fc_rows, threshold)
    banned = [r for r in fc_rows if r.get("date_error_months") is not None]   # forecast-only
    date_acc = ({"n": len(banned),
                 "median_abs_error_months": round(sorted(abs(r["date_error_months"]) for r in banned)[len(banned) // 2], 1),
                 "coverage_80": round(sum(r["in_interval_80"] for r in banned) / len(banned), 3)} if banned else None)

    headline = [r for r in rows if (r.get("act") and "Omnibus VIII" in r["act"]) or r["actual_ban_date"] == "2026-05-01"]
    hl = None
    if headline:
        hl = {"case": "Omnibus VIII bans applying 1 May 2026",
              "n": len(headline),
              "n_legally_fixed_at_as_of": sum(r["method"] == "legally_fixed" for r in headline),
              "n_no_signal_at_as_of": sum(r["stage"] is None for r in headline),
              "flagged_likely_or_imminent": sum(r["risk"] in ("likely", "imminent") for r in headline),
              "mean_p_ban_24m": round(sum(r["p_ban_24m"] for r in headline) / len(headline), 3),
              "mean_p_ban_36m": round(sum(r["p_ban_36m"] for r in headline) / len(headline), 3),
              "substances": [{k: r[k] for k in ("name", "stage", "p_ban_24m", "p_ban_36m", "expected_date",
                                               "interval_80", "actual_ban_date")} for r in headline]}

    return {"as_of": as_of.isoformat(), "evaluated_on": today.isoformat(), "threshold": threshold,
            "model": {"trained_on": model.source, "n_training_events": model.n_events},
            "n_predictions": len(rows), "n_legally_fixed": len(rows) - len(fc_rows),
            "metrics_forecast_only": metrics_forecast,   # excludes cases whose ban date was already set in law
            "metrics": metrics, "date_accuracy": date_acc, "headline": hl,
            "predictions": sorted(rows, key=lambda r: -r["p_ban_24m"]),
            "sample": _sample_bias(events, rows, metrics_forecast),
            "caveats": [
                "history.json contains substances that were eventually regulated (plus known exemptions); "
                "substances that stalled are under-represented, so precision is optimistic.",
                "Lead times are fitted only on events resolved by as_of (short-lead bias when few are resolved).",
                "Applies-dates count as known from the adoption date of the act that fixes them."]}
