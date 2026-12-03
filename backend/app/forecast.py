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
    "clh_proposal": 2, "sccs_preliminary": 2, "reach_annex_xv": 2,
    "no_defence": 2.5, "bpr_assessment": 2,
    "bpc_opinion": 3,
    "rac_opinion": 3, "sccs_final": 3, "reach_rac_opinion": 3,
    "clp_atp_draft_notified": 3.5, "reach_seac_opinion": 3.5,
    "clp_atp_adopted": 4,
    "clp_atp_published": 5,
    "wto_notified": 6,
    "clp_atp_applies": 6.5,
    "committee_vote": 6.8,
    "omnibus_adopted": 7, "reach_restriction_adopted": 7,
    "omnibus_published": 8,
    "ban_applies": 10,
}
ALIASES = {"sccs_opinion": "sccs_final", "sccs_final_opinion": "sccs_final", "rac": "rac_opinion",
           "omnibus_published_oj": "omnibus_published", "clp_atp": "clp_atp_adopted"}
# Stages without their own history: lead times / outcome rates borrowed from a canonical stage.
LEAD_CANON = {"bpc_opinion": "rac_opinion", "bpr_assessment": "clh_proposal"}
# Recognised but never used as forecast anchors (deadlines, exemption requests): kept as evidence only.
IGNORED_STAGES = {"rac_opinion_due", "exemption_request"}
# Stages whose *date* lies in the future but is *known* once another stage happens.
KNOWN_VIA = {"clp_atp_applies": ("clp_atp_adopted", "clp_atp_published"),
             "ban_applies": ("omnibus_adopted", "omnibus_published", "reach_restriction_adopted")}
# Stages after which a dated ban_applies entry is a *proposed* date in a draft measure (not yet law).
PROPOSAL_STAGES = ("wto_notified", "committee_vote", "clp_atp_draft_notified", "reach_seac_opinion")
PRIOR_PROPOSED_DATE_KEPT = 0.7   # P(adopted act keeps the application date proposed in the draft)
ALIGN_TOL_DAYS = 45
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
    "committee_vote": "the Standing Committee on Cosmetic Products endorsed the draft measure",
    "clp_atp_draft_notified": "the draft CLP ATP was notified to the WTO",
    "reach_annex_xv": "a REACH Annex XV restriction dossier was submitted",
    "reach_rac_opinion": "ECHA's RAC adopted its REACH restriction opinion",
    "reach_seac_opinion": "ECHA's SEAC adopted its REACH restriction opinion",
    "reach_restriction_adopted": "the REACH restriction was adopted",
    "no_defence": "no industry safety dossier was submitted to defend the substance",
    "bpr_assessment": "a biocides (BPR) assessment report was issued",
    "bpc_opinion": "ECHA's Biocidal Products Committee adopted its opinion",
}
STAGE_SHORT = {
    "clh_intention": "CLH intention", "clh_proposal": "CLH proposal", "rac_opinion": "RAC opinion",
    "clp_atp_adopted": "CLP ATP adoption", "clp_atp_published": "CLP ATP publication",
    "clp_atp_applies": "CLP applicability", "sccs_mandate": "SCCS mandate",
    "sccs_preliminary": "SCCS preliminary opinion", "sccs_final": "SCCS final opinion",
    "wto_notified": "WTO notification", "omnibus_adopted": "Omnibus adoption",
    "omnibus_published": "Omnibus publication", "ban_applies": "ban date",
    "committee_vote": "committee vote", "clp_atp_draft_notified": "draft ATP notification",
    "reach_annex_xv": "REACH Annex XV dossier", "reach_rac_opinion": "REACH RAC opinion",
    "reach_seac_opinion": "SEAC opinion", "reach_restriction_adopted": "REACH restriction adoption",
    "no_defence": "missing defence dossier", "bpr_assessment": "BPR assessment", "bpc_opinion": "BPC opinion",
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
    "committee_vote": "Formal adoption by the Commission after Council/Parliament scrutiny, then OJ publication.",
    "clp_atp_draft_notified": "Commission adopts the CLP ATP (EUR-Lex delegated regulation).",
    "reach_annex_xv": "RAC and SEAC opinions on the restriction.",
    "reach_rac_opinion": "SEAC opinion, then REACH committee vote.",
    "reach_seac_opinion": "Commission draft amending REACH Annex XVII and committee vote.",
    "reach_restriction_adopted": "The application date of the restriction.",
    "no_defence": "SCCS opinion / Commission draft adding it to Annex II.",
    "bpr_assessment": "ECHA Biocidal Products Committee opinion and CLH classification.",
    "bpc_opinion": "CLP ATP / cosmetics measure following the biocides classification.",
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
    "committee_vote": (5, 0.45), "clp_atp_draft_notified": (26, 0.35), "no_defence": (30, 0.45),
    "reach_annex_xv": (48, 0.40), "reach_rac_opinion": (36, 0.40), "reach_seac_opinion": (30, 0.40),
    "reach_restriction_adopted": (18, 0.50),
}
PRIOR_Q = {
    "clh_intention": 0.55, "clh_proposal": 0.65, "rac_opinion": 0.85, "clp_atp_adopted": 0.93,
    "clp_atp_published": 0.94, "wto_notified": 0.95, "omnibus_adopted": 0.99, "omnibus_published": 0.99,
    "sccs_mandate": 0.50, "sccs_preliminary": 0.65, "sccs_final": 0.75,
    "committee_vote": 0.97, "clp_atp_draft_notified": 0.90, "no_defence": 0.85,
    "reach_annex_xv": 0.65, "reach_rac_opinion": 0.75, "reach_seac_opinion": 0.85,
    "reach_restriction_adopted": 0.99,
}
PRIOR_Q_STRENGTH = 4.0      # Beta prior pseudo-observations
PRIOR_LEAD_STRENGTH = 3.0   # log-normal prior pseudo-observations
EMPIRICAL_MIN_N = 10
NO_PRECEDENT_Q = 0.30      # explicit low prior for routes with no resolved history (e.g. biocides)
ATP_RULE_RESIDUAL = 0.5   # share of the stage-based forecast kept for "ban applies, but not on the CLP date"
SCCS_STAGES = ("sccs_mandate", "sccs_preliminary", "sccs_final")
# Risk buckets: derived from probabilities only
RISK_IMMINENT_P12 = 0.8    # or a legally fixed date
RISK_LIKELY_P36 = 0.5
RISK_WATCH_P36 = 0.1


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


def stages_from_pipeline(pipeline: list[dict], with_status: bool = False):
    """substances.json pipeline list -> {stage: earliest date}. Steps with status 'estimated' are
    projections by the data pipeline, not facts, so they are never model inputs."""
    out: dict[str, date] = {}
    status: dict[str, str] = {}
    for p in pipeline or []:
        st, d = canon_stage(p.get("stage")), parse_date(p.get("date"))
        stt = (p.get("status") or "").lower()
        if not st or not d or st in IGNORED_STAGES or stt == "estimated":
            continue
        if st not in out or d < out[st]:
            out[st], status[st] = d, stt
    return (out, status) if with_status else out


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


def exemption_flag(stages: dict, route: str) -> bool:
    """A CMR substance with an SCCS assessment on record: the visible trace of an Art. 15 exemption request.
    In history every such case (6/6) ended in an exemption, not a ban."""
    return route == "cmr_art15" and any(s in stages for s in SCCS_STAGES)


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
        self.n_non_ban_events = 0
        self.route_events: dict[str, int] = {}
        self.route_non_bans: dict[str, int] = {}
        self.align_hits = 0     # ban_applies within ALIGN_TOL_DAYS of clp_atp_applies
        self.align_n = 0
        # Structural CMR rule (see scripts/calib): did the ban apply on the CLP applicability date?
        # Counted over ALL resolved CMR cases incl. Art. 15 exemptions; and separately for cases where
        # an SCCS assessment (the visible trace of an exemption request) was on record.
        self.atp_hits = 0
        self.atp_n = 0
        self.atp_flag_hits = 0
        self.atp_flag_n = 0
        # Semi-Markov pieces for CMR substances at the RAC stage (learned from every visible case, resolved or not):
        # L1 = RAC opinion -> ATP adoption (with censoring), L2 = ATP adoption -> CLP applicability.
        self.rac_atp_obs: list[tuple[float, bool]] = []
        self.atp_apply_lags: list[float] = []
        self.source = "priors"
        self._cache: dict = {}

    @classmethod
    def from_history(cls, events: list[dict], as_of: date | None = None) -> "LeadModel":
        """Fit from history. With as_of, only events *resolved* on or before as_of are used, and only
        their stages dated <= as_of (so nothing after as_of can leak into a backtest)."""
        m = cls()
        for ev in events:
            if str(ev.get("status") or "").startswith("pending"):
                continue          # outcome not realised yet (draft dates are not outcomes)
            st = stages_from_event(ev)
            outcome = (ev.get("outcome") or "").lower()
            is_ban = outcome in BAN_OUTCOMES
            if not st:
                continue
            if (ev.get("route") or infer_route(st)) == "cmr_art15" and not (is_ban and "ban_applies" not in st):
                kv = known_stages(st, as_of) if as_of is not None else st
                r, ad, ap = kv.get("rac_opinion"), kv.get("clp_atp_adopted"), kv.get("clp_atp_applies")
                if ad and ap and ap > ad:
                    m.atp_apply_lags.append(months_between(ad, ap))
                if r is not None and ad is not None and ad > r:
                    m.rac_atp_obs.append((months_between(r, ad), True))
                elif r is not None and ad is None and as_of is not None:
                    m.rac_atp_obs.append((max(0.0, months_between(r, as_of)), False))
            if is_ban:
                resolved = st.get("ban_applies")
                if resolved is None:
                    continue
            else:
                resolved = max(st.values())
            if as_of is not None and resolved > as_of:
                continue
            m.n_events += 1
            m.n_non_ban_events += 0 if is_ban else 1
            if is_ban and "clp_atp_applies" in st and (as_of is None or st["clp_atp_applies"] <= as_of):
                m.align_n += 1
                m.align_hits += abs((st["ban_applies"] - st["clp_atp_applies"]).days) <= ALIGN_TOL_DAYS
            route = ev.get("route") or infer_route(st)
            vis = known_stages(st, as_of) if as_of is not None else st
            if route == "cmr_art15" and "clp_atp_applies" in vis:
                hit = bool(is_ban and abs((st["ban_applies"] - vis["clp_atp_applies"]).days) <= ALIGN_TOL_DAYS)
                m.atp_n += 1
                m.atp_hits += hit
                if exemption_flag(vis, route):
                    m.atp_flag_n += 1
                    m.atp_flag_hits += hit
            m.route_events[route] = m.route_events.get(route, 0) + 1
            m.route_non_bans[route] = m.route_non_bans.get(route, 0) + (0 if is_ban else 1)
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

        # schema used by data-history: {"pairs": {"rac_opinion->ban_applies": {n, median_days, p10, p90}}}
        for pk, v in (lt.get("pairs") or {}).items():
            a, _, b = pk.partition("->")
            if b == "ban_applies" and isinstance(v, dict) and v.get("median_days"):
                take("*", a, {"n": v.get("n"), "median": v["median_days"] / DAYS_PER_MONTH,
                              "p10": (v.get("p10") or v["median_days"] * 0.6) / DAYS_PER_MONTH,
                              "p90": (v.get("p90") or v["median_days"] * 1.6) / DAYS_PER_MONTH})
        body = lt.get("stages") or lt.get("lead_times") or lt.get("distributions") or ({} if "pairs" in lt else lt)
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
        """Route-specific statistics only: never pool other routes' cases into a claim about this one.
        (lead_times.json without per-route keys is the one exception: its "*" entries are all we have.)"""
        ss = self.stats.get((route, stage))
        if ss and (ss.bans + ss.non_bans) > 0:
            return ss, route
        if self.source == "lead_times.json" and self.stats.get(("*", stage)):
            return self.stats[("*", stage)], "all routes"
        return StageStats(), "prior"

    def has_precedent(self, route: str) -> bool:
        return self.route_events.get(route, 0) > 0 or self.source in ("lead_times.json", "priors")

    def params(self, route: str, stage: str) -> dict:
        key = (route, stage)
        if key in self._cache:
            return self._cache[key]
        ss, scope = self._stats_for(route, LEAD_CANON.get(stage, stage))
        stage = LEAD_CANON.get(stage, stage)
        a0 = PRIOR_Q.get(stage, 0.6) * PRIOR_Q_STRENGTH
        precedent = self.has_precedent(route)
        # Outcome counts are informative only if this route's history contains non-ban outcomes
        # (exemptions etc.); a history of realised bans alone is pure selection.
        outcome_informative = self.route_non_bans.get(route, 0) > 0 or self.source == "lead_times.json"
        if not precedent:
            q = min(PRIOR_Q.get(stage, 0.6), NO_PRECEDENT_Q)
        elif outcome_informative:
            q = (a0 + ss.bans) / (PRIOR_Q_STRENGTH + ss.bans + ss.non_bans)
        else:
            q = PRIOR_Q.get(stage, 0.6)
        dist = fit_lead(ss.leads, stage)
        out = {"q": q, "dist": dist, "n_cases": len(ss.leads), "n_bans": ss.bans, "precedent": precedent,
               "n_non_bans": ss.non_bans, "scope": scope, "q_from_data": outcome_informative and (ss.bans + ss.non_bans) > 0}
        self._cache[key] = out
        return out

    def atp_rule_rate(self, flagged: bool) -> tuple[float, int, int]:
        """P(CMR ban applies on the known CLP applicability date): Beta(4,1)-smoothed over all resolved CMR
        cases (exemptions count as misses); Beta(1,1) for cases with an SCCS assessment on record."""
        if flagged:
            return (1.0 + self.atp_flag_hits) / (2.0 + self.atp_flag_n), self.atp_flag_hits, self.atp_flag_n
        return (4.0 + self.atp_hits) / (5.0 + self.atp_n), self.atp_hits, self.atp_n

    def rac_to_ban(self, e: float, h: float, a: float, base_h: float, min_risk: int = 5) -> float | None:
        """P(ban within h | RAC opinion e months ago, no ATP yet) = a * P(L1 + L2 in (e, e+h] | L1 > e).
        Kaplan-Meier over L1, empirical L2; shrunk to the stage forecast when the risk set is thin."""
        at_risk = sum(1 for t, _ in self.rac_atp_obs if t > e)
        l2 = self.atp_apply_lags
        if at_risk < min_risk or len(l2) < 3:
            return None
        ts, ss = _km(self.rac_atp_obs)
        se = _step(ts, ss, e)
        if se <= 1e-9:
            return None
        p, prev = 0.0, 1.0
        for t, s in zip(ts, ss):
            mass, prev = prev - s, s
            if t > e:
                p += mass / se * sum(1 for x in l2 if t + x <= e + h) / len(l2)
        tail = (ss[-1] if ss else 1.0) / se
        w = at_risk / (at_risk + 5.0)
        return w * (a * p + tail * base_h) + (1 - w) * base_h

    def alignment(self) -> tuple[float, int]:
        """P(ban applies on the CLP applicability date), Beta(4,1)-smoothed (Art. 15 practice since 2019)."""
        return (4.0 + self.align_hits) / (5.0 + self.align_n), self.align_n


def _km(obs: list[tuple[float, bool]]):
    """Kaplan-Meier: (event times, survival just after each)."""
    obs = sorted(obs)
    n, at_risk, s, ts, ss, i = len(obs), len(obs), 1.0, [], [], 0
    while i < n:
        t, d, c = obs[i][0], 0, 0
        while i < n and obs[i][0] == t:
            d += obs[i][1]; c += not obs[i][1]; i += 1
        if d and at_risk:
            s *= 1 - d / at_risk
            ts.append(t); ss.append(s)
        at_risk -= d + c
    return ts, ss


def _step(ts, ss, t):
    v = 1.0
    for ti, si in zip(ts, ss):
        if ti > t:
            break
        v = si
    return v


def _normal_scores(n: int) -> list[float]:
    # Blom plotting positions -> approximate standard-normal scores
    from statistics import NormalDist
    nd = NormalDist()
    return [nd.inv_cdf((i - 0.375) / (n + 0.25)) for i in range(1, n + 1)]


# ------------------------------------------------------------------ forecasting
HORIZONS = (12, 24, 36)


def risk_bucket(p12: float, p24: float, p36: float, legally_fixed: bool = False) -> str:
    """Bucket from probabilities only (documented thresholds)."""
    if legally_fixed or p12 >= RISK_IMMINENT_P12:
        return "imminent"
    if p36 >= RISK_LIKELY_P36:
        return "likely"
    if p36 >= RISK_WATCH_P36:
        return "watch"
    return "none"


def forecast(stages: dict[str, date], as_of: date, model: LeadModel, route: str | None = None,
             hazard_class: str | None = None, proposed_date: date | None = None,
             fixed_ban_date: date | None = None) -> dict:
    """stages must already be restricted to what is known on as_of (see known_stages)."""
    stages = known_stages(stages, as_of)    # idempotent safety net
    if fixed_ban_date is not None:          # 'scheduled' date in an adopted act (live data only)
        stages = {**stages, "ban_applies": fixed_ban_date}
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
                "risk": risk_bucket(0, 0, 0, legally_fixed=True),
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
    Se = max(1.0 - Fe, 1e-9)
    denom = q * Se + (1.0 - q)
    q_post = q * Se / denom if denom > 0 else 0.0

    # Optional point mass: a specific date the process is very likely to hit.
    #  (a) CMR route: Art. 15 bans have applied on the CLP applicability date (alignment rate learned from history)
    #  (b) a draft measure (WTO notification / committee vote) proposes an application date
    point, w, point_txt = None, 0.0, ""
    if route == "cmr_art15" and "clp_atp_applies" in stages and stages["clp_atp_applies"] > as_of:
        a, an = model.alignment()
        point, w = stages["clp_atp_applies"], a
        point_txt = (f" The CLP classification applies from {point.isoformat()}; in {model.align_hits} of {an} past "
                     f"cases the cosmetics ban applied on that same date (weight {a:.0%})." if an else
                     f" The CLP classification applies from {point.isoformat()}; Art. 15 bans normally apply on that date (prior weight {a:.0%}).")
    elif proposed_date and proposed_date > as_of:
        point, w = proposed_date, PRIOR_PROPOSED_DATE_KEPT
        point_txt = (f" The draft measure implies application from {proposed_date.isoformat()} "
                     f"(assumed kept with {w:.0%} probability if adopted; not yet law).")
    t_pt = months_between(d_s, point) if point else None
    if t_pt is not None and t_pt <= e:
        point, w, t_pt, point_txt = None, 0.0, None, ""

    def G(t: float) -> float:    # P(L <= t | ban happens, L > e)
        cont = (dist.cdf(t) - Fe) / Se if t > e else 0.0
        return w * (1.0 if (t_pt is not None and t >= t_pt) else 0.0) + (1 - w) * max(0.0, cont)

    def Q(pr: float) -> float:
        lo, hi = max(e, 1e-3), max(e, 1.0) * 2
        while G(hi) < pr and hi < 1e5:
            hi *= 2
        for _ in range(80):
            mid = math.sqrt(lo * hi)
            lo, hi = (mid, hi) if G(mid) < pr else (lo, mid)
        return hi

    probs = {f"p_ban_{h}m": round(q_post * G(e + h), 4) for h in HORIZONS}
    p_eventual = q_post
    atp_txt = ""
    # Semi-Markov for CMR at the RAC stage (12/24 months; 36 months kept monotone): see scripts/calib/eval.py
    if (route == "cmr_art15" and "rac_opinion" in stages
            and not any(k in stages for k in ("clp_atp_adopted", "clp_atp_published", "clp_atp_applies"))):
        a_r = model.atp_rule_rate(exemption_flag(stages, route))[0]
        er = max(0.0, months_between(stages["rac_opinion"], as_of))
        sm = {h: model.rac_to_ban(er, h, a_r, probs[f"p_ban_{h}m"]) for h in (12, 24)}
        if sm[12] is not None and sm[24] is not None:
            probs["p_ban_12m"], probs["p_ban_24m"] = round(sm[12], 4), round(sm[24], 4)
            probs["p_ban_36m"] = max(probs["p_ban_36m"], probs["p_ban_24m"])
            atp_txt = (f" Stage by stage, RAC opinions have reached a CLP ATP after a Kaplan-Meier-estimated wait "
                       f"({len(model.rac_atp_obs)} cases) and the ATP has applied a median "
                       f"{_median(model.atp_apply_lags):.0f} months after adoption.")
    # Structural rule (act-grouped CV + hold-out, scripts/calib/eval.py): once the CLP ATP fixes a future
    # applicability date, an Art. 15 ban applies on that date with probability a, otherwise it is (almost
    # always) an exemption. This replaces survival conditioning, which collapsed when the ATP->applies
    # wait was longer than the lead times seen so far.
    ap = stages.get("clp_atp_applies")
    if route == "cmr_art15" and ap and ap > as_of:
        flagged = exemption_flag(stages, route)
        a, hits, na = model.atp_rule_rate(flagged)
        probs = {f"p_ban_{h}m": round(a * (1.0 if ap <= add_months(as_of, h) else 0.0)
                                      + (1 - a) * ATP_RULE_RESIDUAL * probs[f"p_ban_{h}m"], 4) for h in HORIZONS}
        p_eventual = a + (1 - a) * ATP_RULE_RESIDUAL * q_post
        atp_txt = (f" An SCCS assessment is on record (typical of an Art. 15 exemption request): in {hits} of {na} such "
                   f"past cases the ban still applied on the CLP date, so P(ban on that date) = {a:.0%}." if flagged else
                   f" Across {na} resolved CMR cases the ban applied on the CLP date {hits} times "
                   f"(the rest were exemptions): P(ban on that date) = {a:.0%}.")
    t50, t10, t90 = Q(0.5), Q(0.1), Q(0.9)
    exp_d, lo_d, hi_d = add_months(d_s, t50), add_months(d_s, t10), add_months(d_s, t90)

    # explanation
    n = p["n_cases"]
    if not p["precedent"]:
        lead_txt = (f"no historical precedent for this route ({route}) in the history data, so an explicit "
                    f"low prior is used (P(ban) {q:.0%}, median {PRIOR_LEAD.get(LEAD_CANON.get(s, s), (36,))[0]} months)")
    elif n:
        smp = dist.samples
        lead_txt = (f"in {n} past case{'s' if n != 1 else ''} ({p['scope']}) the ban applied a median "
                    f"{_median(smp):.0f} months after the {STAGE_SHORT[s]} (range {min(smp):.0f}–{max(smp):.0f})")
    else:
        lead_txt = (f"no resolved historical cases yet, so a documented prior is used "
                    f"(median {PRIOR_LEAD.get(s, (36,))[0]} months from {STAGE_SHORT[s]} to ban)")
    outcome_txt = ("" if not p["precedent"] else
                   f"; {q:.0%} of substances at this stage ended in a ban/restriction" if p.get("q_from_data")
                   else f"; prior probability that this stage ends in a ban/restriction: {q:.0%}")
    overdue = (" It is already later than usual for this stage, which lowers confidence."
               if 1.0 - Fe < 0.2 and point is None and not atp_txt else "")
    reason = (f"{STAGE_LABEL[s][0].upper()}{STAGE_LABEL[s][1:]} on {d_s.isoformat()}; {lead_txt}{outcome_txt}."
              f"{point_txt} Expected around {ym(exp_d)} if it happens (80%: {ym(lo_d)} to {ym(hi_d)}); "
              f"{atp_txt} P(ban within 36 months) = {probs['p_ban_36m']:.0%}.{overdue}{hazard_note}")
    risk = risk_bucket(probs["p_ban_12m"], probs["p_ban_24m"], probs["p_ban_36m"])
    if not p["precedent"] and risk in ("likely", "imminent"):
        risk = "watch"     # no precedent for this route: never more than watch

    return {**base, "stage": s, "stage_date": d_s.isoformat(), **probs,
            "p_ban_eventual": round(p_eventual, 4),
            "expected_date": ym(exp_d), "expected_ban_date": ym(exp_d), "interval_80": [ym(lo_d), ym(hi_d)],
            "risk": risk, "precedent": p["precedent"],
            "method": dist.kind + ("+point_mass" if point else ""), "n_cases": n, "months_since_stage": round(e, 1),
            "point_date": point.isoformat() if point else None, "point_weight": round(w, 3) if point else None,
            "reason": reason, "next_signal": NEXT_SIGNAL.get(s, "")}


def _median(xs: list[float]) -> float:
    xs = sorted(xs)
    k = len(xs)
    return xs[k // 2] if k % 2 else 0.5 * (xs[k // 2 - 1] + xs[k // 2])


def forecast_substance(sub: dict, as_of: date, model: LeadModel) -> dict:
    st, status = stages_from_pipeline(sub.get("pipeline", []), with_status=True)
    known = known_stages(st, as_of)
    fixed = proposed = None
    if "ban_applies" in st and "ban_applies" not in known:
        occurred = [d for k, d in st.items() if status.get(k) != "scheduled" and d <= as_of]
        if status.get("ban_applies") == "scheduled" and occurred and as_of >= max(occurred):
            fixed = st["ban_applies"]          # legally fixed future date (adopted act)
        elif any(x in known for x in PROPOSAL_STAGES):
            proposed = st["ban_applies"]       # date in a draft measure, not yet adopted
    if fixed is None and proposed is None and "ban_applies" not in known and any(x in known for x in PROPOSAL_STAGES):
        # 'estimated' application date derived from the draft's transition period (e.g. entry into force + 12 months)
        est = [parse_date(p.get("date")) for p in sub.get("pipeline", [])
               if p.get("stage") == "ban_applies" and (p.get("status") or "").lower() == "estimated"]
        est = [d for d in est if d and d > as_of]
        proposed = min(est) if est else None
    return forecast(known, as_of, model, route=sub.get("route"), hazard_class=sub.get("hazard_class"),
                    proposed_date=proposed, fixed_ban_date=fixed)
