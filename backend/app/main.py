"""Banwatch API."""
from __future__ import annotations

import os
from datetime import date

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import verify as V
from .backtest import run_backtest
from .data import REPO_DIR, Store
from .forecast import LeadModel, forecast_substance, parse_date
from .inci import Matcher, parse_and_match

app = FastAPI(title="Banwatch API", version="0.1.0")
app.add_middleware(CORSMiddleware,
                   allow_origins=["http://localhost:5173", "http://127.0.0.1:5173",
                                  "http://localhost:4173", "http://127.0.0.1:4173"],
                   allow_origin_regex=os.environ.get("BANWATCH_CORS_REGEX"),
                   allow_methods=["*"], allow_headers=["*"])


class State:
    store: Store
    matcher: Matcher
    model: LeadModel


S = State()


def reload_data():
    S.store = Store.load()
    S.matcher = Matcher(S.store.substances)
    if S.store.history:
        S.model = LeadModel.from_history(S.store.history)
    elif S.store.lead_times:
        S.model = LeadModel.from_lead_times(S.store.lead_times)
    else:
        S.model = LeadModel()


reload_data()


def today() -> date:
    return parse_date(os.environ.get("BANWATCH_TODAY")) or date.today()


# ------------------------------------------------------------------ models
class AnalyzeRequest(BaseModel):
    inci_text: str = Field(..., max_length=20000)
    markets: list[str] = ["EU"]
    as_of: str | None = None          # optional: analyse as if on this date
    verify: bool = False              # re-fetch sources via Keenable (slow); default uses cache only


def evidence_for(sub: dict, as_of: date) -> list[dict]:
    ev = []
    for p in sub.get("pipeline") or []:
        d = parse_date(p.get("date"))
        if d and d > as_of and p.get("stage") != "ban_applies":
            continue
        ev.append({"stage": p.get("stage"), "date": p.get("date"), "detail": p.get("detail"),
                   "source_url": p.get("source_url"), "quote": p.get("quote"),
                   "verified": V.cached(p.get("source_url"), p.get("quote")) if p.get("source_url") else None})
    return sorted(ev, key=lambda e: e["date"] or "", reverse=True)


def substance_view(sub: dict, as_of: date) -> dict:
    return {**{k: sub.get(k) for k in ("id", "name", "inci_names", "synonyms", "cas", "ec", "hazard_class",
                                         "cosmetic_uses", "current_eu_status", "annex_entry")},
            "forecast": forecast_substance(sub, as_of, S.model), "evidence": evidence_for(sub, as_of)}


# ------------------------------------------------------------------ endpoints
@app.get("/api/health")
def health():
    return {"ok": True, "today": today().isoformat(), "data_sources": S.store.sources,
            "generated_at": S.store.generated_at, "n_substances": len(S.store.substances),
            "n_history_events": len(S.store.history), "model": S.model.source,
            "using_fixtures": any(str(v).startswith("fixture") for v in S.store.sources.values()),
            "keenable_configured": V._api_key() is not None}


@app.post("/api/admin/reload")
def admin_reload():
    reload_data()
    return health()


@app.post("/api/analyze")
async def analyze(req: AnalyzeRequest):
    as_of = parse_date(req.as_of) or today()
    matches = parse_and_match(req.inci_text, S.matcher)
    subs = S.store.by_id
    out = []
    for m in matches:
        sub = subs.get(m.substance_id) if m.substance_id else None
        if sub is None:
            out.append({"input": m.input, "matched_id": None, "name": m.input,
                        "match": {"method": "none", "confidence": 0.0},
                        "tracked": False,
                        # explicit: we only track substances with a regulatory pipeline; absence from the
                        # list means "no known pipeline", not "verified allowed".
                        "status_today": "unknown",
                        "status_note": "Not on Banwatch's tracked list: no known EU ban pipeline. Current Annex status not checked.",
                        "forecast": {"risk": "none", "stage": None, "expected_ban_date": None, "expected_date": None,
                                     "interval_80": None, "p_ban_12m": 0.0, "p_ban_24m": 0.0, "p_ban_36m": 0.0,
                                     "route": None, "reason": "No known upstream EU regulatory signal for this ingredient.",
                                     "next_signal": None},
                        "evidence": []})
            continue
        fc = forecast_substance(sub, as_of, S.model)
        status = sub.get("current_eu_status") or "unknown"
        if fc.get("in_force"):
            status = "banned" if status != "restricted" else status
        out.append({"input": m.input, "matched_id": sub["id"], "name": sub.get("name"),
                    "match": {"method": m.method, "confidence": m.confidence, "matched_on": m.matched_name},
                    "tracked": True, "status_today": status, "hazard_class": sub.get("hazard_class"),
                    "cosmetic_uses": sub.get("cosmetic_uses"), "forecast": fc,
                    "evidence": evidence_for(sub, as_of)})

    if req.verify:
        pairs = [(e["source_url"], e["quote"]) for i in out for e in i["evidence"] if e.get("source_url")]
        res = await V.verify_many(pairs)
        for i in out:
            for e in i["evidence"]:
                if e.get("source_url"):
                    e["verified"] = res.get((e["source_url"], e["quote"]))

    n = len(out)
    banned = sum(i["status_today"] == "banned" for i in out)
    restricted = sum(i["status_today"] == "restricted" for i in out)
    at_risk = [i for i in out if i["status_today"] != "banned" and i["forecast"]["risk"] in ("likely", "imminent")]
    watch = sum(i["forecast"]["risk"] == "watch" for i in out)
    if banned:
        headline = f"{banned} ingredient{'s are' if banned > 1 else ' is'} already banned in the EU."
    elif at_risk:
        first = min(at_risk, key=lambda i: i["forecast"].get("expected_date") or "9999")
        headline = (f"{len(at_risk)} of {n} ingredients are likely to be banned or restricted within 3 years; "
                    f"earliest: {first['name']} (~{first['forecast'].get('expected_date')}).")
    elif watch:
        headline = f"No likely bans in 3 years; {watch} ingredient{'s' if watch > 1 else ''} on the watch list."
    else:
        headline = f"None of the {n} ingredients has a known EU ban pipeline."
    return {"as_of": as_of.isoformat(), "markets": req.markets, "ingredients": out,
            "summary": {"n": n, "banned": banned, "restricted": restricted, "at_risk": len(at_risk),
                        "watch": watch, "untracked": sum(not i["tracked"] for i in out), "headline": headline}}


@app.get("/api/substances")
def list_substances(as_of: str | None = None):
    d = parse_date(as_of) or today()
    rows = []
    for s in S.store.substances:
        fc = forecast_substance(s, d, S.model)
        rows.append({k: s.get(k) for k in ("id", "name", "inci_names", "cas", "hazard_class", "current_eu_status")}
                    | {"risk": fc["risk"], "stage": fc["stage"], "expected_date": fc["expected_date"],
                       "p_ban_12m": fc["p_ban_12m"], "p_ban_24m": fc["p_ban_24m"], "p_ban_36m": fc["p_ban_36m"]})
    order = {"imminent": 0, "likely": 1, "watch": 2, "none": 3}
    rows.sort(key=lambda r: (order[r["risk"]], -r["p_ban_36m"], r["name"] or ""))
    return {"as_of": d.isoformat(), "n": len(rows), "substances": rows}


@app.get("/api/substances/{sid}")
def get_substance(sid: str, as_of: str | None = None):
    sub = S.store.by_id.get(sid)
    if not sub:
        raise HTTPException(404, f"unknown substance {sid}")
    return substance_view(sub, parse_date(as_of) or today())


@app.post("/api/substances/{sid}/verify")
async def verify_substance(sid: str, force: bool = False):
    sub = S.store.by_id.get(sid)
    if not sub:
        raise HTTPException(404, f"unknown substance {sid}")
    pairs = [(p.get("source_url"), p.get("quote")) for p in sub.get("pipeline") or [] if p.get("source_url")]
    res = await V.verify_many(pairs, force=force)
    return {"id": sid, "results": [{"source_url": u, "quote": q, "verified": res.get((u, q))} for u, q in pairs]}


@app.get("/api/backtest")
def backtest(as_of: str = Query("2024-01-01"), threshold: float = 0.5):
    d = parse_date(as_of)
    if not d:
        raise HTTPException(400, "as_of must be YYYY-MM-DD")
    if not S.store.history:
        raise HTTPException(503, "no history data loaded")
    res = run_backtest(S.store.history, d, today=today(), threshold=threshold)
    res["data_source"] = S.store.sources.get("history")
    return res


# ------------------------------------------------------------------ CREEM placeholders
# Intended flow (wired by teammate):
#  1. Free: /api/analyze shows risk buckets for all ingredients.
#  2. "Full report" (one-off credit): POST /api/checkout {"product": "report"} -> create CREEM checkout
#     (POST https://test-api.creem.io/v1/checkouts, header x-api-key, body {product_id, success_url,
#     request_id, metadata:{report_id}}) -> return checkout_url; frontend redirects.
#  3. "Watch my products" (subscription): same with the subscription product_id; on webhook
#     subscription.active we store the user's INCI lists and re-run analyze when data changes.
#  4. CREEM POSTs events to /api/webhooks/creem (checkout.completed, subscription.active/canceled);
#     verify the `creem-signature` header (HMAC-SHA256 of raw body with the webhook secret) before trusting.
#  Test card: 4111 1111 1111 1111.
class CheckoutRequest(BaseModel):
    product: str = "report"            # "report" | "watch"
    email: str | None = None
    report_id: str | None = None


@app.post("/api/checkout")
def checkout(req: CheckoutRequest):
    return {"status": "stub", "product": req.product, "checkout_url": None,
            "message": "CREEM checkout not wired yet (placeholder). See backend/README.md#payments."}


@app.post("/api/webhooks/creem")
async def creem_webhook(request: Request):
    body = await request.body()
    # TODO(teammate): verify creem-signature HMAC with CREEM_WEBHOOK_SECRET, then grant credit / activate watch.
    return {"received": True, "bytes": len(body), "status": "stub"}


# ------------------------------------------------------------------ static frontend
from pathlib import Path
DIST = Path(os.environ.get("BANWATCH_FRONTEND_DIST") or REPO_DIR / "frontend" / "dist")
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets") if (DIST / "assets").exists() else None

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        f = DIST / path
        if path and f.is_file() and DIST in f.resolve().parents:
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
