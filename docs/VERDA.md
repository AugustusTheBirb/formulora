# Banwatch on Verda

Banwatch forecasts which cosmetic ingredients the EU is likely to ban or restrict, and when. It
works from the earlier regulatory stages that come before a ban: SCCS opinions, RAC opinions, CLP
ATP adoption, WTO notifications and omnibus acts. This page explains what runs on Verda, why we
picked it, and what it costs.

## From idea to prototype

1. **Idea.** Brands only find out about an EU ingredient ban when the omnibus act is
   published. By then reformulation is a rush job. The upstream stages are public and usually
   come 1–3 years earlier, so a ban can be forecast from them.
2. **Outside view first.** The core is a statistical engine (`backend/`, separate module). It
   fits empirical lead times and outcome rates for each regulatory stage from past EU cosmetic
   bans (`data/history.json`). For example: "substances at WTO-notification stage were banned
   within N months in X% of cases". This engine is the only part that is backtested.
3. **Inside view on Verda.** Base rates miss substance-specific signals, such as an industry
   exemption dossier sent to the SCCS, a Commission delay or a member-state objection. Public
   write-ups of AI forecasting bots (Metaculus, *AI Forecasting in 2026: What 11 Analyses Say*;
   *Strategy Advice from AI Forecasting Bot Makers*, Spring 2026) reach the same conclusions:
   anchor on a base rate, research before you adjust, use an ensemble of diverse models,
   aggregate with the median, keep adjustments small and don't extremize. `backend/llm/`
   follows that recipe and runs it on Verda Inference.
4. **Label OCR on Verda.** People can photograph an ingredient label instead of typing the
   INCI list. A vision model on Verda transcribes the list, and it then goes into the same
   analysis.

## What runs on Verda

| Component | Verda product | Model | Called from |
|---|---|---|---|
| Ensemble member 1 (2 samples) | Inference API | `deepseek-4-1-flash-1017`, thinking off | `backend/llm/adjust.py` |
| Ensemble member 2 (2 samples) | Inference API | `kimi-k3-1-pro` | `backend/llm/adjust.py` |
| Ensemble member 3 (2 samples) | Inference API | `deepseek-4-1-flash-1017`, `reasoning_effort: low` (replaced by a third provider if `LLM_THIRD_*` is set) | `backend/llm/adjust.py` |
| Label OCR | Inference API | `deepseek-4-1-flash-1017` (image input, OpenAI `image_url` data URI) | `backend/llm/ocr.py` |

Search and page fetch use Keenable, not Verda. The statistical engine, the data pipeline and
the web app run locally or on our own host. Providers, models and prices are all set in one
file, `backend/llm/config.py`. The client uses only the standard library and talks to the
OpenAI-compatible `https://inference.verda.com/v1/chat/completions`.

## Why Verda Inference

- **Open-weight models behind one OpenAI-compatible API.** DeepSeek and Kimi come from
  different labs and were trained differently. That gives the ensemble real diversity
  without us having to write a second client.
- **EU-hosted.** Banwatch handles EU regulatory data and, eventually, brands' unreleased
  formulations. Running inference in the EU keeps that data in the EU.
- **Cheap enough for an ensemble.** DeepSeek 4.1 Flash costs $0.15 / $0.60 per 1M input /
  output tokens (promo price; list price $0.30 / $1.20). That lets us take several samples
  per model for every ingredient. A single forecast from a frontier model would cost about
  the same as the whole ensemble.
- **Image input on the same cheap model.** Label OCR needs no extra vendor.
- **Reasoning can be switched per request** (`reasoning_effort`). The same model gives a
  fast panel member and a deliberative one.

## How an adjustment is made (backend/llm/adjust.py)

1. **Anchor.** The engine's `p_ban_12m/24m/36m` is the anchor. Platt calibration from
   `calibration.json` is applied to it first, but only if a fit exists and improved
   leave-one-out log loss.
2. **Evidence pack** (`evidence.py`). It combines the substance's own verified pipeline quotes
   with 3 Keenable searches (exemption requests / SCCS, CMR omnibus, RAC / Commission delays).
   The pack holds at most 12 items, each with an id (E1…). With `as_of` set, Keenable is
   queried point-in-time (`query_time`), and every item dated after `as_of`, or with no date,
   is dropped.
3. **Panel.** 3 members × 2 samples, run in parallel. Each returns JSON:
   `delta_logit` (in [-1.5, 1.5]), `key_evidence`, `rationale` and `would_change_mind`.
4. **Aggregate.** Each member's samples are averaged, then the **median** is taken across
   members, in logit space. A **hard cap** of |Δlogit| ≤ 1.0 relative to the anchor is
   applied, and the result is clipped to [0.02, 0.98]. No extremizing. One shift applies to
   all three horizons, which keeps them in order.
5. **Trace.** Every member's samples, the evidence ids they cited, token counts, cost,
   whether the cap was hit, and whether the output is a mock.

**Not used in backtests.** The models' training data includes the outcomes of the 2024–2026
EU bans. Their judgement on historical cases is therefore contaminated by hindsight, however
strict the evidence cutoff. Backtests (`/api/backtest`) score the statistical engine only.
`adjust_forecast` refuses an `as_of` more than 14 days in the past, and can be turned off
with `enabled=False` or `BANWATCH_LLM_DISABLED=1`.

## Cost per report

Token counts come from the assembled prompt for a real substance (THFMA, 12 evidence items):
about 2,300 prompt tokens per call. Expected output per call: Flash ~150 tokens, Kimi ~300,
Flash with reasoning ~800 (reasoning tokens are billed as output).

| Call | Calls per ingredient | Input tok | Output tok | USD |
|---|---|---|---|---|
| DeepSeek Flash | 2 | 4,600 | 300 | 0.0009 |
| Kimi K3.1 Pro | 2 | 4,600 | 600 | 0.0152 |
| DeepSeek Flash, reasoning | 2 | 4,600 | 1,600 | 0.0017 |
| **Verda subtotal per at-risk ingredient** | 6 | | | **≈ $0.018** |
| Keenable search | 3 | | | $0.012 |
| Label OCR (one photo, ~1.5k image+prompt tokens in, ~150 out) | 1 per report | | | ≈ $0.0003 |

Only ingredients that match a substance with an open regulatory pipeline get the LLM pass. A
typical product has 1–3 of them, so a report costs **about $0.02–0.06 on Verda** (about
$0.03–0.09 including search). Kimi accounts for about 85% of the Verda cost. Dropping it, or
running Kimi once instead of twice, brings an ingredient below $0.01. Results are cached per
(substance, anchor, as_of) within a process.

These are estimates from prompt sizes. The measured cost from a real Verda run will be added
below once an API key is configured.

## Status

- Done: full module with a clearly labelled mock provider (used whenever `VERDA_API_KEY` is
  missing), 12 unit tests (aggregation, cap, clipping, strict cutoff, failure handling, Platt
  LOO, OCR post-processing), and live Keenable evidence retrieval.
- Pending: real Verda smoke test (`python -m backend.llm.smoke ocr` and
  `python -m backend.llm.smoke adjust`). No `VERDA_API_KEY` had been issued when this was
  written.
