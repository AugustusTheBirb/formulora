"""Evidence pack: (a) the substance's own cited pipeline quotes, (b) fresh Keenable web search
results, (c) optionally Keenable page fetches. Strict as_of cutoff: anything dated after
as_of, or with no usable date while as_of is set, is dropped."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta

from . import config
from .providers import ProviderError, _post_json

SIGNAL_QUERIES = [
    "{name} SCCS opinion exemption request cosmetics",
    "{name} {cas} EU cosmetics ban CMR omnibus",
    "{name} RAC opinion classification Commission delay industry dossier",
]
MAX_ITEMS = 12
SNIPPET_CHARS = 600


def _parse_date(s) -> date | None:
    if not s or not isinstance(s, str):
        return None
    s = s.strip()
    for fmt, n in (("%Y-%m-%d", 10), ("%Y-%m", 7), ("%Y", 4)):
        try:
            return datetime.strptime(s[:n], fmt).date()
        except ValueError:
            continue
    return None


def _cutoff(as_of: str | None) -> date | None:
    return _parse_date(as_of) if as_of else None


def _keep(d: date | None, cutoff: date | None) -> bool:
    if cutoff is None:
        return True
    return d is not None and d <= cutoff


def pipeline_evidence(substance: dict, as_of: str | None = None) -> list[dict]:
    cut = _cutoff(as_of)
    out = []
    for step in substance.get("pipeline") or []:
        d = _parse_date(step.get("date"))
        if not _keep(d, cut):
            continue
        text = step.get("quote") or step.get("detail") or ""
        out.append({"source": "pipeline", "stage": step.get("stage"), "date": step.get("date"),
                    "url": step.get("source_url"), "title": step.get("detail") or step.get("stage"),
                    "text": text[:SNIPPET_CHARS], "verified": bool(step.get("quote_verified"))})
    return out


def keenable_search(query: str, as_of: str | None = None, max_results: int = 5,
                    lookback_days: int = 730) -> list[dict]:
    key = os.environ.get("KEENABLE_API_KEY")
    if not key:
        raise ProviderError("KEENABLE_API_KEY not set")
    end = _cutoff(as_of) or date.today()
    body = {"query": query, "max_results": max_results,
            "published_after": (end - timedelta(days=lookback_days)).isoformat()}
    if as_of:
        body["query_time"] = f"{end.isoformat()}T23:59:59Z"
    resp = _post_json(config.KEENABLE_BASE_URL + "/search", {"X-API-Key": key}, body, timeout=30)
    return resp.get("results") or []


def keenable_fetch(urls: list[str], max_chars: int = 4000) -> list[dict]:
    key = os.environ.get("KEENABLE_API_KEY")
    if not key or not urls:
        return []
    resp = _post_json(config.KEENABLE_BASE_URL + "/fetch", {"X-API-Key": key},
                      {"urls": urls[:5], "max_chars": max_chars}, timeout=60)
    return resp.get("results") or []


def _result_date(r: dict) -> str | None:
    for k in ("published_at", "published", "publish_date", "date", "acquired_at"):
        if r.get(k):
            return str(r[k])[:10]
    return None


def search_evidence(substance: dict, as_of: str | None = None, fetch_top: int = 0,
                    queries: list[str] | None = None) -> tuple[list[dict], list[str]]:
    """Returns (items, errors). Network failures degrade to fewer items, never raise."""
    cut = _cutoff(as_of)
    name = substance.get("name") or (substance.get("inci_names") or [""])[0]
    cas = (substance.get("cas") or [""])[0]
    items, errors, seen = [], [], set()
    for q in (queries or SIGNAL_QUERIES):
        q = q.format(name=name, cas=cas).strip()
        try:
            results = keenable_search(q, as_of=as_of)
        except ProviderError as e:
            errors.append(str(e)[:200])
            continue
        for r in results:
            url = r.get("url")
            d = _result_date(r)
            if not url or url in seen or not _keep(_parse_date(d), cut):
                continue
            seen.add(url)
            items.append({"source": "keenable_search", "date": d, "url": url, "title": r.get("title"),
                          "text": (r.get("snippet") or r.get("description") or "")[:SNIPPET_CHARS],
                          "query": q})
    if fetch_top and items:
        try:
            pages = {p.get("url"): p for p in keenable_fetch([i["url"] for i in items[:fetch_top]])}
            for i in items[:fetch_top]:
                p = pages.get(i["url"]) or pages.get(i["url"].rstrip("/") + "/")
                if p and p.get("content"):
                    i["text"] = p["content"][:SNIPPET_CHARS * 3]
                    i["source"] = "keenable_fetch"
        except ProviderError as e:
            errors.append(str(e)[:200])
    return items, errors


def build_pack(substance: dict, as_of: str | None = None, use_search: bool = True,
               fetch_top: int = 0) -> dict:
    """Assemble and id the evidence pack. ids are E1..En, pipeline quotes first."""
    items = pipeline_evidence(substance, as_of)
    errors: list[str] = []
    if use_search:
        found, errors = search_evidence(substance, as_of, fetch_top=fetch_top)
        pipe_urls = {i["url"] for i in items}
        items += [f for f in found if f["url"] not in pipe_urls]
    items = items[:MAX_ITEMS]
    for n, it in enumerate(items, 1):
        it["id"] = f"E{n}"
    sources = sorted({i["source"].split("_")[0] for i in items})
    return {"as_of": as_of, "items": items, "n_sources": len(sources), "sources": sources,
            "errors": errors}
