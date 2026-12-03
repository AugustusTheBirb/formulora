"""Label OCR: photo of a cosmetic label -> INCI ingredient list, via a vision-capable model on
Verda Inference (DeepSeek 4.1 Flash accepts OpenAI-style image_url data URIs)."""
from __future__ import annotations

import base64
import re

from . import config
from .providers import chat, mock_chat

OCR_PROMPT = """This is a photo of a cosmetic product label. Transcribe ONLY the ingredient list (INCI), verbatim, in the order printed.
- Start after the heading (Ingredients / INCI / Ingrédients / Inhaltsstoffe ...); do not include the heading.
- Separate ingredients with ", ". Keep parentheses, slashes, CI numbers and percentages exactly as printed.
- Join words hyphenated across line breaks. Do not translate, correct, reorder, explain or add anything.
- If there is no ingredient list, return exactly: NONE"""

_HEADINGS = r"^(?:ingredients?|inci|ingr[ée]dients?|inhaltsstoffe|ingredientes|ingredienti|composition)\s*[:\-]?\s*"


def _mime(b: bytes) -> str:
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    if b[:3] == b"GIF":
        return "image/gif"
    return "image/jpeg"


def postprocess(text: str) -> str:
    """Normalise model output into a clean comma-separated INCI string."""
    t = (text or "").strip()
    t = re.sub(r"^```[a-z]*\s*|\s*```$", "", t, flags=re.I).strip()
    if t.upper().startswith("NONE"):
        return ""
    t = re.sub(_HEADINGS, "", t, flags=re.I)
    t = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t)          # de-hyphenate line breaks
    t = re.sub(r"\s*[;•·]\s*", ", ", t)                    # bullets / semicolons -> commas
    t = re.sub(r"\s+", " ", t)
    parts = [p.strip(" .,") for p in re.split(r",(?![^()]*\))", t)]   # split on commas outside ()
    return ", ".join(p for p in parts if p)


def ocr_label(image_bytes: bytes, mock: bool | None = None, return_trace: bool = False):
    """image bytes (png/jpeg/webp) -> INCI text. With return_trace, returns (text, trace)."""
    config.load_dotenv()
    is_mock = config.use_mock() if mock is None else mock
    member = config.Member("ocr", "verda", config.OCR_MODEL, temperature=0.0, max_tokens=1500)
    url = f"data:{_mime(image_bytes)};base64,{base64.b64encode(image_bytes).decode()}"
    messages = [{"role": "user", "content": [
        {"type": "text", "text": OCR_PROMPT},
        {"type": "image_url", "image_url": {"url": url}}]}]
    r = (mock_chat if is_mock else chat)(member, messages, json_mode=False)
    text = postprocess(r["content"])
    if return_trace:
        return text, {"model": r["model"], "mock": is_mock, "usage": r["usage"], "cost_usd": r["cost_usd"],
                      "raw": r["content"][:2000]}
    return text


def ocr_label_file(path: str, **kw):
    with open(path, "rb") as f:
        return ocr_label(f.read(), **kw)
