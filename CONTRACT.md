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
