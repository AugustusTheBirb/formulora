"""All provider / model / pricing configuration for the LLM layer lives here.

Edit ENSEMBLE to change who sits on the panel. Every provider speaks the
OpenAI-compatible Chat Completions protocol.

Environment variables:
  VERDA_API_KEY            Verda Inference key (primary provider)
  VERDA_BASE_URL           default https://inference.verda.com/v1
  KEENABLE_API_KEY         Keenable search/fetch key (evidence pack)
  LLM_THIRD_BASE_URL       optional third OpenAI-compatible provider
  LLM_THIRD_API_KEY
  LLM_THIRD_MODEL
  LLM_THIRD_PRICE_IN / LLM_THIRD_PRICE_OUT   USD per 1M tokens (optional)
  BANWATCH_LLM_MOCK=1      force the mock provider even if keys exist
  BANWATCH_LLM_DISABLED=1  disable the layer (adjust_forecast returns the anchor)
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
CALIBRATION_PATH = PKG_DIR / "calibration.json"

VERDA_BASE_URL = os.environ.get("VERDA_BASE_URL", "https://inference.verda.com/v1")
KEENABLE_BASE_URL = "https://api.keenable.ai/v1"

# Aggregation rules (see adjust.py). Deliberately conservative.
MAX_ABS_DLOGIT_PER_MODEL = 1.5   # each model's proposal is clipped to this before aggregation
HARD_CAP_DLOGIT = 1.0            # final |median adjustment| relative to the anchor
P_MIN, P_MAX = 0.02, 0.98
SAMPLES_PER_MODEL = 2

# USD per 1M tokens, from https://verda.com/pricing (checked 2026-12-03).
# DeepSeek 4.1 Flash is on a -50% promotion; list price is $0.30 / $1.20.
PRICES = {
    "deepseek-4-1-flash-1017": {"in": 0.15, "out": 0.60, "in_list": 0.30, "out_list": 1.20},
    "kimi-k3-1-pro": {"in": 2.00, "out": 10.00, "in_list": 2.00, "out_list": 10.00},
}

OCR_MODEL = "deepseek-4-1-flash-1017"


@dataclass
class Member:
    """One ensemble member = one (provider, model, settings) combination."""
    name: str
    provider: str            # "verda" | "third"
    model: str
    temperature: float = 0.7
    extra: dict = field(default_factory=dict)   # extra request fields, e.g. reasoning_effort
    max_tokens: int = 1200


def _env(name: str) -> str | None:
    v = os.environ.get(name)
    return v.strip() if v and v.strip() else None


def load_dotenv(path: str | os.PathLike | None = None) -> None:
    """Minimal .env loader (no dependency). Never overrides existing env vars, never prints values."""
    candidates = [Path(path)] if path else [Path.cwd() / ".env", PKG_DIR.parent.parent / ".env"]
    for p in candidates:
        if p.is_file():
            for line in p.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
            return


def providers() -> dict[str, dict]:
    """provider name -> {base_url, api_key}; only providers with a key are returned."""
    out = {}
    if _env("VERDA_API_KEY"):
        out["verda"] = {"base_url": VERDA_BASE_URL, "api_key": _env("VERDA_API_KEY")}
    if _env("LLM_THIRD_BASE_URL") and _env("LLM_THIRD_API_KEY") and _env("LLM_THIRD_MODEL"):
        out["third"] = {"base_url": _env("LLM_THIRD_BASE_URL"), "api_key": _env("LLM_THIRD_API_KEY")}
    return out


def ensemble() -> list[Member]:
    """The panel. Two Verda open-weight models; a third provider if configured,
    otherwise DeepSeek Flash with reasoning switched on as the third, diverse member."""
    members = [
        Member("deepseek-flash", "verda", "deepseek-4-1-flash-1017", temperature=0.7),
        Member("kimi-k3.1-pro", "verda", "kimi-k3-1-pro", temperature=0.6, max_tokens=2000),
    ]
    if "third" in providers():
        model = _env("LLM_THIRD_MODEL")
        members.append(Member(f"third:{model}", "third", model, temperature=0.7))
        try:
            PRICES.setdefault(model, {"in": float(_env("LLM_THIRD_PRICE_IN") or 0),
                                      "out": float(_env("LLM_THIRD_PRICE_OUT") or 0)})
        except ValueError:
            pass
    else:
        members.append(Member("deepseek-flash-thinking", "verda", "deepseek-4-1-flash-1017",
                              temperature=0.7, extra={"reasoning_effort": "low"}, max_tokens=4000))
    return members


def use_mock() -> bool:
    return _env("BANWATCH_LLM_MOCK") == "1" or "verda" not in providers()


def layer_disabled() -> bool:
    return _env("BANWATCH_LLM_DISABLED") == "1"


def cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    p = PRICES.get(model)
    if not p:
        return 0.0
    return (prompt_tokens * p["in"] + completion_tokens * p["out"]) / 1e6
