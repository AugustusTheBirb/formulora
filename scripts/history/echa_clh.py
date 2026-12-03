"""Find ECHA 'Registry of CLH intentions until outcome' pages for CMR events and extract early-stage dates.

A candidate page is accepted only if its 'Date of opinion' equals the RAC opinion date already sourced from the
ATP recital (strong cross-check) AND a name token of the substance appears on the page.
Output: data/raw/history/echa_clh.json {substance_id: {url, intention, accordance_check, final_submission,
consultation_start, opinion, quote}}
"""
import json, re, sys, pathlib, datetime as dt, concurrent.futures as cf
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import kfetch

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = kfetch.RAW / "echa_clh.json"
H = json.loads((ROOT / "data" / "history.json").read_text())
done = json.loads(OUT.read_text()) if OUT.exists() else {}
ACTS = tuple(sys.argv[1:]) or ("2026/78", "2025/877", "Omnibus IX", "2023/1490", "2022/1531", "2021/1902", "2021/850")


def d(s):
    return dt.datetime.strptime(s, "%d-%b-%Y").date().isoformat() if s else None


def field(t, label):
    m = re.search(label + r"\s+(\d{2}-[A-Z][a-z]{2}-\d{4})", t)
    return m.group(1) if m else None


def short(name):
    n = re.sub(r"\(ISO\)", "", name.split(";")[0]).strip()
    return n[:80]


def one(e):
    sid = e["substance_id"]
    if sid in done:
        return sid, done[sid], "cached"
    rac = e["stages"]["rac_opinion"]
    names = [short(x) for x in e["name"].split(";")[:2]]
    tokens = [re.sub(r"[^a-z0-9]", "", n.lower()) for n in names if len(n) > 4]
    results = []
    for qq in (f"clh_opinion_{names[0].lower()}", f"{names[0]} CLH intention"):
        try:
            results += kfetch.search(qq, 8, site="echa.europa.eu").get("results", [])
        except Exception as ex:
            pass
    urls = []
    for r in results:
        u = r.get("url", "")
        if "registry-of-clh-intentions-until-outcome/-/dislist/details/" in u:
            u = u.split("?")[0]
            if u not in urls:
                urls.append(u)
    for u in urls[:5]:
        try:
            t = kfetch.page_text(kfetch.fetch([u], max_chars=8000))[0][1]
        except Exception:
            continue
        op = d(field(t, "Date of opinion"))
        flat = re.sub(r"[^a-z0-9]", "", t.lower())
        if op == rac and any(tok[:25] in flat for tok in tokens):
            rec = {"url": u, "intention": d(field(t, "Date of intention")),
                   "accordance_check": d(field(t, "Submitted for accordance check")),
                   "final_submission": d(field(t, "Final submission date")),
                   "consultation_start": d(field(t, "Start of consultation")), "opinion": op,
                   "submitter": (re.search(r"Submitter\s+([A-Z][A-Za-z ]+?)\s+Submitter's", t) or [None, None])[1]}
            m = re.search(r"Status.{0,400}?Final submission date \d{2}-[A-Z][a-z]{2}-\d{4}", t, re.S)
            rec["quote"] = re.sub(r"\s+", " ", m.group(0)) if m else None
            return sid, rec, "ok"
    return sid, None, f"no match ({len(urls)} candidates)"


targets = [e for e in H["events"] if e["route"] == "cmr_art15" and e["stages"]["rac_opinion"]
           and any(a in (e["act"] or "") for a in ACTS)]
print("targets", len(targets))
with cf.ThreadPoolExecutor(4) as ex:
    for sid, rec, msg in ex.map(one, targets):
        print(sid[:40], msg, rec and rec["intention"])
        if rec:
            done[sid] = rec
            OUT.write_text(json.dumps(done, indent=1))
