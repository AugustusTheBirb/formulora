"""Structural features for the discrete-time hazard / recalibration layer (pure Python, no numpy).

Every feature is computed from stages *known* on the origin date only.
"""
from __future__ import annotations

import math
from datetime import date

from .forecast import add_months, months_between

GROUPS = ("cmr_early", "cmr_rac", "cmr_atp", "cmr_wto", "sccs_early", "sccs_final", "sccs_wto", "reach")
_WTO = ("wto_notified", "committee_vote", "omnibus_adopted", "omnibus_published", "reach_restriction_adopted")


def stage_group(vis: dict, route: str) -> tuple[str, date | None]:
    """(group, date of the stage that defines the group)."""
    def last(*ks):
        ds = [vis[k] for k in ks if k in vis]
        return max(ds) if ds else None
    if route == "reach_restriction":
        return "reach", max(vis.values())
    w = last(*_WTO)
    if route == "cmr_art15":
        if w:
            return "cmr_wto", w
        a = last("clp_atp_adopted", "clp_atp_published", "clp_atp_draft_notified")
        if a:
            return "cmr_atp", a
        r = last("rac_opinion")
        if r:
            return "cmr_rac", r
        return "cmr_early", max(vis.values())
    if w:
        return "sccs_wto", w
    f = last("sccs_final", "no_defence")
    if f:
        return "sccs_final", f
    return "sccs_early", max(vis.values())


def features(vis: dict, o: date, h: int, route: str, base_p: float) -> dict:
    g, d = stage_group(vis, route)
    e = max(0.0, months_between(d, o)) if d else 0.0
    ap = vis.get("clp_atp_applies") if route == "cmr_art15" else None
    return {"g": g, "e": e,
            "ap_in": int(bool(ap and o < ap <= add_months(o, h))),
            "ap_after": int(bool(ap and ap > add_months(o, h))),
            "ap_past": int(bool(ap and ap <= o)),
            "base": base_p}


def _lg(p: float) -> float:
    p = min(max(p, 1e-3), 1 - 1e-3)
    return math.log(p / (1 - p))


def vec(x: dict, use_base: bool = True) -> list[float]:
    le = math.log1p(x["e"])
    v = [1.0] + [1.0 if x["g"] == g else 0.0 for g in GROUPS]
    v += [le, le * (x["g"] == "cmr_rac"), le * (x["g"] == "sccs_final"), le * (x["g"] == "cmr_wto"),
          x["ap_in"], x["ap_after"], x["ap_past"]]
    if use_base:
        v.append(_lg(x["base"]))
    return v


def ebucket(e: float) -> int:
    return 0 if e < 6 else 1 if e < 12 else 2 if e < 24 else 3 if e < 36 else 4


def cell(x: dict) -> tuple:
    ap = "in" if x["ap_in"] else "after" if x["ap_after"] else "past" if x["ap_past"] else "none"
    return (x["g"], ap, ebucket(x["e"]))


# ----------------------------------------------------------------------------- censored (Kaplan-Meier) lead model
def km_survival(obs: list[tuple[float, bool]]):
    """obs = [(time, is_event)]. Returns (times, S) step function (S after each event time) and n."""
    obs = sorted(obs)
    n = len(obs)
    at_risk, s, ts, ss = n, 1.0, [], []
    i = 0
    while i < n:
        t = obs[i][0]
        d = c = 0
        while i < n and obs[i][0] == t:
            d += obs[i][1]; c += not obs[i][1]; i += 1
        if d and at_risk:
            s *= 1 - d / at_risk
            ts.append(t); ss.append(s)
        at_risk -= d + c
    return ts, ss


def _S(ts, ss, t):
    v = 1.0
    for ti, si in zip(ts, ss):
        if ti <= t:
            v = si
        else:
            break
    return v


def km_obs(train: list[dict], route: str, stage: str, o: date) -> list[tuple[float, bool]]:
    """Lead times stage -> ban from every event of this route that had reached `stage` by o.
    Banned by o: event at L. Not banned by o: censored at o - d_stage (exemptions: never banned)."""
    from .forecast import known_stages
    out = []
    for x in train:
        if x["route"] != route:
            continue
        vis = known_stages(x["st"], o)
        d = vis.get(stage)
        if d is None:
            continue
        ban = x["ban"]
        if ban is not None and ban <= o:
            if ban > d:
                out.append((months_between(d, ban), True))
        elif ban is None and x["resolved"] <= o:
            out.append((1e4, False))                   # resolved without a ban
        else:
            out.append((max(0.0, months_between(d, o)), False))
    return out


def km_probs(vis: dict, o: date, route: str, stage: str, train: list[dict], base: dict,
             align: float, min_risk: int = 5, hs=(12, 24, 36), resid: float = 0.25) -> dict:
    """P(ban in (o, o+h]) from a censoring-aware lead distribution, plus the CMR rule that the ban
    applies on the (known) CLP applicability date with probability `align`."""
    out = {}
    d = vis.get(stage)
    obs = km_obs(train, route, stage, o) if d else []
    e = max(0.0, months_between(d, o)) if d else 0.0
    at_risk = sum(1 for t, _ in obs if t > e)
    if obs and at_risk >= min_risk:
        ts, ss = km_survival(obs)
        se = _S(ts, ss, e)
        km = {h: (se - _S(ts, ss, e + h)) / se if se > 1e-9 else 0.0 for h in hs}
        w = at_risk / (at_risk + 5.0)                  # shrink thin risk sets to the baseline
        km = {h: w * km[h] + (1 - w) * base[h] for h in hs}
    else:
        km = dict(base)
    ap = vis.get("clp_atp_applies") if route == "cmr_art15" else None
    for h in hs:
        if ap and ap > o:
            # off-date residual = exemption (never banned) in practice; a small share of base for late bans
            out[h] = align * (1.0 if ap <= add_months(o, h) else 0.0) + (1 - align) * resid * km[h]
        else:
            out[h] = km[h]
    return out


SCCS_STAGES = ("sccs_mandate", "sccs_preliminary", "sccs_final")


def exemption_flag(vis: dict, route: str) -> bool:
    """CMR substance that the SCCS is (re)assessing: the visible trace of an Art. 15 exemption request."""
    return route == "cmr_art15" and any(s in vis for s in SCCS_STAGES)


def align_rate(train: list[dict], o: date, flag: bool, prior=(4.0, 1.0), prior_flag=(1.0, 1.0)) -> float:
    """P(CMR ban applies on the CLP applicability date), learned from CMR events resolved by o,
    separately for substances with / without an SCCS assessment (exemption request) on record."""
    from .forecast import known_stages
    a, b = prior_flag if flag else prior
    for x in train:
        if x["route"] != "cmr_art15" or x["resolved"] > o:
            continue
        vis = known_stages(x["st"], o)
        ap = vis.get("clp_atp_applies")
        # Unflagged substances can still turn out to be exemptions (the SCCS request often surfaces only
        # after the ATP), so the unflagged rate is learned over *all* resolved CMR cases.
        if not ap or (flag and not exemption_flag(vis, "cmr_art15")):
            continue
        hit = x["ban"] is not None and abs((x["ban"] - ap).days) <= 45
        a += hit; b += not hit
    return a / (a + b)


def semi_markov_rac(vis: dict, o: date, train: list[dict], h: int, a: float, base_h: float,
                    min_risk: int = 5) -> float | None:
    """CMR substance with a RAC opinion but no CLP ATP yet: ban = ATP applicability date, so
    P(ban in (o, o+h]) = a * P(L1 + L2 in (e, e+h] | L1 > e), with L1 = RAC -> ATP adoption (Kaplan-Meier,
    censored for RAC opinions still waiting at o) and L2 = ATP adoption -> applicability (known at adoption).
    Both are learned from every CMR case visible at o, not only from resolved bans. None = not applicable."""
    from .forecast import known_stages
    d = vis.get("rac_opinion")
    if d is None or any(k in vis for k in ("clp_atp_adopted", "clp_atp_published", "clp_atp_applies")):
        return None
    e = max(0.0, months_between(d, o))
    obs, l2 = [], []
    for x in train:
        if x["route"] != "cmr_art15":
            continue
        kv = known_stages(x["st"], o)
        r, ad, ap = kv.get("rac_opinion"), kv.get("clp_atp_adopted"), kv.get("clp_atp_applies")
        if ad and ap and ap > ad:
            l2.append(months_between(ad, ap))
        if r is None:
            continue
        if ad:
            if ad > r:
                obs.append((months_between(r, ad), True))
        else:
            obs.append((max(0.0, months_between(r, o)), False))
    at_risk = sum(1 for t, _ in obs if t > e)
    if at_risk < min_risk or len(l2) < 3:
        return None
    ts, ss = km_survival(obs)
    se = _S(ts, ss, e)
    if se <= 1e-9:
        return None
    p, prev = 0.0, 1.0
    for t, s in zip(ts, ss):
        mass, prev = prev - s, s
        if t <= e:
            continue
        p += mass / se * sum(1 for x in l2 if t + x <= e + h) / len(l2)
    tail = (ss[-1] if ss else 1.0) / se          # mass beyond the longest observed wait: fall back
    w = at_risk / (at_risk + 5.0)
    return w * (a * p + tail * base_h) + (1 - w) * base_h
