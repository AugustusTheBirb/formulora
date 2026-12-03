"""Forecast engine: P(EU ban/restriction applies within 12/24/36 months).

Model (see README):
  * A substance's state is the most advanced upstream stage it has reached (anchor stage s, date d_s).
  * From historical events we learn, per (route, stage):
      q   = P(outcome is a ban/restriction | stage reached)          (Beta-Binomial, prior pseudo-counts)
      F   = distribution of lead time L = ban_applies - d_s in months (kernel-smoothed empirical
            distribution in log-space if n >= 10, else a log-normal shrunk towards a documented prior)
  * Conditioning on e = months already elapsed since d_s with no ban yet (Bayes):
      P(ban within h) = q * (F(e+h) - F(e)) / (q * (1 - F(e)) + (1 - q))
  * expected date / 80% interval = quantiles 0.5 / 0.1 / 0.9 of L | L > e (conditional on a ban happening).
  * If an adopted act already fixes ban_applies, the date is legally set: p = 1 from that date.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

DAYS_PER_MONTH = 30.4375

# Canonical stages, ordered by how far along the pipeline they are (rank).
STAGE_RANK = {
    "clh_intention": 1, "sccs_mandate": 1,
    "clh_proposal": 2, "sccs_preliminary": 2,
    "rac_opinion": 3, "sccs_final": 3,
    "clp_atp_adopted": 4,
    "clp_atp_published": 5,
    "wto_notified": 6,
    "clp_atp_applies": 6.5,
    "omnibus_adopted": 7,
    "omnibus_published": 8,
    "ban_applies": 10,
}
ALIASES = {"sccs_opinion": "sccs_final", "sccs_final_opinion": "sccs_final", "rac": "rac_opinion",
           "omnibus_published_oj": "omnibus_published", "clp_atp": "clp_atp_adopted"}
# Stages whose *date* lies in the future but is *known* once another stage happens.
KNOWN_VIA = {"clp_atp_applies": ("clp_atp_adopted", "clp_atp_published"),
             "ban_applies": ("omnibus_adopted", "omnibus_published")}
# "applies" dates are consequences, not signals; they are not used as anchors.
NON_ANCHOR = {"clp_atp_applies", "ban_applies"}
BAN_OUTCOMES = {"annex_ii_ban", "annex_iii_restriction", "reach_restriction", "ban", "restriction"}

STAGE_LABEL = {
    "clh_intention": "an intention to classify (CLH) was registered",
    "clh_proposal": "a harmonised classification (CLH) proposal was submitted",
    "rac_opinion": "ECHA's RAC adopted its classification opinion",
    "clp_atp_adopted": "the Commission adopted the CLP ATP classifying it",
    "clp_atp_published": "the CLP ATP was published in the Official Journal",
    "clp_atp_applies": "the CLP classification became applicable",
    "sccs_mandate": "the Commission mandated an SCCS safety assessment",
    "sccs_preliminary": "the SCCS published a preliminary opinion",
    "sccs_final": "the SCCS published its final opinion",
    "wto_notified": "the draft cosmetics measure was notified to the WTO (TBT)",
    "omnibus_adopted": "the Commission adopted the amending (Omnibus) regulation",
    "omnibus_published": "the amending regulation was published in the Official Journal",
    "ban_applies": "the ban/restriction applies",
}
STAGE_SHORT = {
    "clh_intention": "CLH intention", "clh_proposal": "CLH proposal", "rac_opinion": "RAC opinion",
    "clp_atp_adopted": "CLP ATP adoption", "clp_atp_published": "CLP ATP publication",
    "clp_atp_applies": "CLP applicability", "sccs_mandate": "SCCS mandate",
    "sccs_preliminary": "SCCS preliminary opinion", "sccs_final": "SCCS final opinion",
    "wto_notified": "WTO notification", "omnibus_adopted": "Omnibus adoption",
    "omnibus_published": "Omnibus publication", "ban_applies": "ban date",
}
NEXT_SIGNAL = {
    "clh_intention": "CLH proposal submitted to ECHA, then the RAC opinion (ECHA RAC meeting minutes).",
    "clh_proposal": "RAC opinion on the harmonised classification (ECHA RAC plenary).",
    "rac_opinion": "Commission adopts a CLP ATP including the substance (EUR-Lex delegated regulation).",
    "clp_atp_adopted": "WTO TBT notification of the draft cosmetics 'Omnibus' regulation.",
    "clp_atp_published": "WTO TBT notification of the draft cosmetics 'Omnibus' regulation.",
    "clp_atp_applies": "Omnibus regulation adding it to Annex II (Art. 15 CMR ban).",
    "sccs_mandate": "SCCS preliminary opinion and public consultation.",
    "sccs_preliminary": "SCCS final opinion.",
    "sccs_final": "Commission draft amending Annex II/III, notified to the WTO (TBT).",
    "wto_notified": "Adoption of the amending regulation by the Commission (comitology vote).",
    "omnibus_adopted": "Publication in the Official Journal; then the ban application date.",
    "omnibus_published": "The application date itself; reformulate and sell through stock before it.",
}

# ---------------------------------------------------------------------------------------------
# PRIORS (documented in README). Lead time stage -> ban_applies, log-normal: (median months, sigma)
# and outcome probability q with pseudo-count strength. Used alone when no history exists and
# as shrinkage targets when history is thin.
# ---------------------------------------------------------------------------------------------
PRIOR_LEAD = {
    "clh_intention": (60, 0.45), "clh_proposal": (50, 0.40), "rac_opinion": (36, 0.35),
    "clp_atp_adopted": (20, 0.35), "clp_atp_published": (17, 0.35), "wto_notified": (12, 0.40),
    "omnibus_adopted": (6, 0.50), "omnibus_published": (5, 0.50),
    "sccs_mandate": (48, 0.45), "sccs_preliminary": (36, 0.40), "sccs_final": (26, 0.40),
}
PRIOR_Q = {
    "clh_intention": 0.55, "clh_proposal": 0.65, "rac_opinion": 0.85, "clp_atp_adopted": 0.93,
    "clp_atp_published": 0.94, "wto_notified": 0.95, "omnibus_adopted": 0.99, "omnibus_published": 0.99,
    "sccs_mandate": 0.50, "sccs_preliminary": 0.65, "sccs_final": 0.75,
}
PRIOR_Q_STRENGTH = 4.0      # Beta prior pseudo-observations
PRIOR_LEAD_STRENGTH = 3.0   # log-normal prior pseudo-observations
EMPIRICAL_MIN_N = 10
ROUTE_MIN_N = 3


# ------------------------------------------------------------------ date helpers
def parse_date(x) -> date | None:
    if not x:
        return None
    if isinstance(x, date):
        return x
    s = str(x).strip()
    try:
        if len(s) == 7:
            return date.fromisoformat(s + "-01")
        if len(s) == 4:
            return date(int(s), 7, 1)
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def months_between(a: date, b: date) -> float:
    return (b - a).days / DAYS_PER_MONTH


def add_months(d: date, m: float) -> date:
    return d + timedelta(days=round(m * DAYS_PER_MONTH))


def ym(d: date | None) -> str | None:
    return d.strftime("%Y-%m") if d else None


# ------------------------------------------------------------------ stage helpers
def canon_stage(s: str) -> str | None:
    s = (s or "").strip().lower()
    s = ALIASES.get(s, s)
    return s if s in STAGE_RANK else None


def stages_from_pipeline(pipeline: list[dict]) -> dict[str, date]:
    """substances.json pipeline list -> {stage: earliest date}."""
    out: dict[str, date] = {}
    for p in pipeline or []:
        st, d = canon_stage(p.get("stage")), parse_date(p.get("date"))
        if st and d and (st not in out or d < out[st]):
            out[st] = d
    return out


def stages_from_event(ev: dict) -> dict[str, date]:
    out = {}
    for k, v in (ev.get("stages") or {}).items():
        st, d = canon_stage(k), parse_date(v)
        if st and d:
            out[st] = d
    return out


def known_date(stage: str, stages: dict[str, date]) -> date:
    """When the stage's date became public knowledge (applies-dates are known when the act is adopted)."""
    d = stages[stage]
    srcs = [stages[s] for s in KNOWN_VIA.get(stage, ()) if s in stages]
    return min([d] + srcs)


def known_stages(stages: dict[str, date], as_of: date) -> dict[str, date]:
    """Only stages knowable on as_of. This is the single leakage gate used by the backtest."""
    return {s: d for s, d in stages.items() if known_date(s, stages) <= as_of}


def infer_route(stages: dict, hazard_class: str | None = None, route: str | None = None) -> str:
    if route:
        return route
    if any(s.startswith(("clh_", "rac_", "clp_")) for s in stages):
        return "cmr_art15"
    if any(s.startswith("sccs_") for s in stages):
        return "sccs_art31"
    if hazard_class and re.search(r"(carc|muta|repr)\.?\s*1", hazard_class, re.I):
        return "cmr_art15"
    return "sccs_art31"


# ------------------------------------------------------------------ distributions
def _phi(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


@dataclass
class LeadDist:
    """Lead-time distribution in months, as a mixture of log-normal components in log-space.
    A single component = parametric log-normal; one per sample = kernel-smoothed empirical."""
    centers: list[float]       # log-month centres
    sigma: float
    kind: str                  # "empirical" | "lognormal" | "prior"
    n: int
    samples: list[float] = field(default_factory=list)

    def cdf(self, t: float) -> float:
        if t <= 0:
            return 0.0
        lt = math.log(t)
        return sum(_phi((lt - c) / self.sigma) for c in self.centers) / len(self.centers)

    def quantile_conditional(self, p: float, e: float) -> float:
        """t such that P(L <= t | L > e) = p (bisection in log-space)."""
        fe = self.cdf(e) if e > 0 else 0.0
        target = fe + p * (1.0 - fe)
        lo, hi = max(e, 1e-3), max(e, 1.0) * 2
        while self.cdf(hi) < target and hi < 1e5:
            hi *= 2
        for _ in range(80):
            mid = math.sqrt(lo * hi)
            if self.cdf(mid) < target:
                lo = mid
            else:
                hi = mid
        return hi

    @property
    def median(self) -> float:
        return self.quantile_conditional(0.5, 0.0)


def fit_lead(samples: list[float], stage: str) -> LeadDist:
    samples = [max(0.25, s) for s in samples]
    mu0, s0 = math.log(PRIOR_LEAD.get(stage, (36, 0.5))[0]), PRIOR_LEAD.get(stage, (36, 0.5))[1]
    n = len(samples)
    if n == 0:
        return LeadDist([mu0], s0, "prior", 0, [])
    logs = [math.log(s) for s in samples]
    mean = sum(logs) / n
    if n >= EMPIRICAL_MIN_N:
        sd = math.sqrt(sum((x - mean) ** 2 for x in logs) / (n - 1)) or 0.1
        bw = max(0.08, 1.06 * sd * n ** (-0.2))   # Silverman bandwidth in log-space
        return LeadDist(logs, bw, "empirical", n, sorted(samples))
    k = PRIOR_LEAD_STRENGTH
    mu = (k * mu0 + n * mean) / (k + n)
    var = (k * s0 ** 2 + sum((x - mu) ** 2 for x in logs)) / (k + n)
    return LeadDist([mu], math.sqrt(var), "lognormal", n, sorted(samples))


# ------------------------------------------------------------------ the learned model
@dataclass
class StageStats:
    leads: list[float] = field(default_factory=list)
    bans: int = 0
    non_bans: int = 0


class LeadModel:
    def __init__(self):
        self.stats: dict[tuple[str, str], StageStats] = {}
        self.n_events = 0
        self.source = "priors"
        self._cache: dict = {}

    @classmethod
    def from_history(cls, events: list[dict], as_of: date | None = None) -> "LeadModel":
        """Fit from history. With as_of, only events *resolved* on or before as_of are used, and only
        their stages dated <= as_of (so nothing after as_of can leak into a backtest)."""
        m = cls()
        for ev in events:
            st = stages_from_event(ev)
            outcome = (ev.get("outcome") or "").lower()
            is_ban = outcome in BAN_OUTCOMES
            if not st:
                continue
            if is_ban:
                resolved = st.get("ban_applies")
                if resolved is None:
                    continue
            else:
                resolved = max(st.values())
            if as_of is not None and resolved > as_of:
                continue
            m.n_events += 1
            route = ev.get("route") or infer_route(st)
            for s, d in st.items():
                if s in NON_ANCHOR or (as_of is not None and d > as_of):
                    continue
                if is_ban and d > st["ban_applies"]:
                    continue          # stage after the ban (data error / irrelevant)
                for key in ((route, s), ("*", s)):
                    ss = m.stats.setdefault(key, StageStats())
                    if is_ban:
                        ss.bans += 1
                        ss.leads.append(months_between(d, st["ban_applies"]))
                    else:
                        ss.non_bans += 1
        m.source = f"history ({m.n_events} resolved events" + (f" up to {as_of}" if as_of else "") + ")"
        return m

    @classmethod
    def from_lead_times(cls, lt: dict) -> "LeadModel":
        """Tolerant reader for data/lead_times.json. Accepts per-stage entries with raw samples
        (lead_months/leads/samples/leads_months) and/or n + outcome_rate; keyed by stage or route->stage."""
        m = cls()
        m.source = "lead_times.json"

        def take(route: str, stage: str, v: dict):
            st = canon_stage(stage)
            if not st or not isinstance(v, dict):
                return
            samples = next((v[k] for k in ("lead_months", "leads_months", "leads", "samples", "lead_times_months")
                            if isinstance(v.get(k), list)), None)
            ss = m.stats.setdefault((route, st), StageStats())
            if samples:
                ss.leads = [float(x) for x in samples if x is not None]
            elif v.get("median") or v.get("median_months"):
                # reconstruct pseudo-samples from quantiles
                med = float(v.get("median") or v.get("median_months"))
                p10 = float(v.get("p10") or v.get("p10_months") or med * 0.6)
                p90 = float(v.get("p90") or v.get("p90_months") or med * 1.6)
                n = int(v.get("n") or 5)
                sig = max(0.05, (math.log(max(p90, 0.3)) - math.log(max(p10, 0.25))) / 2.563)
                ss.leads = [math.exp(math.log(med) + sig * z) for z in _normal_scores(n)]
            n = int(v.get("n") or len(ss.leads))
            rate = v.get("outcome_rate", v.get("p_ban", v.get("ban_rate")))
            if rate is not None:
                ss.bans = round(float(rate) * n)
                ss.non_bans = n - ss.bans
            else:
                ss.bans = len(ss.leads)

        body = lt.get("stages") or lt.get("lead_times") or lt.get("distributions") or lt
        for k, v in (body.items() if isinstance(body, dict) else []):
            if canon_stage(k):
                take("*", k, v)
            elif isinstance(v, dict):
                for k2, v2 in v.items():
                    take(k, k2, v2)
        if isinstance(body, list):
            for v in body:
                if isinstance(v, dict) and v.get("stage"):
                    take(v.get("route") or "*", v["stage"], v)
        # ensure pooled "*" entries exist
        for (r, s), ss in list(m.stats.items()):
            if r != "*" and ("*", s) not in m.stats:
                m.stats[("*", s)] = ss
        return m

    def _stats_for(self, route: str, stage: str) -> tuple[StageStats, str]:
        ss = self.stats.get((route, stage))
        if ss and (ss.bans + ss.non_bans) >= ROUTE_MIN_N:
            return ss, route
        pooled = self.stats.get(("*", stage))
        if pooled and (pooled.bans + pooled.non_bans) > 0:
            return pooled, "all routes"
        return StageStats(), "prior"

    def params(self, route: str, stage: str) -> dict:
        key = (route, stage)
        if key in self._cache:
            return self._cache[key]
        ss, scope = self._stats_for(route, stage)
        a0 = PRIOR_Q.get(stage, 0.6) * PRIOR_Q_STRENGTH
        q = (a0 + ss.bans) / (PRIOR_Q_STRENGTH + ss.bans + ss.non_bans)
        dist = fit_lead(ss.leads, stage)
        out = {"q": q, "dist": dist, "n_cases": len(ss.leads), "n_bans": ss.bans,
               "n_non_bans": ss.non_bans, "scope": scope}
        self._cache[key] = out
        return out


def _normal_scores(n: int) -> list[float]:
    # Blom plotting positions -> approximate standard-normal scores
    from statistics import NormalDist
    nd = NormalDist()
    return [nd.inv_cdf((i - 0.375) / (n + 0.25)) for i in range(1, n + 1)]


# ------------------------------------------------------------------ forecasting
HORIZONS = (12, 24, 36)


def risk_bucket(p12: float, p24: float, p36: float, has_stage: bool) -> str:
    if p12 >= 0.5:
        return "imminent"
    if p36 >= 0.5 or p24 >= 0.4:
        return "likely"
    if has_stage:
        return "watch"
    return "none"


def forecast(stages: dict[str, date], as_of: date, model: LeadModel, route: str | None = None,
             hazard_class: str | None = None) -> dict:
    """stages must already be restricted to what is known on as_of (see known_stages)."""
    stages = known_stages(stages, as_of)    # idempotent safety net
    route = infer_route(stages, hazard_class, route)
    base = {"route": route, "as_of": as_of.isoformat()}

    if not stages:
        return {**base, "stage": None, "stage_date": None, "p_ban_12m": 0.0, "p_ban_24m": 0.0,
                "p_ban_36m": 0.0, "expected_date": None, "expected_ban_date": None, "interval_80": None,
                "risk": "none", "method": "no_pipeline",
                "reason": "No upstream EU regulatory signal (CLH/RAC/SCCS/WTO) is on record for this ingredient.",
                "next_signal": "A CLH intention, SCCS mandate or call for data would be the first warning."}

    # 1) legally fixed date
    if "ban_applies" in stages:
        d = stages["ban_applies"]
        ps = {f"p_ban_{h}m": (1.0 if d <= add_months(as_of, h) else 0.0) for h in HORIZONS}
        already = d <= as_of
        latest = max((s for s in stages), key=lambda s: (STAGE_RANK[s], stages[s]))
        reason = (f"The ban/restriction has applied since {d.isoformat()}." if already else
                  f"An adopted act fixes the application date at {d.isoformat()}: this is legally set, not a forecast.")
        return {**base, "stage": "ban_applies" if already else latest,
                "stage_date": stages[latest].isoformat(), **ps,
                "expected_date": ym(d), "expected_ban_date": ym(d), "interval_80": [ym(d), ym(d)],
                "risk": "imminent" if ps["p_ban_12m"] >= 0.5 else "likely",
                "method": "legally_fixed", "in_force": already, "reason": reason,
                "next_signal": "None needed: date is fixed. Reformulate and clear stock before it." if not already
                else "Already in force: products must not be placed on the EU market."}

    # 2) statistical forecast from the most advanced anchor stage
    anchors = {s: d for s, d in stages.items() if s not in NON_ANCHOR}
    if not anchors:   # only an applies date known (unusual) -> treat CLP applicability as near-certain ban for CMR
        anchors = {"clp_atp_adopted": stages["clp_atp_applies"]}
    s = max(anchors, key=lambda k: (STAGE_RANK[k], anchors[k]))
    d_s = anchors[s]
    p = model.params(route, s)
    q, dist = p["q"], p["dist"]
    hazard_note = ""
    if route == "cmr_art15" and hazard_class and re.search(r"\b2\b", hazard_class) and not re.search(r"1[AB]", hazard_class, re.I):
        q *= 0.4   # Category 2 CMRs are not automatically banned under Art. 15(1); SCCS may deem them safe.
        hazard_note = " Category 2 classification: no automatic Art. 15 ban, so the ban probability is discounted."

    e = max(0.0, months_between(d_s, as_of))
    Fe = dist.cdf(e)
    Se = 1.0 - Fe
    denom = q * Se + (1.0 - q)
    probs = {}
    for h in HORIZONS:
        probs[f"p_ban_{h}m"] = round(q * (dist.cdf(e + h) - Fe) / denom, 4) if denom > 0 else 0.0
    q_post = q * Se / denom if denom > 0 else 0.0

    t50, t10, t90 = (dist.quantile_conditional(x, e) for x in (0.5, 0.1, 0.9))
    exp_d, lo_d, hi_d = add_months(d_s, t50), add_months(d_s, t10), add_months(d_s, t90)

    # explanation
    n = p["n_cases"]
    if n:
        smp = dist.samples
        lead_txt = (f"in {n} past case{'s' if n != 1 else ''} ({p['scope']}) the ban applied a median "
                    f"{_median(smp):.0f} months after the {STAGE_SHORT[s]} (range {min(smp):.0f}–{max(smp):.0f})")
    else:
        lead_txt = (f"no resolved historical cases yet, so a documented prior is used "
                    f"(median {PRIOR_LEAD.get(s, (36,))[0]} months from {STAGE_SHORT[s]} to ban)")
    outcome_txt = (f"; {q:.0%} of substances at this stage ended in a ban/restriction"
                   if (p["n_bans"] + p["n_non_bans"]) else f"; prior ban probability at this stage {q:.0%}")
    overdue = " It is already later than usual for this stage, which lowers confidence." if Se < 0.2 else ""
    reason = (f"{STAGE_LABEL[s][0].upper()}{STAGE_LABEL[s][1:]} on {d_s.isoformat()}; {lead_txt}{outcome_txt}. "
              f"Expected around {ym(exp_d)} (80%: {ym(lo_d)} to {ym(hi_d)}).{overdue}{hazard_note}")
    if "clp_atp_applies" in stages and route == "cmr_art15":
        reason += f" The CLP classification applies from {stages['clp_atp_applies'].isoformat()}; Art. 15 bans usually align with that date."

    return {**base, "stage": s, "stage_date": d_s.isoformat(), **probs,
            "p_ban_eventual": round(q_post, 4),
            "expected_date": ym(exp_d), "expected_ban_date": ym(exp_d), "interval_80": [ym(lo_d), ym(hi_d)],
            "risk": risk_bucket(probs["p_ban_12m"], probs["p_ban_24m"], probs["p_ban_36m"], True),
            "method": dist.kind, "n_cases": n, "months_since_stage": round(e, 1),
            "reason": reason, "next_signal": NEXT_SIGNAL.get(s, "")}


def _median(xs: list[float]) -> float:
    xs = sorted(xs)
    k = len(xs)
    return xs[k // 2] if k % 2 else 0.5 * (xs[k // 2 - 1] + xs[k // 2])


def forecast_substance(sub: dict, as_of: date, model: LeadModel) -> dict:
    st = stages_from_pipeline(sub.get("pipeline", []))
    return forecast(st, as_of, model, route=sub.get("route"), hazard_class=sub.get("hazard_class"))
