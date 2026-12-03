# Banwatch backend

FastAPI service: INCI label parsing → substance matching → statistical ban forecast with cited evidence → self-backtest.

## Run

```bash
cd backend
uv venv .venv && uv pip install --python .venv/bin/python fastapi uvicorn pydantic httpx pytest rapidfuzz python-multipart
.venv/bin/uvicorn app.main:app --reload --port 8077      # 8000 is taken on the dev box
.venv/bin/python -m pytest -q tests
```

Data resolution per file (first hit wins): `$BANWATCH_SUBSTANCES|HISTORY|LEAD_TIMES` (per-file path) →
`$BANWATCH_DATA_DIR/<file>` → `<repo>/data/<file>` → `git show data-pipeline|data-history|main:data/<file>` →
`backend/fixtures/<file>` (fixtures are illustrative, flagged by `using_fixtures` in `/api/health`).
`POST /api/admin/reload` picks up new data without a restart. Other env: `BANWATCH_TODAY` (pin "today"),
`BANWATCH_FRONTEND_DIST` (serve a built frontend; default `<repo>/frontend/dist`), `BANWATCH_LLM=1` (LLM layer on by default),
`KEENABLE_API_KEY` (read from env or the repo `.env`; never logged). CORS: localhost:5173/4173.

## The model in 10 lines

1. A substance's state = its most advanced *known* upstream stage `s` (CLH intention → RAC opinion → CLP ATP → WTO notification → committee vote → Omnibus; SCCS and REACH routes likewise).
2. From `history.json` (past bans/restrictions/exemptions) we learn, per (route, stage): lead time `L = ban_applies − date(s)` and `q = P(ends in ban/restriction)`.
3. `L` ~ kernel-smoothed empirical distribution in log-space if n ≥ 10, else a log-normal shrunk towards a documented prior (3 pseudo-obs); `q` ~ Beta-Binomial with prior pseudo-count 4. If history holds no non-ban outcomes, `q` stays at the prior (selection bias makes counts uninformative).
4. Condition on `e` = months elapsed with no ban yet: `P(ban ≤ h) = q·(F(e+h) − F(e)) / (q·(1−F(e)) + 1 − q)`. A stalled substance therefore loses probability.
   *CMR overrides (scripts/calib/eval.py, act-grouped CV + 2024+ hold-out):* once a CLP ATP fixes a future applicability date, `P(ban on that date)` is learned over all resolved CMR cases (exemptions = misses; a visible SCCS assessment flags a likely exemption); at the RAC stage, 12/24-month probabilities come from a semi-Markov chain RAC→ATP adoption (Kaplan-Meier, censored) → ATP applicability (empirical lag).
5. Point masses: (a) CMR route with a known CLP applicability date: the ban applies on that date with the empirical alignment rate (127/127 in history); (b) a draft measure (WTO/committee) proposing or implying an application date: kept with prior weight 0.7.
6. Expected date and 80% interval = quantiles 0.5 / 0.1 / 0.9 of `L | L > e` (conditional on a ban happening).
7. A date fixed in an adopted act (`ban_applies` after Omnibus adoption, or step status `scheduled`) is legally set: p = 1 from that date. `estimated` steps are never treated as facts.
8. Risk from probabilities only: imminent (legally fixed date, or p12 ≥ .8), likely (p36 ≥ .5), watch (p36 ≥ .1), else none. Statistics are never pooled across routes; a route with no resolved history (e.g. biocides) gets an explicit low prior (P(ban) ≤ .30), says "no historical precedent for this route", and is capped at watch.
9. Every forecast carries a plain-English reason naming the stage, n past cases, median and range of lead time, and the next signal to watch.
10. The optional LLM layer (`backend/llm`, other branch) may shift live forecasts (±1 logit, clipped to [0.02, 0.98]); the backtest never uses it.

### Priors (used alone when no history exists, and as shrinkage targets)

| stage | median months to ban | σ (log) | P(ban) |
|---|---|---|---|
| clh_intention | 60 | .45 | .55 |
| clh_proposal | 50 | .40 | .65 |
| rac_opinion | 36 | .35 | .85 |
| clp_atp_draft_notified | 26 | .35 | .90 |
| clp_atp_adopted / published | 20 / 17 | .35 | .93 / .94 |
| wto_notified | 12 | .40 | .95 |
| committee_vote | 5 | .45 | .97 |
| omnibus_adopted / published | 6 / 5 | .50 | .99 |
| sccs_mandate / preliminary / final | 48 / 36 / 26 | .45/.40/.40 | .50/.65/.75 |
| reach_annex_xv / rac / seac / adopted | 48 / 36 / 30 / 18 | .40–.50 | .65/.75/.85/.99 |
| no_defence | 30 | .45 | .85 |

`bpc_opinion` borrows `rac_opinion` statistics, `bpr_assessment` borrows `clh_proposal`. `rac_opinion_due` and `exemption_request` are kept as evidence only.
Category 2 CMRs (no automatic Art. 15 ban) get `q × 0.4`.

## Backtest

`GET /api/backtest?as_of=YYYY-MM-DD`: the model is refitted on events resolved by `as_of`, using only their stage dates ≤ `as_of`;
each unresolved event is forecast from `known_stages(as_of)` (applies-dates count as known from the adoption of the act fixing them),
then scored against what happened: hit rate/precision at threshold 0.5, Brier vs climatology, calibration bins, date error,
80%-interval coverage, per-substance hits and misses, and a headline block for Omnibus VIII (bans applying 1 May 2026).
`metrics_forecast_only` excludes cases whose date was already set in law. `pending*` events are skipped (outcome not realised).
Leakage tests (`tests/test_backtest.py`) mutate every stage not knowable on `as_of` and assert predictions are unchanged.
Caveat: history contains mostly substances that *were* banned (96%; the only negatives are 6 Art. 15 exemptions), so precision is an upper bound. The `sample` block of the response reports this and splits false alarms into timing errors vs wrong substances. Outcome rates `q` are learned from data only for routes that contain negatives; otherwise the prior is used.

## API

```bash
curl -s localhost:8077/api/health
curl -s -X POST localhost:8077/api/analyze -H 'content-type: application/json' \
  -d '{"inci_text":"Aqua, Glycerin, Tetrahydrofurfuryl Methacrylate, Benzophenone-2, Bourgeonal", "markets":["EU"]}'
#   optional fields: "as_of":"2024-01-01", "verify":true (Keenable re-fetch), "llm":true
curl -s -X POST localhost:8077/api/analyze-image -F image=@label.jpg     # needs backend/llm (ocr_label), else 501
curl -s localhost:8077/api/substances
curl -s localhost:8077/api/substances/bourgeonal
curl -s -X POST localhost:8077/api/substances/bourgeonal/verify          # Keenable fetch, cached in cache/verify.json
curl -s 'localhost:8077/api/backtest?as_of=2024-01-01'
```

Unmatched ingredients: `matched_id: null`, `tracked: false`, `status_today: "unknown"`, `risk: "none"`.
This means *no known EU ban pipeline*, not "verified allowed": Banwatch tracks pipeline substances, not the full Annexes.
Matching: exact INCI/synonym (1.0/0.97), CAS (1.0), CI number (1.0), counter-ion stripped (0.85, never strips zinc), fuzzy (rapidfuzz ratio ≥ 88 → 0.6–0.9).

Evidence `verified`: `true/false` from the verification cache, `null` if never checked. Keenable is called only with `verify=true` or the verify endpoint.

## Payments (placeholder) {#payments}

`POST /api/checkout {"product":"report"|"watch"}` and `POST /api/webhooks/creem` are stubs. Intended flow:
one-off **report credit** and a **"watch my products"** subscription. Checkout: `POST https://test-api.creem.io/v1/checkouts`
(`x-api-key`, `{product_id, success_url, request_id, metadata}`) → return `checkout_url`. The webhook verifies the `creem-signature`
HMAC-SHA256 of the raw body, then grants the credit (`checkout.completed`) or activates watching (`subscription.active`).
Test card 4111 1111 1111 1111.
