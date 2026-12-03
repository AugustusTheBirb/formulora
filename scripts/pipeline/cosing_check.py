"""Check INCI names against the EU CosIng database (public search API used by the CosIng web app).
Writes data/raw/pipeline/cosing/<inci>.json and adds inci_check to substances.json."""
import json, pathlib, re, requests, sys
ROOT = pathlib.Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/pipeline/cosing"; RAW.mkdir(parents=True, exist_ok=True)
URL = "https://api.tech.ec.europa.eu/search-api/prod/rest/search?apiKey=285a77fd-1257-4271-8507-f0c6b2961203"
Q = '{"bool":{"must":[{"terms":{"itemType":["ingredient","substance"]}}]}}'
def cosing(text):
    f = RAW / (re.sub(r"[^A-Za-z0-9]+", "_", text)[:80] + ".json")
    if f.exists(): return json.loads(f.read_text())
    r = requests.post(URL + f"&text={requests.utils.quote(text)}&pageSize=10&pageNumber=1",
                      files={"query": (None, Q, "application/json")}, timeout=60)
    d = r.json(); f.write_text(json.dumps(d, indent=1)); return d
def main():
    P = ROOT / "data/substances.json"; d = json.loads(P.read_text())
    for s in d["substances"]:
        checks = []
        for n in s["inci_names"]:
            res = cosing(n).get("results", [])
            hit = [r["metadata"] for r in res if any(x.lower() == n.lower() for x in r["metadata"].get("inciName", []))]
            m = hit[0] if hit else {}
            checks.append({"inci": n, "in_cosing": bool(hit), "cosing_cas": m.get("casNo", []),
                           "functions": m.get("functionName", []),
                           "cosing_url": f"https://ec.europa.eu/growth/tools-databases/cosing/details/{m['substanceId'][0]}" if m.get("substanceId") else None})
        s["inci_check"] = checks
        print(s["id"], [(c["inci"], c["in_cosing"]) for c in checks])
    P.write_text(json.dumps(d, indent=1, ensure_ascii=False))
if __name__ == "__main__": main()
