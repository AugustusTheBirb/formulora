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
