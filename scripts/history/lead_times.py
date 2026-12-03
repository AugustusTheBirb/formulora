"""Empirical lead-time distributions and outcome rates from data/history.json -> data/lead_times.json

Lead times: days between two stages for events where both dates are present.
- Events with status 'pending_adoption' are excluded (their later dates are only planned).
- Imputed dates are excluded unless --with-imputed.
- CMR events come in clusters (all substances of one Omnibus act share the act/ATP dates), so each pair
  also reports n_clusters (= distinct (from,to) date pairs) and a cluster-weighted median, which is the
  more honest effective sample size.
"""
import json, pathlib, statistics, sys, datetime as dt
from collections import Counter, defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[2]
H = json.loads((ROOT / "data" / "history.json").read_text())
WITH_IMPUTED = "--with-imputed" in sys.argv

PAIRS = [
    ("clh_intention", "rac_opinion"), ("clh_proposal", "rac_opinion"), ("clh_intention", "ban_applies"), ("clh_proposal", "ban_applies"),
    ("rac_opinion", "clp_atp_adopted"), ("rac_opinion", "clp_atp_published"), ("rac_opinion", "ban_applies"),
    ("clp_atp_adopted", "clp_atp_published"), ("clp_atp_published", "clp_atp_applies"),
    ("clp_atp_published", "wto_notified"), ("clp_atp_published", "omnibus_adopted"), ("clp_atp_published", "ban_applies"),
    ("sccs_mandate", "sccs_final"), ("sccs_preliminary", "sccs_final"),
    ("sccs_final", "wto_notified"), ("sccs_final", "omnibus_adopted"), ("sccs_final", "ban_applies"),
    ("wto_notified", "omnibus_adopted"), ("wto_notified", "ban_applies"),
    ("omnibus_adopted", "ban_applies"), ("omnibus_published", "ban_applies"),
    ("rac_opinion", "omnibus_adopted"), ("annex_xv_request", "annex_xv_submitted"), ("annex_xv_submitted", "rac_opinion"),
    ("rac_opinion", "seac_opinion"), ("seac_opinion", "omnibus_adopted"), ("annex_xv_submitted", "ban_applies"),
]


def d(s):
    return dt.date.fromisoformat(s)


def q(vals, p):
    v = sorted(vals)
    if not v:
        return None
    k = (len(v) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(v) - 1)
    return round(v[lo] + (v[hi] - v[lo]) * (k - lo), 1)


def summarize(vals, clusters=None):
    out = {"n": len(vals), "median_days": q(vals, .5), "p10": q(vals, .1), "p90": q(vals, .9),
           "min": min(vals) if vals else None, "max": max(vals) if vals else None, "values": sorted(vals)}
    if clusters is not None:
        cv = sorted(clusters)
        out["n_clusters"] = len(cv)
        out["cluster_median_days"] = q(cv, .5)
        out["cluster_p10"] = q(cv, .1)
        out["cluster_p90"] = q(cv, .9)
    return out


def lead_times(events, routes=None):
    res = {}
    for a, b in PAIRS:
        vals, clus = [], {}
        for e in events:
            if routes and e["route"] not in routes:
                continue
            if e.get("status") == "pending_adoption":
                continue
            s = e["stages"]
            if not (s.get(a) and s.get(b)):
                continue
            if not WITH_IMPUTED and (a in e.get("imputed", []) or b in e.get("imputed", [])):
                continue
            v = (d(s[b]) - d(s[a])).days
            vals.append(v)
            clus[(s[a], s[b])] = v
        if vals:
            res[f"{a}->{b}"] = summarize(vals, list(clus.values()))
    return res


def outcome_rates(events):
    cmr = [e for e in events if e["route"] == "cmr_art15" and e.get("status") != "pending_adoption"]
    def is_1ab(e):
        hc = e.get("hazard_class") or ""
        return any(x in hc for x in ("1A", "1B"))
    def is_cat2_only(e):
        hc = e.get("hazard_class") or ""
        return hc and not is_1ab(e)
    r = {}
    for label, sel in (("cmr_all", lambda e: True), ("cmr_1A_1B", is_1ab), ("cmr_cat2_only", is_cat2_only)):
        sub = [e for e in cmr if sel(e)]
        c = Counter(e["outcome"] for e in sub)
        n = len(sub)
        r[label] = {"n": n, "annex_ii_ban": c.get("annex_ii_ban", 0), "exemption_or_restriction": n - c.get("annex_ii_ban", 0),
                    "share_ban": round(c.get("annex_ii_ban", 0) / n, 3) if n else None}
    r["cmr_note"] = ("Universe = substances newly listed by CMR Omnibus acts 2019/1966-2026/78 (+exemptions). Substances "
                     "classified CMR but already in Annex II, or with no cosmetic relevance and no listing, are not counted. "
                     "Exemption requires an industry request + favourable SCCS opinion; for 1A/1B also no alternatives "
                     "(Zinc Pyrithione 2021/1902: SCCS found safe, exemption still refused).")
    # exemption requests
    req = [e for e in cmr if e.get("sccs_conclusion")]
    r["cmr_exemption_requests"] = {"n": len(req) + 1, "granted": len(req),
                                   "refused": ["pyrithione-zinc (Repr. 1B; SCCS safe at 1% rinse-off, refused: alternatives exist)"],
                                   "granted_all_category_2": all(not is_1ab(e) for e in req)}
    sccs = [e for e in events if e["route"] == "sccs_art31" and e.get("sccs_conclusion") and e.get("status") != "pending_adoption"]
    by = defaultdict(Counter)
    for e in sccs:
        by[e["sccs_conclusion"]][e["outcome"]] += 1
    r["sccs_conclusion_to_outcome"] = {k: dict(v) | {"n": sum(v.values()),
                                                     "share_ban": round(v.get("annex_ii_ban", 0) / sum(v.values()), 3)}
                                       for k, v in by.items()}
    r["sccs_note"] = ("Only SCCS opinions that led to an adopted act are in the dataset (selection on outcome); "
                      "'unsafe' at current use usually ends in a tighter limit, not a ban, unless no safe level exists. "
                      "'inconclusive' (data gap, e.g. genotoxicity not excluded) ended as Annex II ban in every case.")
    return r


def main():
    ev = H["events"]
    out = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "source": "data/history.json", "with_imputed": WITH_IMPUTED,
           "n_events": len(ev), "n_events_used": sum(1 for e in ev if e.get("status") != "pending_adoption"),
           "pairs": lead_times(ev),
           "by_route": {r: lead_times(ev, {r}) for r in ("cmr_art15", "sccs_art31", "reach_restriction")},
           "outcome_rates": outcome_rates(ev)}
    # flatten top-level pair keys as in CONTRACT ({pair: {n, median_days, p10, p90, values}})
    for k, v in out["pairs"].items():
        out[k] = v
    (ROOT / "data" / "lead_times.json").write_text(json.dumps(out, indent=1))
    for k, v in out["pairs"].items():
        print(f"{k:40s} n={v['n']:3d} clusters={v['n_clusters']:2d} median={v['median_days']} "
              f"[p10 {v['p10']}, p90 {v['p90']}] cluster_median={v['cluster_median_days']}")
    print(json.dumps(out["outcome_rates"], indent=1))


if __name__ == "__main__":
    main()
