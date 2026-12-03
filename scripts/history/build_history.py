"""Build data/history.json from parsed EUR-Lex acts + curated SCCS/REACH cases.

CMR route: Omnibus act Annex II entries matched (by name) to RAC opinions listed in the recitals of
the CLP ATP that the Omnibus act implements. All dates come from EUR-Lex texts cached in
data/raw/history/celex_*.md (parsed by parse_eurlex.py) unless listed under curated cases with
their own source.
"""
import json, re, pathlib, datetime as dt, sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from curated import SCCS_CASES, REACH_CASES, CMR_EXTRA, SCCS_CONCLUSION  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "history"
ACTS = json.loads((RAW / "parsed_acts.json").read_text())
STAGES = ["clh_intention", "clh_proposal", "rac_opinion", "clp_atp_adopted", "clp_atp_published", "clp_atp_applies",
          "sccs_mandate", "sccs_preliminary", "sccs_final", "wto_notified", "omnibus_adopted", "omnibus_published",
          "ban_applies"]

# Omnibus (CMR, Art. 15) acts -> the ATP they implement; ban application date verified from the act text.
OMNIBUS = [
    # celex, label, atp celex, atp label, ban_applies, verbatim application quote
    ("32019R1966", "Commission Regulation (EU) 2019/1966 (CMR Omnibus II)", "32018R1480", "Commission Regulation (EU) 2018/1480 (ATP 13)", "2020-05-01",
     "This Regulation covers the substances classified as CMR substances by Commission Regulation (EU) 2018/1480 (5), which will apply from 1 May 2020."),
    ("32021R0850", "Commission Regulation (EU) 2021/850 (CMR Omnibus III)", "32020R0217", "Commission Delegated Regulation (EU) 2020/217 (ATP 14)", "2021-10-01",
     "By Commission Delegated Regulation (EU) 2020/217 (3), which is to apply from 1 October 2021, certain substances have been classified as CMR substances"),
    ("32021R1902", "Commission Regulation (EU) 2021/1902 (CMR Omnibus IV)", "32020R1182", "Commission Delegated Regulation (EU) 2020/1182 (ATP 15)", "2022-03-01",
     "It shall apply from 1 March 2022."),
    ("32022R1531", "Commission Regulation (EU) 2022/1531 (CMR Omnibus V)", "32021R0849", "Commission Delegated Regulation (EU) 2021/849 (ATP 17)", "2022-12-17",
     "This Regulation covers substances classified as CMR substances of categories 1A, 1B or 2 by Commission Delegated Regulation (EU) 2021/849 (3), which will apply from 17 December 2022."),
    ("32023R1490", "Commission Regulation (EU) 2023/1490 (CMR Omnibus VI)", "32022R0692", "Commission Delegated Regulation (EU) 2022/692 (ATP 18)", "2023-12-01",
     "It shall apply from 1 December 2023."),
    ("32025R0877", "Commission Regulation (EU) 2025/877 (CMR Omnibus VII)", "32024R0197", "Commission Delegated Regulation (EU) 2024/197 (ATP 21)", "2025-09-01",
     "It shall apply from 1 September 2025."),
    ("32026R0078", "Commission Regulation (EU) 2026/78 (CMR Omnibus VIII)", "32024R2564", "Commission Delegated Regulation (EU) 2024/2564 (ATP 22)", "2026-05-01",
     "It shall apply from 1 May 2026."),
]


# WTO TBT notification of each Omnibus draft (secondary regulatory-news sources quoting the notification)
OMNI_WTO = {
    "32021R0850": ("2020-11-12", "https://bps.dti.gov.ph/images/WTONewsletter/Newsletter__07-13_November_2020_Vol_06_Issue_45.pdf",
                   "12/11/2020 G/TBT/N/EU/757 Cosmetics The draft measure is required to enact the prohibition to use as cosmetic ingredients substances classified as carcinogenic, mutagenic or toxic for reproduction (CMR) by Commission Delegated Regulation (EU) 2020/217."),
    "32021R1902": ("2021-01-22", "https://ctfa.co.za/wp-content/uploads/2024/04/EU773_EN.pdf",
                   "G/TBT/N/EU/773 22 January 2021"),
    "32022R1531": ("2022-02-03", "http://coslaw.eu/omnibus-v-draft-notified-to-the-wto-upcoming-restrictions",
                   "On February 3, 2022, the European Commission notified the World Trade Organization (WTO) of the Omnibus Act V draft."),
    "32023R1490": ("2022-11-17", "https://toxpartner.com/articles/draft-cmr-omnibus-vi",
                   "On 17 November 2022, European Commission notified WTO of a draft Omnibus VI Regulation, aiming at modifying Annex II of the EU Cosmetics Regulation 1223/2009."),
    "32025R0877": ("2024-06-24", "https://coslaw.eu/new-substances-will-be-banned-in-cosmetics-in-the-eu-from-1-september-2025-omnibus-act-vii",
                   "Yesterday, June 24, 2024, the European Commission notified the World Trade Organization (WTO) of a draft regulation amending"),
    "32026R0078": ("2025-05-21", "https://cirs-group.com/en/cosmetics/eu-proposes-cosmetics-regulation-amendment-15-cmr-substances-to-be-banned-and-annexes-iii-v-to-be-revised",
                   "On May 21, 2025, the European Union notified the WTO (G/TBT/N/EU/1140) of its proposal to amend the EU Cosmetics Regulation (EC) No 1223/2009."),
}
# ATP application date as stated in the Omnibus act when it differs from the ATP's original text (later amended)
ATP_APPLIES_OVERRIDE = {"32021R0850": "2021-10-01"}


def slug(s):
    s = s.lower()
    s = re.sub(r"\(iso\)", "", s)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:60].strip("-")


def norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower().replace("(iso)", "").replace("sulph", "sulf"))


def segments(name):
    segs = [norm(x) for x in re.split(r";|\[\d\]|, | and (?=reaction)", name)]
    return [x for x in segs if len(x) >= 5]


def match_rac(name, ops):
    ns = segments(name)
    nf = norm(name)
    best, score = None, 0
    for op in ops:
        os_ = segments(op["name"])
        of = norm(op["name"])
        sc = 0
        for a in ns:
            for b in os_:
                if a == b:
                    sc = max(sc, len(a) + 100)
                elif len(a) >= 8 and len(b) >= 8 and (a in b or b in a):
                    sc = max(sc, min(len(a), len(b)))
        if sc == 0 and len(nf) >= 10 and (nf[:40] in of or of[:40] in nf):
            sc = 10
        if sc > score:
            best, score = op, sc
    return best if score >= 8 else None


def src(celex, quote):
    return {"url": ACTS[celex]["url"], "quote": quote}


def empty_stages():
    return {k: None for k in STAGES}


def cmr_events():
    events, unmatched = [], []
    for celex, label, atp, atp_label, applies, applies_q in OMNIBUS:
        act, a = ACTS[celex], ACTS[atp]
        ops = a.get("rac_opinions", [])
        for e in act["annex_ii_added"]:
            st = empty_stages()
            sources = [src(celex, act["adopted_quote"]), src(celex, applies_q)]
            st["omnibus_adopted"] = act["adopted"]
            st["omnibus_published"] = act.get("published")
            sources.append(src(celex, "OJ publication header: " + act.get("published_quote", "")))
            st["ban_applies"] = applies
            st["clp_atp_adopted"] = a.get("adopted")
            st["clp_atp_published"] = a.get("published")
            st["clp_atp_applies"] = ATP_APPLIES_OVERRIDE.get(celex) or a.get("applies") or applies
            if celex in OMNI_WTO:
                d, u, q = OMNI_WTO[celex]
                st["wto_notified"] = d
                sources.append({"url": u, "quote": q})
            sources.append(src(atp, a.get("adopted_quote", "")))
            if a.get("applies_quote"):
                sources.append(src(atp, a["applies_quote"][:250]))
            op = match_rac(e["name"], ops) if ops else None
            if op:
                st["rac_opinion"] = op["date"]
                sources.append(src(atp, op["quote"]))
            elif ops:
                unmatched.append((celex, e["name"][:80]))
            events.append({
                "substance_id": slug(e["name"].split(";")[0]),
                "name": e["name"],
                "cas": e["cas"],
                "route": "cmr_art15",
                "outcome": "annex_ii_ban",
                "stages": st,
                "act": label,
                "atp": atp_label,
                "annex_entry": f"Annex II entry {e['entry']}" if e.get("entry") else None,
                "imputed": [] if a.get("applies") else ["clp_atp_applies"],
                "status": "applied" if applies <= TODAY else "adopted_not_yet_applicable",
                "sources": sources,
            })
    return events, unmatched


TODAY = dt.date.today().isoformat()


ATP_CELEX = {label: c for c, _, atp, label, _, _ in OMNIBUS for c in [atp]}
_flat_cache = {}


def hazard_class(e):
    atp = None
    for c, _, a, label, _, _ in OMNIBUS:
        if e.get("atp") == label:
            atp = a
    if not atp:
        m = re.search(r"\(EU\) (\d{4})/(\d+)", e.get("atp") or "")
        if m:
            atp = "3%sR%04d" % (m.group(1), int(m.group(2)))
    if not atp or not e["cas"] or not (RAW / f"celex_{atp}.md").exists():
        return None
    if atp not in _flat_cache:
        _flat_cache[atp] = re.sub(r"\s+", " ", (RAW / f"celex_{atp}.md").read_text().replace("|", " "))
    f = _flat_cache[atp]
    i = f.find(" " + e["cas"][0] + " ")
    if i < 0:
        return None
    seg = f[i + len(e["cas"][0]) + 1: i + 700]
    nxt = re.search(r"\b\d{3}-\d{3}-\d{2}-\d\b", seg)  # next row's index number
    if nxt:
        seg = seg[: nxt.start()]
    cls = re.findall(r"(Carc\.|Muta\.|Repr\.|Lact\.) ?(1A|1B|2)?", seg)
    cls = sorted({(a + " " + b).strip() for a, b in cls if a != "Lact."})
    return ", ".join(cls) or None


def curated_events(cases, route):
    out = []
    for c in cases:
        st = empty_stages()
        st.update(c.get("stages", {}))  # extra REACH keys (annex_xv_*, seac_opinion) allowed
        ev = {"substance_id": c.get("substance_id") or slug(c["name"]), "name": c["name"], "cas": c.get("cas", []),
              "route": c.get("route", route), "outcome": c["outcome"], "stages": st, "act": c.get("act"),
              "atp": c.get("atp"), "annex_entry": c.get("annex_entry"), "imputed": c.get("imputed", []),
              "status": c.get("status") or ("applied" if (st["ban_applies"] or "9999") <= TODAY else "pending"),
              "notes": c.get("notes"), "sources": c.get("sources", [])}
        # auto-fill dates from parsed acts where requested
        for stage, (celex, field) in c.get("from_act", {}).items():
            a = ACTS[celex]
            ev["stages"][stage] = a.get(field)
            q = a.get(field + "_quote") or a.get("adopted_quote")
            ev["sources"].append(src(celex, q[:300] if q else ""))
        if c.get("rac_from_atp"):
            atp, pattern = c["rac_from_atp"]
            for op in ACTS[atp].get("rac_opinions", []):
                if re.search(pattern, op["name"], re.I):
                    ev["stages"]["rac_opinion"] = op["date"]
                    ev["sources"].append(src(atp, op["quote"]))
                    break
        if c.get("atp_celex"):
            a = ACTS[c["atp_celex"]]
            for k, f in (("clp_atp_adopted", "adopted"), ("clp_atp_published", "published"), ("clp_atp_applies", "applies")):
                if not ev["stages"][k]:
                    ev["stages"][k] = a.get(f)
            ev["sources"].append(src(c["atp_celex"], a.get("adopted_quote", "")))
        out.append(ev)
    return out


def main():
    events, unmatched = cmr_events()
    events += curated_events(CMR_EXTRA, "cmr_art15")
    events += curated_events(SCCS_CASES, "sccs_art31")
    events += curated_events(REACH_CASES, "reach_restriction")
    seen = {}
    for e in events:  # unique substance_id
        k = e["substance_id"]
        seen[k] = seen.get(k, 0) + 1
        if seen[k] > 1:
            e["substance_id"] = f"{k}-{seen[k]}"
    # hazard class from the ATP annex table (row containing the CAS number), SCCS conclusion class
    for e in events:
        e["hazard_class"] = hazard_class(e)
        if e["substance_id"] in SCCS_CONCLUSION:
            e["sccs_conclusion"] = SCCS_CONCLUSION[e["substance_id"]]
    # pentetate salts share the DTPA RAC opinion (group entry); mark imputed
    dtpa = next((e for e in events if e["name"].startswith("N-carboxymethyliminobis")), None)
    for e in events:
        if dtpa and e["name"].startswith(("Pentapotassium", "Pentasodium")) and not e["stages"]["rac_opinion"]:
            e["stages"]["rac_opinion"] = dtpa["stages"]["rac_opinion"]
            e["imputed"].append("rac_opinion")
            e["notes"] = "RAC date imputed from the DTPA (pentetic acid) group opinion."
    # early CLH stages from ECHA registry pages (cross-checked on RAC opinion date by echa_clh.py)
    ep = RAW / "echa_clh.json"
    echa = json.loads(ep.read_text()) if ep.exists() else {}
    for e in events:
        r = echa.get(e["substance_id"])
        if r and r.get("opinion") == e["stages"]["rac_opinion"]:
            e["stages"]["clh_intention"] = r.get("intention")
            e["stages"]["clh_proposal"] = r.get("final_submission")
            e["stages"]["clh_consultation_start"] = r.get("consultation_start")
            if r.get("quote"):
                e["sources"].append({"url": r["url"], "quote": r["quote"]})
    for e in events:
        if e["status"] == "pending" and e["stages"].get("omnibus_adopted"):
            e["status"] = "adopted_not_yet_applicable"
    # sanity: drop empty sources quotes
    for e in events:
        e["sources"] = [s for s in e["sources"] if s.get("quote")]
    out = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "notes": "Dates parsed from EUR-Lex act texts (adoption = 'of DD Month YYYY', publication = OJ header, "
                    "application = 'shall apply from'); RAC opinion dates from ATP recitals. 'imputed' lists stages "
                    "whose date is inferred rather than quoted. 'status' distinguishes applied vs pending events.",
           "events": events}
    (ROOT / "data" / "history.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print("events", len(events), "unmatched RAC", len(unmatched))
    for u in unmatched:
        print("  unmatched:", u)
    from collections import Counter
    print(Counter(e["route"] for e in events), Counter(e["outcome"] for e in events))
    for s in STAGES:
        print(f"  {s:18s} {sum(1 for e in events if e['stages'][s])}")


if __name__ == "__main__":
    main()
