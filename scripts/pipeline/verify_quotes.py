"""Fetch every source_url in data/substances.json (cached in data/raw/pipeline/fetch) and check
that each quote appears verbatim (after whitespace/markdown/quote-char normalisation).
Writes quote_verified onto each pipeline step and a report to data/raw/pipeline/quote_check.json."""
import json, re, sys, pathlib, hashlib, unicodedata
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from keenable import fetch, RAW

ROOT = pathlib.Path(__file__).resolve().parents[2]
P = ROOT / "data/substances.json"

def norm(t):
    t = unicodedata.normalize("NFKC", t)
    t = t.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("′", "'")
    t = t.replace("–", "-").replace("—", "-").replace("­", "")
    t = re.sub(r"[*_`#]|\[|\]", "", t)
    t = re.sub(r"\(https?://[^)]*\)", "", t)
    t = re.sub(r"\s+", " ", t).strip().lower()
    return t

def cached(u):
    f = RAW / "fetch" / f"{hashlib.sha1(u.encode()).hexdigest()[:10]}.json"
    if f.exists():
        r = json.loads(f.read_text())["resp"]
        return r.get("content", "") if isinstance(r, dict) else ""
    return None

def main():
    d = json.loads(P.read_text())
    urls = sorted({s["source_url"] for x in d["substances"] for s in x["pipeline"]})
    todo = [u for u in urls if cached(u) is None]
    for i in range(0, len(todo), 10):
        try:
            fetch(todo[i:i + 10])
        except Exception as e:
            print("fetch error", e)
    rep, ok, bad = [], 0, 0
    for x in d["substances"]:
        for s in x["pipeline"]:
            c = cached(s["source_url"]) or ""
            v = norm(s["quote"]) in norm(c) if c else False
            s["quote_verified"] = v
            ok += v; bad += (not v)
            if not v:
                rep.append({"id": x["id"], "stage": s["stage"], "url": s["source_url"], "page_chars": len(c), "quote": s["quote"][:120]})
    P.write_text(json.dumps(d, indent=1, ensure_ascii=False))
    (RAW / "quote_check.json").write_text(json.dumps({"verified": ok, "unverified": bad, "failures": rep}, indent=1, ensure_ascii=False))
    print(f"verified {ok}, unverified {bad}")
    for r in rep:
        print(r["id"], r["stage"], r["page_chars"], r["url"][:90], "|", r["quote"][:70])

if __name__ == "__main__":
    main()
