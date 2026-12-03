"""INCI label parsing and matching against the tracked substance list."""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz, process

GREEK = {"α": "alpha", "β": "beta", "γ": "gamma", "δ": "delta", "ε": "epsilon", "ω": "omega",
         "Α": "alpha", "Β": "beta", "Γ": "gamma", "Δ": "delta", "µ": "mu", "μ": "mu"}
DASHES = "‐‑‒–—―−­"
# counter-ions stripped only for a lower-confidence secondary match (zinc etc. deliberately excluded:
# zinc pyrithione and sodium pyrithione are different regulatory entries)
SALT_WORDS = r"\b(?:di|tri|tetra)?(?:sodium|potassium|calcium|magnesium|ammonium)\b|\btea-?\b|\bhcl\b|\bhydrochloride\b"
CAS_RE = re.compile(r"\b(\d{2,7}-\d{2}-\d)\b")
CI_RE = re.compile(r"\bC\.?\s?I\.?\s*(\d{5})\b", re.I)
NOISE_PREFIX = re.compile(
    r"^\s*(?:ingredients?|inci|composition|ingr[ée]dients|zutaten|ingredientes)\s*[:\-–]\s*", re.I)
MAY_CONTAIN = re.compile(r"\[?\s*(?:\+\s*/\s*-|\+/-|may\s+contain|peut\s+contenir|kann\s+enthalten)\s*:?", re.I)
PERCENT = re.compile(r"[<>≤≥~]?\s*\d+(?:[.,]\d+)?\s*%")
FOOTNOTE = re.compile(r"[\*†‡¹²³°#]+")
STOPWORDS = {"", "and", "or", "ingredients", "ingredient", "inci", "may contain", "contains", "etc", "other"}


def norm_text(s: str) -> str:
    """Lowercase, fold Greek letters & accents, unify dashes, collapse whitespace."""
    for g, r in GREEK.items():
        s = s.replace(g, r)
    for d in DASHES:
        s = s.replace(d, "-")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace("’", "'")
    return re.sub(r"\s+", " ", s).strip()


def key(s: str) -> str:
    """Matching key: alphanumerics only ('Butylphenyl-Methylpropional' -> 'butylphenylmethylpropional')."""
    k = re.sub(r"[^a-z0-9]", "", norm_text(s))
    m = re.fullmatch(r"ci(\d{5})", k)
    return f"ci{m.group(1)}" if m else k


def salt_key(s: str) -> str:
    return key(re.sub(SALT_WORDS, " ", norm_text(s)))


# ------------------------------------------------------------------ splitting
def _split_top(text: str, seps: str) -> list[str]:
    """Split on separator characters that are not inside brackets."""
    out, buf, depth = [], [], 0
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if ch in seps and depth == 0:
            out.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    out.append("".join(buf))
    return out


def clean_token(t: str) -> str:
    t = PERCENT.sub(" ", t)
    t = FOOTNOTE.sub(" ", t)
    t = MAY_CONTAIN.sub(" ", t)
    t = re.sub(r"^\W+|[^\w\)\]]+$", "", t.strip())   # stray leading/trailing punctuation
    t = re.sub(r"\s+", " ", t)
    # unbalanced brackets from OCR
    for a, b in ("()", "[]", "{}"):
        if t.count(a) != t.count(b):
            t = t.replace(a, " ").replace(b, " ").strip()
    t = re.sub(r"^\W+|[^\w\)\]]+$", "", t.strip())
    return t.strip()


def split_inci(text: str) -> list[str]:
    """Split label text into ingredient tokens (original spelling, cleaned)."""
    if not text:
        return []
    text = text.replace("\r", "\n")
    text = NOISE_PREFIX.sub("", text)
    text = MAY_CONTAIN.sub(",", text)                      # "[+/- CI 77491, ...]" -> list continues
    text = re.sub(r"(?<=[a-z\)])\.\s+(?=[A-Z])", ", ", text)  # sentence-like periods
    text = re.sub(r"\.\s*$", "", text.strip())
    parts = _split_top(text, ",;\n•·|")
    tokens = []
    for p in parts:
        p = p.strip()
        # outer bracket groups such as "[+/- CI 77491, CI 77492]" -> recurse
        m = re.fullmatch(r"[\[\{](.*)[\]\}]", p, re.S)
        if m:
            tokens.extend(split_inci(m.group(1)))
            continue
        t = clean_token(p)
        if norm_text(t) in STOPWORDS or len(key(t)) < 2:
            continue
        tokens.append(t)
    return tokens


# ------------------------------------------------------------------ matching
@dataclass
class Match:
    input: str
    substance_id: str | None
    matched_name: str | None
    method: str          # exact_inci | synonym | cas | ci_number | salt_stripped | fuzzy | none
    confidence: float


class Matcher:
    def __init__(self, substances: list[dict]):
        self.exact: dict[str, tuple[str, str, str]] = {}   # key -> (id, name, method)
        self.salt: dict[str, tuple[str, str]] = {}
        self.cas: dict[str, str] = {}
        for s in substances:
            sid = s["id"]
            for n in s.get("inci_names") or []:
                self._add(key(n), sid, n, "exact_inci")
            for n in [s.get("name")] + (s.get("synonyms") or []):
                if n:
                    self._add(key(n), sid, n, "synonym")
            for c in s.get("cas") or []:
                self.cas[c.strip()] = sid
            for n in (s.get("inci_names") or []) + [s.get("name") or ""]:
                sk = salt_key(n)
                if len(sk) >= 4:
                    self.salt.setdefault(sk, (sid, n))
        self.fuzzy_keys = [k for k in self.exact if len(k) >= 5]

    def _add(self, k: str, sid: str, name: str, method: str):
        if len(k) >= 2 and (k not in self.exact or (method == "exact_inci" and self.exact[k][2] != "exact_inci")):
            self.exact[k] = (sid, name, method)

    def _one(self, cand: str) -> tuple[str | None, str | None, str, float]:
        k = key(cand)
        if not k:
            return None, None, "none", 0.0
        for c in CAS_RE.findall(cand):
            if c in self.cas:
                return self.cas[c], c, "cas", 1.0
        if k in self.exact:
            sid, name, method = self.exact[k]
            return sid, name, ("ci_number" if k.startswith("ci") and k[2:].isdigit() else method), (1.0 if method == "exact_inci" else 0.97)
        ci = CI_RE.search(cand)
        if ci and f"ci{ci.group(1)}" in self.exact:
            sid, name, _ = self.exact[f"ci{ci.group(1)}"]
            return sid, name, "ci_number", 0.98
        sk = salt_key(cand)
        if sk and sk != k and sk in self.salt:
            sid, name = self.salt[sk]
            return sid, name, "salt_stripped", 0.85
        if len(k) >= 6 and self.fuzzy_keys:
            best = process.extractOne(k, self.fuzzy_keys, scorer=fuzz.ratio, score_cutoff=88)
            if best:
                sid, name, _ = self.exact[best[0]]
                # confidence scales from 0.6 at score 88 to 0.9 at score 100
                return sid, name, "fuzzy", round(0.6 + (best[1] - 88) / 12 * 0.3, 3)
        return None, None, "none", 0.0

    def match(self, token: str) -> Match:
        # candidates: whole token, the part outside brackets, each bracketed alternative ("Aqua (Water)")
        outside = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", token).strip()
        inside = re.findall(r"\(([^)]*)\)", token)
        cands = [token, outside] + inside
        cands += [c for x in inside for c in x.split("/")]
        best = (None, None, "none", 0.0)
        for c in cands:
            c = c.strip()
            if not c:
                continue
            r = self._one(c)
            if r[3] > best[3]:
                best = r
            if best[3] >= 1.0:
                break
        return Match(token, best[0], best[1], best[2], best[3])


def parse_and_match(text: str, matcher: Matcher) -> list[Match]:
    """Tokens joined by 'and' are split only if the whole token doesn't already match."""
    out = []
    for t in split_inci(text):
        m = matcher.match(t)
        if m.substance_id is None and re.search(r"\s(?:and|&)\s", t, re.I):
            for sub in re.split(r"\s+(?:and|&)\s+", t, flags=re.I):
                sub = clean_token(sub)
                if sub:
                    out.append(matcher.match(sub))
            continue
        out.append(m)
    return out
