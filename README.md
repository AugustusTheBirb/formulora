# Formulora

**See EU cosmetic ingredient bans coming, years ahead.**

Paste an INCI list or snap a product label. Formulora tells you, for every ingredient, its EU status today and how likely it is to be banned or restricted in the next 12, 24 and 36 months, with an expected date, an 80% range, a plain-English reason and the cited documents behind it.

Built in one day at the Arctic Express Hackathon 2026 (CREEM × Keenable track).

## Why

Checking a formula against today's EU annexes is a solved, crowded market (from about €25 a screen). Brands still get caught out, because they learn about a ban when the act is published, often with no sell-through period. Bans don't come out of nowhere, though: each one follows public steps, years in advance.

| Step (CMR route, Art. 15 of Reg. 1223/2009) | Median time to the ban, 176 past EU cases |
|---|---|
| ECHA risk committee (RAC) opinion | 44 months |
| CLP Annex VI amendment (ATP) published | 19 months |
| WTO notification of the draft Omnibus act | 12 months |
| Omnibus act adopted | date fixed in law |

The SCCS route (Art. 31) and REACH restrictions are modelled the same way.

## How it works

```
label photo ──► Verda vision model (OCR) ─┐
INCI text ────────────────────────────────┴─► parse + match (INCI, synonyms, CAS, fuzzy)
                                               │
              data/substances.json ◄───────────┤  56 substances currently in the EU pipeline,
              (147 dated steps, every quote     │  each step with source URL + verbatim quote
               verified against the source)     ▼
              data/history.json ──► statistical engine: stage → lead-time distribution × P(ban),
              (192 past EU bans/restrictions,      conditioned on time already elapsed; dates fixed
               dates parsed from EUR-Lex)           in law become certainties
                                               │
                         optional, live only ──► LLM panel on Verda (DeepSeek V4.1 Flash, Kimi K3.1 Pro):
                                               │  fresh Keenable evidence, median adjustment in
                                               │  log-odds, capped at ±1 around the statistical anchor
                                               ▼
                                   report: status today, P(ban) 12/24/36 mo, date + 80% range,
                                   reason, next signal to watch, cited evidence
```

### Sponsors, and what each one does

- **Keenable**: all regulatory research. Building the substance pipeline and the history of past bans (search, page fetch, SELECT extraction); fresh evidence for each live forecast; re-checking that each quoted sentence still appears on its source page (`POST /api/substances/{id}/verify`). Planned: Keenable Monitors on new RAC/SCCS opinions and WTO notifications to drive the "watch my products" alerts.
- **CREEM**: payments. A one-off €49 product report and a €29/month subscription that watches a whole product range (`POST /api/checkout`, `POST /api/webhooks/creem`).
- **Verda Inference**: EU-hosted open-weight models. Label OCR and the live forecast-adjustment panel. About $0.0001 per label and about $0.05 per at-risk ingredient. See [docs/VERDA.md](docs/VERDA.md).

## Does it work? Honest backtest

The model was frozen at 16 dates from January 2018 to July 2025, using only what was public at each date, and asked whether each substance already in the pipeline would be banned within 12, 24 and 36 months. Model choices were scored with **act-grouped cross-validation** (an Omnibus act never trains its own forecast), and checked on a **hold-out** of origins from 2024.

| Horizon | Brier score | Always predicting the base rate | Skill |
|---|---|---|---|
| 12 months | 0.028 | 0.146 | 81% |
| 24 months | 0.092 | 0.246 | 63% |
| 36 months | 0.156 | 0.213 | 27% |

- **Headline case:** frozen on 1 January 2024, the model flagged all 18 substances that Omnibus VIII banned on 1 May 2026.
- **The first version was badly calibrated in the middle range** (24-month skill 48%). The cause was timing on the CMR route: it ignored dates already fixed by CLP amendments and used one too-short lead time from RAC opinions. Fixing both raised the skill above. Reliability diagrams, before and after: [docs/calibration](docs/calibration/index.html).

**Caveats.**
- About 900 forecasts come from only about 20 regulatory acts, so the gains are indicative.
- The history is mostly substances that did end up regulated, so absolute ban rates lean high.
- Middle probabilities at 12 months remain unreliable.
- The LLM layer is never backtested: models memorise the 2018–2026 bans, so a historical score would be leaked.

## Run it

```bash
# backend (FastAPI)
cd backend && uv venv .venv && uv pip install --python .venv/bin/python fastapi uvicorn pydantic httpx pytest rapidfuzz python-multipart
.venv/bin/uvicorn app.main:app --port 8077
.venv/bin/python -m pytest -q tests          # 41 tests, including point-in-time leakage tests

# frontend (React + Vite)
cd frontend/app && npm install && npm run dev  # proxies /api to :8077
```

Keys go in a gitignored `.env`: `KEENABLE_API_KEY`, `VERDA_API_KEY`, and CREEM keys. Without a Verda key the LLM layer runs in a clearly labelled mock mode.

## Repo map

| Path | What |
|---|---|
| `backend/app/` | API, INCI matching, forecast engine, backtest, evidence verification |
| `backend/llm/` | Verda LLM panel, label OCR, Platt calibration hook |
| `data/substances.json` | current pipeline: 56 substances, 147 cited steps |
| `data/history.json` | 192 past EU bans, restrictions and exemptions with stage dates |
| `scripts/pipeline`, `scripts/history` | how the datasets were built (Keenable + EUR-Lex) |
| `scripts/calib/eval.py` | rolling-origin, act-grouped evaluation harness |
| `docs/` | calibration report, Verda write-up |
| `frontend/` | landing drafts and the React app |

Not legal advice. Forecasts are probabilities; always confirm with your EU safety assessor.
