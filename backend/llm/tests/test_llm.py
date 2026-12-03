import json
import math
import random
from datetime import date, timedelta

import pytest

from backend.llm import adjust as adj
from backend.llm import calibration, config, evidence, ocr
from backend.llm import adjust_forecast, fit_platt

TODAY = date.today().isoformat()
SUB = {
    "id": "thfma", "name": "Tetrahydrofurfuryl methacrylate", "inci_names": ["Tetrahydrofurfuryl Methacrylate"],
    "cas": ["2455-24-5"], "current_eu_status": "allowed", "route": "cmr_art15",
    "pipeline": [
        {"stage": "clp_atp_adopted", "date": "2025-06-20", "detail": "ATP 23", "source_url": "https://a.eu/1",
         "quote": "Delegated Regulation (EU) 2025/1222 ...", "quote_verified": True},
        {"stage": "wto_notified", "date": "2026-07-08", "detail": "WTO", "source_url": "https://a.eu/2",
         "quote": "On 8 July 2026 the Commission notified the WTO", "quote_verified": True},
    ],
}
BASE = {"stage": "wto_notified", "route": "cmr_art15", "p_ban_12m": 0.6, "p_ban_24m": 0.85,
        "p_ban_36m": 0.9, "expected_date": "2027-02", "reason": "demo"}


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path):
    for k in ("VERDA_API_KEY", "LLM_THIRD_BASE_URL", "LLM_THIRD_API_KEY", "LLM_THIRD_MODEL",
              "BANWATCH_LLM_DISABLED", "BANWATCH_LLM_MOCK"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(config, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(config, "CALIBRATION_PATH", tmp_path / "calibration.json")
    adj._CACHE.clear()


def fake_call(deltas_by_member):
    def call(member, messages, json_mode=True, seed=None):
        d = deltas_by_member[member.name]
        content = d if isinstance(d, str) else json.dumps(
            {"delta_logit": d, "key_evidence": ["E1", "E99"], "rationale": "r", "would_change_mind": "w"})
        return {"content": content, "model": member.model, "mock": True,
                "usage": {"prompt_tokens": 1000, "completion_tokens": 100}, "cost_usd": 0.001}
    return call


def test_disabled_returns_anchor(monkeypatch):
    out = adjust_forecast(SUB, BASE, enabled=False)
    assert out["p_ban_12m"] == 0.6 and out["llm"]["enabled"] is False
    monkeypatch.setenv("BANWATCH_LLM_DISABLED", "1")
    assert adjust_forecast(SUB, BASE)["llm"]["enabled"] is False


def test_historical_as_of_refused():
    out = adjust_forecast(SUB, BASE, as_of="2024-01-01", use_search=False)
    assert out["llm"]["enabled"] is False and "backtest" in out["llm"]["reason"]
    assert out["p_ban_24m"] == 0.85


def test_mock_end_to_end_is_labelled():
    out = adjust_forecast(SUB, BASE, use_search=False)
    llm = out["llm"]
    assert llm["mock"] is True and "MOCK" in llm["label"]
    assert llm["n_models_ok"] == 3 and all(len(m["samples"]) == 2 for m in llm["members"])
    assert abs(llm["delta_logit_applied"]) <= 1.0
    for h in adj.HORIZONS:
        assert 0.02 <= out[h] <= 0.98
    assert out["anchor"]["p_ban_12m"] == 0.6
    assert out["p_ban_12m"] <= out["p_ban_24m"] <= out["p_ban_36m"]   # common shift keeps order


def test_median_across_models(monkeypatch):
    names = [m.name for m in config.ensemble()]
    monkeypatch.setattr(adj, "mock_chat", fake_call(dict(zip(names, [-0.2, 0.5, 0.9]))))
    out = adjust_forecast(SUB, BASE, use_search=False)
    assert out["llm"]["delta_logit_median"] == 0.5
    expect = 1 / (1 + math.exp(-(math.log(0.6 / 0.4) + 0.5)))
    assert out["p_ban_12m"] == pytest.approx(expect, abs=1e-4)
    # evidence ids not in the pack are dropped from the trace
    assert out["llm"]["members"][0]["samples"][0]["key_evidence"] == ["E1"]


def test_hard_cap_and_clip(monkeypatch):
    names = [m.name for m in config.ensemble()]
    monkeypatch.setattr(adj, "mock_chat", fake_call(dict(zip(names, [9, 9, 9]))))
    out = adjust_forecast(SUB, BASE, use_search=False)
    assert out["llm"]["capped"] is True and out["llm"]["delta_logit_applied"] == 1.0
    assert out["llm"]["members"][0]["delta_logit"] == config.MAX_ABS_DLOGIT_PER_MODEL
    assert out["p_ban_36m"] == 0.98 or out["p_ban_36m"] < 0.98
    hi = dict(BASE, p_ban_36m=0.995)
    assert adjust_forecast(SUB, hi, use_search=False)["p_ban_36m"] == 0.98


def test_bad_member_output_is_skipped(monkeypatch):
    names = [m.name for m in config.ensemble()]
    monkeypatch.setattr(adj, "mock_chat", fake_call(dict(zip(names, ["not json", 0.4, "```json\n{\"delta_logit\": 0.2}\n```"]))))
    out = adjust_forecast(SUB, BASE, use_search=False)
    assert out["llm"]["n_models_ok"] == 2
    assert out["llm"]["delta_logit_median"] == pytest.approx(0.3)
    assert out["llm"]["members"][0]["samples"][0]["ok"] is False


def test_all_members_fail_returns_anchor(monkeypatch):
    names = [m.name for m in config.ensemble()]
    monkeypatch.setattr(adj, "mock_chat", fake_call(dict.fromkeys(names, "garbage")))
    out = adjust_forecast(SUB, BASE, use_search=False)
    assert out["llm"]["applied"] is False and out["p_ban_12m"] == pytest.approx(0.6)


def test_strict_as_of_cutoff(monkeypatch):
    as_of = "2026-01-01"
    items = evidence.pipeline_evidence(SUB, as_of)
    assert [i["date"] for i in items] == ["2025-06-20"]
    seen = {}

    def fake_search(q, as_of=None, max_results=5, lookback_days=730):
        seen["as_of"] = as_of
        return [{"url": "https://x/old", "title": "old", "snippet": "s", "acquired_at": "2025-12-01T00:00:00Z"},
                {"url": "https://x/new", "title": "new", "snippet": "s", "published_at": "2026-03-01"},
                {"url": "https://x/undated", "title": "u", "snippet": "s"}]
    monkeypatch.setattr(evidence, "keenable_search", fake_search)
    pack = evidence.build_pack(SUB, as_of=as_of, use_search=True)
    urls = [i["url"] for i in pack["items"]]
    assert "https://x/old" in urls and "https://x/new" not in urls and "https://x/undated" not in urls
    assert seen["as_of"] == as_of
    assert pack["n_sources"] == 2 and [i["id"] for i in pack["items"]] == ["E1", "E2"]
    # without as_of, undated live results are kept
    pack2 = evidence.build_pack(SUB, use_search=True)
    assert "https://x/undated" in [i["url"] for i in pack2["items"]]


def test_platt_fit_loo_and_apply(tmp_path):
    rng = random.Random(0)
    pairs = []
    for _ in range(80):     # engine is overconfident: true prob is a shrunk version of p
        p = rng.uniform(0.02, 0.98)
        true = 1 / (1 + math.exp(-0.4 * math.log(p / (1 - p))))
        pairs.append((p, int(rng.random() < true)))
    params = fit_platt(pairs, lam=0.1)
    assert params["a"] < 1.0 and params["use"] is True
    assert params["loo"]["cal_logloss"] < params["loo"]["raw_logloss"]
    saved = json.loads(config.CALIBRATION_PATH.read_text())
    assert saved["default"]["a"] == params["a"]
    q, applied = calibration.apply_calibration(0.95)
    assert applied and q < 0.95
    # and adjust_forecast uses it
    out = adjust_forecast(SUB, BASE, use_search=False)
    assert out["llm"]["calibration_applied"] is True


def test_platt_not_used_when_it_does_not_help():
    pairs = [(0.2, 0), (0.8, 1), (0.3, 0), (0.7, 1), (0.6, 1), (0.4, 0)]
    params = fit_platt(pairs, save=False)
    q, applied = calibration.apply_calibration(0.7, calib={"default": dict(params, use=False)})
    assert not applied and q == 0.7


def test_ocr_postprocess():
    raw = "Ingredients: Aqua; Glycerin, Caprylic/Capric\nTriglyceride, Tetrahydro-\nfurfuryl Methacrylate, Parfum (Fragrance, Huile), CI 77891."
    assert ocr.postprocess(raw) == ("Aqua, Glycerin, Caprylic/Capric Triglyceride, Tetrahydrofurfuryl Methacrylate, "
                                    "Parfum (Fragrance, Huile), CI 77891")
    assert ocr.postprocess("NONE") == ""


def test_ocr_mock_and_mime():
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 10
    assert ocr._mime(png) == "image/png"
    text, trace = ocr.ocr_label(png, return_trace=True)
    assert trace["mock"] is True and "MOCK" in text
