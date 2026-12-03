"""Minimal Keenable REST client. Saves raw responses under data/raw/pipeline/.
Usage: python keenable.py search "query" [published_after]
       python keenable.py fetch URL [URL...]
"""
import hashlib, json, os, sys, pathlib, requests
ROOT = pathlib.Path(__file__).resolve().parents[2]
RAW = ROOT / "data/raw/pipeline"
def key():
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("KEENABLE_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"')
    return os.environ["KEENABLE_API_KEY"]
H = lambda: {"X-API-Key": key(), "Content-Type": "application/json"}
def slug(s): return hashlib.sha1(s.encode()).hexdigest()[:10]
def search(q, after=None, n=10):
    body = {"query": q, "max_results": n}
    if after: body["published_after"] = after
    r = requests.post("https://api.keenable.ai/v1/search", headers=H(), json=body, timeout=60); r.raise_for_status()
    d = r.json(); (RAW / "search").mkdir(parents=True, exist_ok=True)
    (RAW / "search" / f"{slug(q)}.json").write_text(json.dumps({"query": q, "resp": d}, indent=1))
    return d
def fetch(urls):
    r = requests.post("https://api.keenable.ai/v1/fetch", headers=H(), json={"urls": urls}, timeout=180); r.raise_for_status()
    d = r.json(); (RAW / "fetch").mkdir(parents=True, exist_ok=True)
    items = d.get("results", d if isinstance(d, list) else [d])
    for u, it in zip(urls, items if isinstance(items, list) else [items]):
        (RAW / "fetch" / f"{slug(u)}.json").write_text(json.dumps({"url": u, "resp": it}, indent=1))
    return d
if __name__ == "__main__":
    if sys.argv[1] == "search":
        d = search(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
        print(json.dumps(d, indent=1)[:6000])
    else:
        d = fetch(sys.argv[2:])
        print(json.dumps(d, indent=1)[:3000])
