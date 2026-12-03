"""Smoke test / demo CLI.

    python -m backend.llm.smoke adjust [substance_id]      # one adjust_forecast call
    python -m backend.llm.smoke ocr [image_path]           # one OCR call (makes a test image if none)
    python -m backend.llm.smoke make-image out.png         # render a synthetic label with PIL

Uses the real Verda API if VERDA_API_KEY is set (in env or repo .env), else the mock.
Never prints keys."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import config
from .adjust import adjust_forecast
from .ocr import ocr_label

REPO = config.PKG_DIR.parent.parent
TEST_INCI = ("Aqua, Glycerin, Cetearyl Alcohol, Caprylic/Capric Triglyceride, "
             "Tetrahydrofurfuryl Methacrylate, Hydroxyethyl Methacrylate, Butylparaben, "
             "Phenoxyethanol, Parfum, Limonene, CI 77891")


def make_label_image(path: str, inci: str = TEST_INCI) -> str:
    from PIL import Image, ImageDraw, ImageFont
    import textwrap
    W = 900
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 26)
        bold = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)
    except OSError:
        font = bold = ImageFont.load_default()
    lines = textwrap.wrap("INGREDIENTS: " + inci, 52)
    img = Image.new("RGB", (W, 200 + 36 * len(lines)), (250, 246, 238))
    d = ImageDraw.Draw(img)
    d.text((40, 30), "GLOW NAIL GEL  - 15 ml", font=bold, fill=(40, 40, 40))
    d.text((40, 80), "Apply a thin layer and cure under LED lamp.", font=font, fill=(90, 90, 90))
    for i, ln in enumerate(lines):
        d.text((40, 140 + 36 * i), ln, font=font, fill=(20, 20, 20))
    img.save(path)
    return path


def _demo_base(sub: dict) -> dict:
    """Stand-in for the statistical engine's output when run standalone."""
    stage = (sub.get("pipeline") or [{}])[-1].get("stage")
    return {"route": sub.get("route"), "stage": stage, "p_ban_12m": 0.45, "p_ban_24m": 0.7,
            "p_ban_36m": 0.8, "expected_date": "2027-06", "interval_80": ["2027-02", "2028-06"],
            "risk": "likely", "reason": f"Stage {stage}: demo anchor (statistical engine not attached).",
            "next_signal": "Omnibus act adoption"}


def main(argv):
    config.load_dotenv(REPO / ".env")
    cmd = argv[1] if len(argv) > 1 else "adjust"
    print(f"mode: {'MOCK' if config.use_mock() else 'REAL Verda'}", file=sys.stderr)
    if cmd == "make-image":
        print(make_label_image(argv[2] if len(argv) > 2 else "label.png"))
    elif cmd == "ocr":
        path = argv[2] if len(argv) > 2 else make_label_image(str(config.PKG_DIR / "tests" / "label_test.png"))
        text, trace = ocr_label(Path(path).read_bytes(), return_trace=True)
        print(json.dumps({"text": text, "expected": TEST_INCI, "exact_match": text == TEST_INCI,
                          **{k: trace[k] for k in ("model", "mock", "usage", "cost_usd")}}, indent=2))
    elif cmd == "adjust":
        import os
        data = Path(os.environ.get("BANWATCH_SUBSTANCES", REPO / "data" / "substances.json"))
        subs = json.loads(data.read_text())["substances"]
        sid = argv[2] if len(argv) > 2 else subs[0]["id"]
        sub = next(s for s in subs if s["id"] == sid)
        out = adjust_forecast(sub, _demo_base(sub))
        print(json.dumps(out, indent=2, ensure_ascii=False))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
