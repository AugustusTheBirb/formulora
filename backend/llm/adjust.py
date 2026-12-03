"""Inside-view adjustment of the statistical engine's forecast.

Design (following public AI-forecasting post-mortems, Metaculus 2026):
  * Anchor first. The base forecast from the statistical engine (empirical lead times and
    outcome rates by regulatory stage) is the prior. The LLMs never forecast from scratch;
    each proposes a bounded shift in log-odds.
  * Research. Evidence pack from >= 2 distinct sources (the substance's own cited pipeline
    quotes + fresh Keenable search), with a strict as_of cutoff.
  * Ensemble. Diverse models, 2 samples each; per-model mean, then MEDIAN across models;
    HARD CAP |delta logit| <= 1.0 relative to the anchor; clip to [0.02, 0.98]; no extremizing.
  * Transparent trace of every model's proposal and the evidence ids it relied on.

HONEST LIMITATION: the models were trained on text that includes the outcomes of past EU
cosmetic bans (e.g. the 2024-2026 omnibus acts). Their adjustments on historical cases are
contaminated by hindsight, however strict the evidence cutoff. The LLM layer must therefore
NOT be used in historical backtests: backtests evaluate the statistical engine alone, and
this layer applies only to live forecasts. adjust_forecast() refuses an as_of more than
HISTORICAL_GUARD_DAYS in the past unless allow_historical=True (which exists only to demo
the cutoff mechanics, never to score).
"""
from __future__ import annotations

import json
import re
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from . import config
from .calibration import apply_calibration, logit, sigmoid
from .evidence import build_pack
from .providers import ProviderError, chat, mock_chat

HORIZONS = ("p_ban_12m", "p_ban_24m", "p_ban_36m")
HISTORICAL_GUARD_DAYS = 14
_CACHE: dict = {}   # in-process cache: identical (substance, anchor, as_of) -> same result, no re-spend

SYSTEM = """You are a careful EU regulatory forecaster on a team that forecasts bans and restrictions of cosmetic ingredients under Regulation (EC) 1223/2009 (Annex II/III), CLP CMR classification (Article 15), and REACH restrictions.

You are given an ANCHOR forecast computed by a statistical model from historical lead times and outcome rates for substances at the same regulatory stage. The anchor is a strong base rate. Your job is NOT to forecast from scratch. Your job is to decide whether the specific evidence below justifies shifting the anchor, and by how much, in log-odds.

Rules:
- Default is 0. Move only for a concrete, substance-specific signal that the stage-level base rate does not already reflect. Examples that push DOWN: an active Article 15 exemption request or industry safety dossier submitted to the SCCS; an SCCS opinion finding safe use; RAC or Commission delays; member-state or WTO objections; a substance-specific derogation. Examples that push UP: a WTO/TBT notification or Standing Committee vote that already lists the substance; an adopted ATP with a fixed application date and no exemption request; a published omnibus act.
- Use ONLY the evidence pack. Do not use your memory of what happened after the as-of date.
- Sizes: |delta_logit| 0.1-0.3 = modest signal, 0.4-0.8 = strong signal, above 1.0 only for decisive evidence. Allowed range [-1.5, 1.5]. A shift applies equally to the 12, 24 and 36 month probabilities.
- Cite evidence ids (E1, E2, ...) you relied on. If none are informative beyond the stage, return 0.

Return ONLY a JSON object:
{"delta_logit": number, "direction": "up"|"down"|"none", "confidence": "low"|"medium"|"high", "key_evidence": ["E1", ...], "rationale": "<= 3 sentences", "would_change_mind": "the specific future signal that would reverse your adjustment"}"""


def _user_prompt(substance: dict, anchor: dict, base: dict, pack: dict) -> str:
    sub = {k: substance.get(k) for k in ("name", "inci_names", "cas", "hazard_class",
                                          "cosmetic_uses", "current_eu_status", "annex_entry", "route")}
    anc = {"stage": base.get("stage"), "route": base.get("route"),
           "expected_date": base.get("expected_date"), "interval_80": base.get("interval_80"),
           "reason": base.get("reason"), **{h: round(anchor[h], 3) for h in anchor}}
    ev = "\n".join(f"[{i['id']}] ({i['source']}, {i.get('date') or 'undated'}) {i.get('title') or ''}\n"
                   f"    url: {i.get('url')}\n    text: {i.get('text')}" for i in pack["items"])
    return (f"As-of date: {pack.get('as_of') or date.today().isoformat()}\n\n"
            f"SUBSTANCE:\n{json.dumps(sub, ensure_ascii=False)}\n\n"
            f"ANCHOR (statistical engine):\n{json.dumps(anc, ensure_ascii=False)}\n\n"
            f"EVIDENCE PACK:\n{ev or '(empty)'}\n\n"
            "Return the JSON object now.")


def _parse(content: str, valid_ids: set[str]) -> dict:
    s = content.strip()
    s = re.sub(r"^```(?:json)?|```$", "", s, flags=re.M).strip()
    m = re.search(r"\{.*\}", s, flags=re.S)
    if not m:
        raise ValueError("no JSON object in response")
    obj = json.loads(m.group(0))
    d = float(obj.get("delta_logit"))
    if d != d:  # NaN
        raise ValueError("delta_logit is NaN")
    lim = config.MAX_ABS_DLOGIT_PER_MODEL
    return {"delta_logit_raw": d, "delta_logit": max(-lim, min(lim, d)),
            "direction": obj.get("direction"), "confidence": obj.get("confidence"),
            "key_evidence": [e for e in obj.get("key_evidence") or [] if e in valid_ids],
            "rationale": str(obj.get("rationale") or "")[:600],
            "would_change_mind": str(obj.get("would_change_mind") or "")[:400]}


def _anchor(base: dict) -> dict:
    return {h: float(base[h]) for h in HORIZONS if base.get(h) is not None}


def _passthrough(base: dict, reason: str, **extra) -> dict:
    out = dict(base)
    out["anchor"] = _anchor(base)
    out["llm"] = {"enabled": False, "applied": False, "reason": reason, **extra}
    return out


def adjust_forecast(substance: dict, base: dict, as_of: str | None = None, enabled: bool = True,
                    use_search: bool | None = None, fetch_top: int = 0,
                    samples: int | None = None, allow_historical: bool = False,
                    mock: bool | None = None, cache: bool = True) -> dict:
    """Adjust the statistical engine's forecast with an LLM ensemble.

    substance: record from data/substances.json (CONTRACT.md)
    base:      the engine's forecast dict (p_ban_12m/24m/36m, expected_date, stage, reason, ...)
    as_of:     YYYY-MM-DD; evidence dated after it is dropped and Keenable is queried point-in-time
    enabled:   False (or env BANWATCH_LLM_DISABLED=1) returns the anchor unchanged
    Returns base with p_ban_* replaced by adjusted values, plus 'anchor' and an 'llm' trace."""
    if not enabled or config.layer_disabled():
        return _passthrough(base, "LLM layer disabled")
    anchor = _anchor(base)
    if not anchor:
        return _passthrough(base, "base forecast has no p_ban_* fields")
    if (substance.get("current_eu_status") == "banned"):
        return _passthrough(base, "already banned; nothing to forecast")
    if as_of and not allow_historical:
        try:
            if date.fromisoformat(as_of[:10]) < date.today() - timedelta(days=HISTORICAL_GUARD_DAYS):
                return _passthrough(base, "historical as_of: LLM layer is not used in backtests "
                                          "(models know past outcomes from training data)")
        except ValueError:
            return _passthrough(base, f"unparseable as_of {as_of!r}")

    config.load_dotenv()
    is_mock = config.use_mock() if mock is None else mock
    key = json.dumps([substance.get("id") or substance.get("name"), anchor, base.get("stage"), as_of,
                      is_mock, use_search, fetch_top, samples], sort_keys=True, default=str)
    if cache and key in _CACHE:
        return json.loads(_CACHE[key])
    call = mock_chat if is_mock else chat
    if use_search is None:
        import os
        use_search = bool(os.environ.get("KEENABLE_API_KEY"))
    n_samples = samples or config.SAMPLES_PER_MODEL

    # Calibrate the anchor (Platt from engine backtests) before the inside-view shift.
    cal_anchor, cal_applied = {}, False
    for h, p in anchor.items():
        cal_anchor[h], a = apply_calibration(p, h)
        cal_applied = cal_applied or a

    pack = build_pack(substance, as_of=as_of, use_search=use_search, fetch_top=fetch_top)
    valid_ids = {i["id"] for i in pack["items"]}
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": _user_prompt(substance, cal_anchor, base, pack)}]
    members = config.ensemble()
    jobs = [(m, s) for m in members for s in range(n_samples)]

    def run(job):
        m, s = job
        rec = {"sample": s}
        try:
            r = call(m, messages, json_mode=True, seed=1000 + s)
            rec.update(usage=r["usage"], cost_usd=r["cost_usd"])
            rec.update(_parse(r["content"], valid_ids))
            rec["ok"] = True
        except (ProviderError, ValueError, TypeError, KeyError, json.JSONDecodeError) as e:
            rec.update(ok=False, error=f"{type(e).__name__}: {str(e)[:300]}")
        return m, rec

    with ThreadPoolExecutor(max_workers=min(8, len(jobs))) as ex:
        results = list(ex.map(run, jobs))

    member_trace, per_model = [], []
    for m in members:
        recs = [r for mm, r in results if mm is m]
        oks = [r["delta_logit"] for r in recs if r.get("ok")]
        md = statistics.fmean(oks) if oks else None
        if md is not None:
            per_model.append(md)
        member_trace.append({"name": m.name, "model": m.model, "provider": m.provider,
                             "settings": {"temperature": m.temperature, **m.extra},
                             "delta_logit": None if md is None else round(md, 4), "samples": recs})

    tokens_in = sum(r.get("usage", {}).get("prompt_tokens", 0) for _, r in results)
    tokens_out = sum(r.get("usage", {}).get("completion_tokens", 0) for _, r in results)
    cost = sum(r.get("cost_usd", 0.0) for _, r in results)
    cap = config.HARD_CAP_DLOGIT
    if per_model:
        med = statistics.median(per_model)
        applied_d = max(-cap, min(cap, med))
    else:
        med, applied_d = None, 0.0

    out = dict(base)
    out["anchor"] = anchor
    for h, p in cal_anchor.items():
        q = sigmoid(logit(p) + applied_d)
        out[h] = round(min(config.P_MAX, max(config.P_MIN, q)), 4)
    out["llm"] = {
        "enabled": True, "applied": bool(per_model), "mock": is_mock,
        "label": "MOCK provider (no VERDA_API_KEY): adjustments are placeholders" if is_mock else "Verda Inference ensemble",
        "as_of": as_of, "aggregation": "per-model mean of samples -> median across models (logit space)",
        "delta_logit_median": None if med is None else round(med, 4),
        "delta_logit_applied": round(applied_d, 4), "hard_cap": cap,
        "capped": med is not None and abs(med) > cap, "clip": [config.P_MIN, config.P_MAX],
        "calibration_applied": cal_applied, "calibrated_anchor": {h: round(p, 4) for h, p in cal_anchor.items()},
        "n_models_ok": len(per_model), "members": member_trace,
        "evidence": [{k: i.get(k) for k in ("id", "source", "date", "url", "title", "stage")} for i in pack["items"]],
        "evidence_sources": pack["sources"], "evidence_errors": pack["errors"],
        "tokens": {"prompt": tokens_in, "completion": tokens_out}, "cost_usd": round(cost, 6),
        "note": "LLM layer is for live forecasts only; never used in historical backtests.",
    }
    if cache and per_model:
        _CACHE[key] = json.dumps(out)
    return out
