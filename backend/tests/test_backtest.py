"""Leakage tests: nothing dated after as_of may change a backtest prediction."""
import copy
import json
from datetime import date
from pathlib import Path

from app.backtest import run_backtest
from app.forecast import known_stages, stages_from_event

HIST = json.loads((Path(__file__).resolve().parent.parent / "fixtures" / "history.json").read_text())["events"]
AS_OF = date(2024, 1, 1)
KEYS = ("p_ban_12m", "p_ban_24m", "p_ban_36m", "expected_date", "interval_80", "stage")


def preds(events):
    r = run_backtest(events, AS_OF, today=date(2026, 12, 3))
    return {p["substance_id"]: tuple(str(p[k]) for k in KEYS) for p in r["predictions"]}, r


def test_future_stages_do_not_change_predictions():
    base, _ = preds(HIST)
    mutated = copy.deepcopy(HIST)
    for ev in mutated:
        st = ev["stages"]
        visible = known_stages(stages_from_event(ev), AS_OF)
        for k, v in list(st.items()):
            # every stage NOT knowable on as_of (incl. applies-dates of acts adopted later) is moved
            if v and k not in visible and k != "ban_applies":
                # shift future-dated stages wildly (keeps them after as_of) and add a bogus future stage
                st[k] = "2029-01-01"
        # (exemptions have no explicit decision date; their resolution is proxied by their last stage,
        #  so adding a post-as_of stage to an exemption legitimately changes whether it was resolved)
        if not st.get("wto_notified") and ev["outcome"] != "exemption":
            st["wto_notified"] = "2030-06-01"
    mut, _ = preds(mutated)
    assert base == mut


def test_future_outcomes_do_not_change_training():
    """Changing ban dates that lie after as_of must not alter any prediction (they're outcomes, not inputs)."""
    base, _ = preds(HIST)
    mutated = copy.deepcopy(HIST)
    for ev in mutated:
        b = ev["stages"].get("ban_applies")
        if b and b > AS_OF.isoformat() and not any(
                ev["stages"].get(k) and ev["stages"][k] <= AS_OF.isoformat() for k in ("omnibus_adopted", "omnibus_published")):
            ev["stages"]["ban_applies"] = "2031-01-01"
    mut, _ = preds(mutated)
    assert base == mut


def test_visible_stages_all_before_as_of():
    _, r = preds(HIST)
    for p in r["predictions"]:
        for k, v in p["visible_stages"].items():
            assert v <= AS_OF.isoformat() or k in ("ban_applies", "clp_atp_applies")


def test_known_stages_gate():
    st = {"rac_opinion": date(2023, 1, 1), "clp_atp_adopted": date(2024, 7, 1), "clp_atp_applies": date(2026, 5, 1)}
    assert known_stages(st, AS_OF) == {"rac_opinion": date(2023, 1, 1)}
    assert set(known_stages(st, date(2024, 8, 1))) == {"rac_opinion", "clp_atp_adopted", "clp_atp_applies"}


def test_training_set_excludes_unresolved():
    _, r = preds(HIST)
    resolved = sum(1 for e in HIST if (e["stages"].get("ban_applies") or "9999") <= AS_OF.isoformat()
                   or (e["outcome"] == "exemption" and max(v for v in e["stages"].values() if v) <= AS_OF.isoformat()))
    assert r["model"]["n_training_events"] == resolved
    names = {p["substance_id"] for p in r["predictions"]}
    assert "butylphenyl-methylpropional" not in names   # banned 2022 -> training, not prediction


def test_metrics_shape():
    _, r = preds(HIST)
    m = r["metrics"]["24m"]
    assert 0 <= m["brier"] <= 1 and m["n"] == r["n_predictions"]
    assert r["headline"]["n"] >= 1


def test_atp_rule_ignores_future_outcomes_and_sccs_stages():
    """The structural CMR rule (ban on the CLP applicability date unless an exemption) must learn its rate only
    from cases resolved by as_of and flag exemptions only from SCCS stages dated <= as_of."""
    base, _ = preds(HIST)
    mutated = copy.deepcopy(HIST)
    for ev in mutated:
        st = ev["stages"]
        b = st.get("ban_applies")
        if ev["route"] == "cmr_art15" and b and b > AS_OF.isoformat():
            st["sccs_final"] = "2029-06-01"            # SCCS opinion that only appears after as_of
            if ev["outcome"] != "exemption" and not any(
                    st.get(k) and st[k] <= AS_OF.isoformat() for k in ("omnibus_adopted", "omnibus_published")):
                ev["outcome"] = "exemption"           # outcome flips after as_of
                st["ban_applies"] = "2031-01-01"
    mut, _ = preds(mutated)
    assert base == mut


def test_atp_rule_rate_uses_exemptions_as_misses():
    from app.forecast import LeadModel
    evs = [{"route": "cmr_art15", "outcome": "annex_ii_ban", "status": "applied",
            "stages": {"clp_atp_adopted": "2019-01-01", "clp_atp_applies": "2020-05-01", "ban_applies": "2020-05-01"}},
           {"route": "cmr_art15", "outcome": "exemption", "status": "applied",
            "stages": {"clp_atp_adopted": "2019-01-01", "clp_atp_applies": "2020-05-01", "sccs_final": "2019-06-01",
                       "ban_applies": "2020-05-01"}}]
    m = LeadModel.from_history(evs, as_of=date(2021, 1, 1))
    assert m.atp_rule_rate(False)[1:] == (1, 2)
    assert m.atp_rule_rate(True)[1:] == (0, 1)


def test_semi_markov_rac_is_point_in_time():
    """RAC -> ATP waits: an ATP adopted after as_of is invisible (the case is censored at as_of instead)."""
    from app.forecast import LeadModel
    evs = [{"route": "cmr_art15", "outcome": "annex_ii_ban", "status": "applied",
            "stages": {"rac_opinion": "2020-01-01", "clp_atp_adopted": "2021-01-01", "clp_atp_applies": "2022-08-01",
                       "ban_applies": "2022-08-01"}}]
    m = LeadModel.from_history(evs, as_of=date(2020, 7, 1))
    assert m.atp_apply_lags == [] and len(m.rac_atp_obs) == 1 and m.rac_atp_obs[0][1] is False
    m2 = LeadModel.from_history(evs, as_of=date(2021, 6, 1))
    assert m2.rac_atp_obs[0][1] is True and len(m2.atp_apply_lags) == 1
