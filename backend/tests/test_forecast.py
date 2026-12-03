import math
from datetime import date

import pytest

from app.forecast import (LeadModel, LeadDist, fit_lead, forecast, known_stages, stages_from_pipeline)


def hist(n, stage="rac_opinion", lead=30, route="cmr_art15", start=2010):
    evs = []
    for i in range(n):
        d0 = date(start + i % 5, 1 + i % 12, 1)
        b = date(d0.year + (d0.month - 1 + lead + (i % 7 - 3)) // 12, (d0.month - 1 + lead + (i % 7 - 3)) % 12 + 1, 1)
        evs.append({"substance_id": f"s{i}", "route": route, "outcome": "annex_ii_ban",
                    "stages": {stage: d0.isoformat(), "ban_applies": b.isoformat()}})
    return evs


def test_lognormal_cdf_median():
    d = LeadDist([math.log(30)], 0.4, "lognormal", 5)
    assert abs(d.cdf(30) - 0.5) < 1e-9
    assert abs(d.median - 30) < 0.01


def test_conditional_quantile_moves_later():
    d = LeadDist([math.log(30)], 0.4, "lognormal", 5)
    assert d.quantile_conditional(0.5, 35) > 35
    assert d.quantile_conditional(0.1, 0) < d.quantile_conditional(0.9, 0)


def test_empirical_vs_lognormal_switch():
    assert fit_lead([30] * 12, "rac_opinion").kind == "empirical"
    assert fit_lead([30] * 3, "rac_opinion").kind == "lognormal"
    assert fit_lead([], "rac_opinion").kind == "prior"


def test_probability_formula_matches_closed_form():
    m = LeadModel.from_history(hist(20))
    p = m.params("cmr_art15", "rac_opinion")
    q, dist = p["q"], p["dist"]
    as_of = date(2026, 1, 1)
    d_s = date(2024, 1, 1)
    f = forecast({"rac_opinion": d_s}, as_of, m)
    e = (as_of - d_s).days / 30.4375
    Fe = dist.cdf(e)
    expect = q * (dist.cdf(e + 12) - Fe) / (q * (1 - Fe) + 1 - q)
    assert abs(f["p_ban_12m"] - round(expect, 4)) < 1e-4
    assert f["p_ban_12m"] <= f["p_ban_24m"] <= f["p_ban_36m"] <= 1
    assert "20 past cases" in f["reason"] and "RAC" in f["reason"]


def test_more_advanced_stage_is_anchor():
    m = LeadModel()
    f = forecast({"rac_opinion": date(2023, 1, 1), "clp_atp_adopted": date(2025, 6, 1)}, date(2026, 1, 1), m)
    assert f["stage"] == "clp_atp_adopted"


def test_legally_fixed_date():
    m = LeadModel()
    st = {"omnibus_adopted": date(2025, 12, 1), "ban_applies": date(2026, 5, 1)}
    f = forecast(st, date(2026, 1, 1), m)
    assert f["method"] == "legally_fixed" and f["p_ban_12m"] == 1.0 and f["expected_date"] == "2026-05"
    # before the act was adopted, the applies date is not yet known -> statistical forecast
    f2 = forecast(st, date(2025, 11, 1), m)
    assert f2["method"] != "legally_fixed" and f2["stage"] is None


def test_no_stage_is_none():
    f = forecast({}, date(2026, 1, 1), LeadModel())
    assert f["risk"] == "none" and f["p_ban_36m"] == 0


def test_elapsed_time_lowers_eventual_probability():
    m = LeadModel()
    a = forecast({"rac_opinion": date(2025, 6, 1)}, date(2026, 1, 1), m)
    b = forecast({"rac_opinion": date(2016, 6, 1)}, date(2026, 1, 1), m)  # 10 years with no ban -> stalled
    assert b["p_ban_eventual"] < a["p_ban_eventual"]


def test_exemptions_lower_q():
    evs = hist(10)
    evs += [{"substance_id": f"x{i}", "route": "cmr_art15", "outcome": "exemption",
             "stages": {"rac_opinion": "2012-01-01"}} for i in range(10)]
    q_with = LeadModel.from_history(evs).params("cmr_art15", "rac_opinion")["q"]
    q_without = LeadModel.from_history(hist(10)).params("cmr_art15", "rac_opinion")["q"]
    assert q_with < q_without


def test_pipeline_alias():
    st = stages_from_pipeline([{"stage": "sccs_opinion", "date": "2024-02-01"}])
    assert st == {"sccs_final": date(2024, 2, 1)}


def test_lead_times_json_reader():
    lt = {"stages": {"rac_opinion": {"n": 23, "median": 31, "p10": 20, "p90": 48, "outcome_rate": 0.9}}}
    m = LeadModel.from_lead_times(lt)
    p = m.params("cmr_art15", "rac_opinion")
    assert p["n_cases"] == 23 and abs(p["dist"].median - 31) < 3


def test_lead_times_pairs_schema():
    lt = {"pairs": {"rac_opinion->ban_applies": {"n": 118, "median_days": 1324.0, "p10": 1108.0, "p90": 1575.0}}}
    p = LeadModel.from_lead_times(lt).params("cmr_art15", "rac_opinion")
    assert p["n_cases"] == 118 and abs(p["dist"].median - 1324 / 30.4375) < 2


def test_pending_events_ignored_in_training():
    evs = hist(5) + [{"substance_id": "p", "route": "cmr_art15", "outcome": "annex_ii_ban", "status": "pending_adoption",
                      "stages": {"rac_opinion": "2020-01-01", "ban_applies": "2028-01-01"}}]
    assert LeadModel.from_history(evs).n_events == 5


def test_step_status_handling():
    from app.forecast import forecast_substance
    m = LeadModel()
    base = [{"stage": "wto_notified", "date": "2026-07-08", "status": "occurred"},
            {"stage": "omnibus_adopted", "date": "2026-11-01", "status": "occurred"}]
    sched = {"pipeline": base + [{"stage": "ban_applies", "date": "2027-06-01", "status": "scheduled"}]}
    est = {"pipeline": base[:1] + [{"stage": "ban_applies", "date": "2027-06-01", "status": "estimated"},
                                   {"stage": "clp_atp_adopted", "date": "2026-12-01", "status": "estimated"}]}
    f = forecast_substance(sched, date(2026, 12, 3), m)
    assert f["method"] == "legally_fixed" and f["expected_date"] == "2027-06"
    g = forecast_substance(est, date(2026, 12, 3), m)
    # estimated dates are not facts: no legal fix, estimated clp_atp_adopted ignored; the estimated
    # application date is only used as a draft-proposal point mass
    assert g["method"] != "legally_fixed" and g["stage"] == "wto_notified" and g["point_date"] == "2027-06-01"
    # scheduled date of an adopted act is legally fixed even without an omnibus_adopted step
    sched2 = {"pipeline": [{"stage": "committee_vote", "date": "2026-09-21", "status": "occurred"},
                           {"stage": "ban_applies", "date": "2027-02-01", "status": "scheduled"}]}
    assert forecast_substance(sched2, date(2026, 12, 3), m)["method"] == "legally_fixed"


def test_new_vocabulary_stages():
    st = stages_from_pipeline([{"stage": "bpc_opinion", "date": "2025-01-01"}, {"stage": "rac_opinion_due", "date": "2027-01-01"}])
    assert st == {"bpc_opinion": date(2025, 1, 1)}
    f = forecast(st, date(2026, 1, 1), LeadModel())
    assert f["stage"] == "bpc_opinion" and f["p_ban_36m"] > 0


def test_risk_bucket_from_probabilities_only():
    from app.forecast import risk_bucket
    assert risk_bucket(0.0, 0.027, 0.58) == "likely"
    assert risk_bucket(0.0, 0.09, 0.09) == "none"
    assert risk_bucket(0.0, 0.05, 0.2) == "watch"
    assert risk_bucket(0.79, 0.9, 0.95) == "likely"
    assert risk_bucket(0.8, 0.9, 0.95) == "imminent"
    assert risk_bucket(0, 0, 0, legally_fixed=True) == "imminent"


def test_no_cross_route_pooling_and_no_precedent_cap():
    m = LeadModel.from_history(hist(20))            # only cmr_art15 history
    f = forecast({"bpc_opinion": date(2026, 2, 23)}, date(2026, 12, 3), m, route="biocides")
    assert "no historical precedent" in f["reason"] and "past case" not in f["reason"]
    assert f["risk"] in ("none", "watch") and f["precedent"] is False
    f2 = forecast({"rac_opinion": date(2024, 1, 1)}, date(2026, 12, 3), m, route="cmr_art15")
    assert f2["precedent"] and "20 past cases (cmr_art15)" in f2["reason"] and "36 months" in f2["reason"]
