"""OpenAI-compatible chat client (stdlib only) plus a deterministic mock provider."""
from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.error
import urllib.request

from . import config


class ProviderError(RuntimeError):
    pass


def _post_json(url: str, headers: dict, body: dict, timeout: float = 120.0, retries: int = 2) -> dict:
    data = json.dumps(body).encode()
    last = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={"Content-Type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:500]
            last = ProviderError(f"HTTP {e.code} from {url}: {msg}")
            if e.code not in (408, 429, 500, 502, 503, 504):
                raise last
        except (urllib.error.URLError, TimeoutError) as e:
            last = ProviderError(f"{type(e).__name__} calling {url}: {e}")
        time.sleep(1.5 * (attempt + 1))
    raise last  # type: ignore[misc]


def chat(member: config.Member, messages: list[dict], json_mode: bool = True,
         seed: int | None = None) -> dict:
    """Call one ensemble member. Returns {content, usage:{prompt_tokens, completion_tokens}, model, cost_usd}."""
    provs = config.providers()
    if member.provider not in provs:
        raise ProviderError(f"provider {member.provider!r} not configured")
    p = provs[member.provider]
    body = {"model": member.model, "messages": messages, "temperature": member.temperature,
            "max_tokens": member.max_tokens, **member.extra}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if seed is not None:
        body["seed"] = seed
    resp = _post_json(p["base_url"].rstrip("/") + "/chat/completions",
                      {"Authorization": f"Bearer {p['api_key']}"}, body)
    choice = (resp.get("choices") or [{}])[0]
    content = (choice.get("message") or {}).get("content") or ""
    usage = resp.get("usage") or {}
    pt, ct = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
    return {"content": content, "model": member.model, "mock": False,
            "usage": {"prompt_tokens": pt, "completion_tokens": ct},
            "cost_usd": config.cost_usd(member.model, pt, ct)}


# ---------------------------------------------------------------- mock

def _h(*parts) -> float:
    """Deterministic pseudo-random number in [0,1) from the inputs."""
    d = hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()
    return int(d[:8], 16) / 0xFFFFFFFF


def mock_chat(member: config.Member, messages: list[dict], json_mode: bool = True,
              seed: int | None = None) -> dict:
    """Deterministic stand-in used in tests and whenever VERDA_API_KEY is absent.
    Produces small, evidence-referencing adjustments so the whole pipeline can be exercised."""
    text = json.dumps(messages)
    if "INCI" in text and "image_url" in text:
        content = "Aqua, Glycerin, Mock Ingredient (MOCK OCR - no VERDA_API_KEY)"
    else:
        r = _h(member.name, seed, text[-4000:])
        # evidence ids look like E1, E2 ... in the user prompt
        ids = sorted(set(re.findall(r"\[(E\d+)\]", text)), key=lambda s: int(s[1:]))[:2]
        content = json.dumps({
            "delta_logit": round((r - 0.5) * 0.8, 3),
            "direction": "up" if r > 0.5 else "down",
            "confidence": "low",
            "key_evidence": ids,
            "rationale": "MOCK response: deterministic placeholder, not a model judgement.",
            "would_change_mind": "MOCK: a real model would name a concrete signal here.",
        })
    pt = len(text) // 4
    return {"content": content, "model": member.model, "mock": True,
            "usage": {"prompt_tokens": pt, "completion_tokens": len(content) // 4}, "cost_usd": 0.0}
