import os
os.environ["BANWATCH_DATA_DIR"] = str(__import__("pathlib").Path(__file__).resolve().parent.parent / "fixtures")
from fastapi.testclient import TestClient
from app.main import app

c = TestClient(app)


def test_health():
    assert c.get("/api/health").json()["ok"]


def test_analyze_contract():
    r = c.post("/api/analyze", json={"inci_text": "Aqua, Glycerin, Trimethylbenzoyl Diphenylphosphine Oxide", "markets": ["EU"]}).json()
    assert r["summary"]["n"] == 3 and r["summary"]["banned"] == 1
    for i in r["ingredients"]:
        assert {"input", "matched_id", "name", "status_today", "forecast", "evidence"} <= set(i)
        assert i["status_today"] in ("allowed", "restricted", "banned", "unknown")
        assert i["forecast"]["risk"] in ("none", "watch", "likely", "imminent")
    assert r["ingredients"][0]["status_today"] == "unknown" and r["ingredients"][0]["tracked"] is False


def test_substances_and_backtest():
    s = c.get("/api/substances").json()
    assert s["n"] > 0
    sid = s["substances"][0]["id"]
    assert c.get(f"/api/substances/{sid}").json()["id"] == sid
    assert c.get("/api/substances/nope").status_code == 404
    b = c.get("/api/backtest?as_of=2024-01-01").json()
    assert b["n_predictions"] > 0 and "12m" in b["metrics"]


def test_creem_stubs():
    assert c.post("/api/checkout", json={"product": "report"}).json()["status"] == "stub"
    assert c.post("/api/webhooks/creem", content=b"{}").json()["received"]


def test_llm_hook_live_only_and_clipped(monkeypatch):
    import types, app.main as M
    calls = []

    def adjust_forecast(substance, base, as_of=None, enabled=True):
        calls.append(substance["id"])
        return {"p_ban_12m": 0.999, "p_ban_24m": 0.0001, "p_ban_36m": 0.5, "llm": {"applied": True, "delta_logit": 1}}

    fake = types.SimpleNamespace(adjust_forecast=adjust_forecast, ocr_label=lambda b: "Aqua, Fixture Rac Ester")
    monkeypatch.setattr(M, "_LLM_MOD", fake)
    r = c.post("/api/analyze", json={"inci_text": "Fixture Rac Ester, Trimethylbenzoyl Diphenylphosphine Oxide", "llm": True}).json()
    fc = r["ingredients"][0]["forecast"]
    assert r["llm_adjusted"] and fc["p_ban_12m"] == 0.98 and fc["p_ban_24m"] == 0.02 and "statistical" in fc
    assert r["ingredients"][1]["forecast"]["p_ban_12m"] == 1.0          # legally fixed: not adjusted
    assert calls == ["fixture-pipeline-rac"]
    calls.clear()
    c.get("/api/backtest?as_of=2024-01-01")
    assert calls == []                                                   # never in backtests
    r = c.post("/api/analyze", json={"inci_text": "Fixture Rac Ester"}).json()   # default off (env unset)
    assert not r["llm_adjusted"]
    img = c.post("/api/analyze-image", files={"image": ("l.jpg", b"\xff\xd8xx", "image/jpeg")}).json()
    assert img["ocr_text"].startswith("Aqua") and img["summary"]["n"] == 2


def test_analyze_image_stub_without_llm(monkeypatch):
    import app.main as M
    monkeypatch.setattr(M, "_LLM_MOD", False)
    r = c.post("/api/analyze-image", files={"image": ("l.jpg", b"x", "image/jpeg")})
    assert r.status_code == 501
