"""Keenable REST helper: fetch/search with on-disk cache in data/raw/history/.

Usage:
  python kfetch.py fetch NAME URL        -> data/raw/history/NAME.md
  python kfetch.py search "query" [n]    -> prints title | url | date | snippet
Key read from .env (KEENABLE_API_KEY); never printed.
"""
import json, os, sys, pathlib, re, time
import requests

ROOT = pathlib.Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "history"
RAW.mkdir(parents=True, exist_ok=True)


def key():
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("KEENABLE_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("no key")


H = {"X-API-Key": key(), "Content-Type": "application/json"}


def fetch(urls, max_chars=None):
    body = {"urls": urls}
    if max_chars:
        body["content"] = {"max_chars": max_chars}
    for attempt in range(4):
        r = requests.post("https://api.keenable.ai/v1/fetch", headers=H, json=body, timeout=180)
        if r.status_code == 429:
            time.sleep(3 + attempt * 3); continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()


def search(query, n=10, **kw):
    body = {"query": query, "max_results": n, **kw}
    r = requests.post("https://api.keenable.ai/v1/search", headers=H, json=body, timeout=60)
    r.raise_for_status()
    return r.json()


def page_text(js):
    # tolerate several response shapes
    if isinstance(js, dict):
        for k in ("results", "pages", "data"):
            if k in js and isinstance(js[k], list):
                return [(p.get("url"), p.get("content") or p.get("markdown") or p.get("text") or "", p) for p in js[k]]
    return [(None, json.dumps(js), js)]


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "fetch":
        name, url = sys.argv[2], sys.argv[3]
        out = RAW / f"{name}.md"
        if out.exists() and out.stat().st_size > 2000 and "--force" not in sys.argv:
            print("cached", out, out.stat().st_size); sys.exit()
        js = fetch([url], max_chars=int(os.environ.get("MAXC", "400000")))
        pages = page_text(js)
        txt = pages[0][1]
        if not txt:
            print("EMPTY", json.dumps(js)[:500]); sys.exit(1)
        out.write_text(f"<!-- source: {url} -->\n" + txt)
        print("ok", out, len(txt))
    elif cmd == "search":
        n = int(sys.argv[3]) if len(sys.argv) > 3 else 10
        js = search(sys.argv[2], n)
        res = js.get("results", js) if isinstance(js, dict) else js
        for x in res:
            print("-", x.get("title"), "|", x.get("url"), "|", x.get("published_at") or x.get("date") or "", "\n   ", (x.get("snippet") or x.get("description") or "")[:300].replace("\n", " "))
