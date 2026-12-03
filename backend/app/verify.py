"""Evidence verification: re-fetch a source via Keenable and check the stored quote is present."""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import time
import unicodedata
from pathlib import Path

import httpx

from .data import BACKEND_DIR, REPO_DIR

CACHE = BACKEND_DIR / "cache" / "verify.json"
KEENABLE_URL = "https://api.keenable.ai/v1/fetch"


def _api_key() -> str | None:
    if os.environ.get("KEENABLE_API_KEY"):
        return os.environ["KEENABLE_API_KEY"]
    candidates = [REPO_DIR / ".env", BACKEND_DIR / ".env"]
    try:  # main checkout when running from a git worktree
        import subprocess
        common = subprocess.run(["git", "-C", str(REPO_DIR), "rev-parse", "--git-common-dir"],
                                capture_output=True, text=True, timeout=5).stdout.strip()
        if common:
            candidates.append((REPO_DIR / common).resolve().parent / ".env")
    except Exception:
        pass
    for p in candidates:
        if p.exists():
            for line in p.read_text().splitlines():
                if line.strip().startswith("KEENABLE_API_KEY"):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return None


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace(" ", " ").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"[‐-―−]", "-", s)
    s = re.sub(r"[*_`#>]", "", s)               # markdown decoration from the fetcher
    return re.sub(r"\s+", " ", s).strip().lower()


def _ck(url: str, quote: str) -> str:
    return hashlib.sha256(f"{url}\n{norm(quote)}".encode()).hexdigest()[:24]


def load_cache() -> dict:
    try:
        return json.loads(CACHE.read_text())
    except Exception:
        return {}


def _save_cache(c: dict):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(c, indent=1, sort_keys=True))


def cached(url: str, quote: str) -> bool | None:
    r = load_cache().get(_ck(url, quote))
    return r["verified"] if r else None


def _strings(obj) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, dict):
        return [s for v in obj.values() for s in _strings(v)]
    if isinstance(obj, list):
        return [s for v in obj for s in _strings(v)]
    return []


async def verify_many(pairs: list[tuple[str, str]], force: bool = False) -> dict[tuple[str, str], bool | None]:
    """pairs of (url, quote) -> verified (None = could not fetch). Uses and fills the cache."""
    cache = load_cache()
    out: dict = {}
    todo: dict[str, list[str]] = {}
    for url, quote in pairs:
        if not url or not quote:
            out[(url, quote)] = None
            continue
        hit = cache.get(_ck(url, quote))
        if hit and not force and hit["verified"] is not None:
            out[(url, quote)] = hit["verified"]
        else:
            todo.setdefault(url, []).append(quote)
    key = _api_key()
    if todo and not key:
        for url, qs in todo.items():
            for q in qs:
                out[(url, q)] = None
        return out
    urls = list(todo)
    async with httpx.AsyncClient(timeout=60) as client:
        for i in range(0, len(urls), 10):
            batch = urls[i:i + 10]
            texts: dict[str, str] = {}
            try:
                r = await client.post(KEENABLE_URL, headers={"X-API-Key": key}, json={"urls": batch})
                r.raise_for_status()
                data = r.json()
                items = data.get("results") if isinstance(data, dict) else data
                for it in items or []:
                    if isinstance(it, dict) and it.get("url") in todo:
                        texts[it["url"]] = norm(f"{it.get('title') or ''} {it.get('content') or ''}")
                if not texts and isinstance(items, list) and len(items) == len(batch):
                    for u, it in zip(batch, items):
                        texts[u] = norm(" ".join(_strings(it)))
            except Exception as e:  # network / quota: leave unverified, don't cache failures as False
                for u in batch:
                    for q in todo[u]:
                        out[(u, q)] = None
                        cache[_ck(u, q)] = {"url": u, "verified": None, "error": type(e).__name__, "checked_at": int(time.time())}
                continue
            for u in batch:
                for q in todo[u]:
                    ok = bool(texts.get(u)) and norm(q) in texts[u]
                    out[(u, q)] = ok
                    cache[_ck(u, q)] = {"url": u, "verified": ok, "checked_at": int(time.time())}
            await asyncio.sleep(0.1)
    _save_cache(cache)
    return out
