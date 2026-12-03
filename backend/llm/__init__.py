"""Banwatch LLM layer: inside-view adjustment of the statistical forecast, label OCR, and a
Platt calibration hook. Self-contained; depends only on the CONTRACT.md data shapes.

Public API:
    adjust_forecast(substance, base, as_of=None, enabled=True) -> dict
    ocr_label(image_bytes) -> str
    fit_platt(pairs) -> dict

The LLM layer is for LIVE forecasts only. Do not use it in historical backtests: the models
know past outcomes from their training data. Disable with enabled=False or
BANWATCH_LLM_DISABLED=1. Without VERDA_API_KEY a clearly labelled mock provider is used.
"""
from .adjust import adjust_forecast
from .calibration import apply_calibration, fit_platt, load_calibration
from .ocr import ocr_label, ocr_label_file

__all__ = ["adjust_forecast", "ocr_label", "ocr_label_file", "fit_platt", "apply_calibration",
           "load_calibration"]
