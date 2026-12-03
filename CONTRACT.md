# Data contract (shared by data pipeline, backend and frontend)

## data/substances.json
{
  "generated_at": "ISO datetime",
  "substances": [
    {
      "id": "slug",
      "name": "chemical name",
      "inci_names": ["INCI name(s) as on labels"],
      "synonyms": ["trade names, other spellings"],
      "cas": ["123-45-6"], "ec": ["200-000-0"],
      "hazard_class": "e.g. Repr. 1B (proposed or adopted)",
      "cosmetic_uses": "short text: where it shows up in cosmetics",
      "current_eu_status": "allowed | restricted | banned",
      "annex_entry": "e.g. Annex II entry 1752, or null",
      "pipeline": [
        {"stage": "sccs_opinion | rac_opinion | clp_atp_adopted | clp_atp_applies | wto_notified | omnibus_adopted | ban_applies",
         "date": "YYYY-MM-DD", "detail": "one sentence",
         "source_url": "https://...", "quote": "verbatim sentence from the source"}
      ]
    }
  ]
}

## POST /api/analyze
request:  {"inci_text": "Aqua, Glycerin, ...", "markets": ["EU"]}
response: {
  "ingredients": [
    {"input": "as typed", "matched_id": "slug or null", "name": "...",
     "status_today": "allowed | restricted | banned | unknown",
     "forecast": {"risk": "none | watch | likely | imminent", "expected_ban_date": "YYYY-MM or null",
                  "reason": "one sentence", "stage": "latest pipeline stage"},
     "evidence": [{"source_url": "...", "quote": "...", "verified": true, "date": "YYYY-MM-DD"}]}
  ],
  "summary": {"n": 0, "banned": 0, "restricted": 0, "at_risk": 0, "headline": "one sentence"}
}

## data/history.json  (past EU cosmetic bans/restrictions with their upstream pipeline dates; used to fit lead times and to backtest)
{
  "generated_at": "...",
  "events": [
    {"substance_id": "slug", "name": "...", "cas": ["..."], "route": "cmr_art15 | sccs_art31 | reach_restriction",
     "outcome": "annex_ii_ban | annex_iii_restriction | exemption | reach_restriction",
     "stages": {"clh_intention": "YYYY-MM-DD|null", "clh_proposal": "...", "rac_opinion": "...", "clp_atp_adopted": "...",
                "clp_atp_published": "...", "clp_atp_applies": "...", "sccs_mandate": "...", "sccs_preliminary": "...",
                "sccs_final": "...", "wto_notified": "...", "omnibus_adopted": "...", "omnibus_published": "...", "ban_applies": "..."},
     "act": "e.g. Regulation (EU) 2026/78 (Omnibus VIII)", "atp": "e.g. Delegated Regulation (EU) 2024/2564 (ATP 22)",
     "sources": [{"url": "...", "quote": "..."}]}
  ]
}

## Forecast fields (backend adds to each ingredient in /api/analyze)
"forecast": {"route": "...", "stage": "latest stage reached", "p_ban_12m": 0.0, "p_ban_24m": 0.0, "p_ban_36m": 0.0,
             "expected_date": "YYYY-MM", "interval_80": ["YYYY-MM", "YYYY-MM"], "risk": "none|watch|likely|imminent",
             "reason": "plain sentence naming the stage and the empirical lead time", "next_signal": "what to watch next"}
Also: GET /api/backtest?as_of=YYYY-MM-DD -> predictions made with only data dated <= as_of vs what actually happened.
