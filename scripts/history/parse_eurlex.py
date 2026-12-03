"""Parse cached EUR-Lex texts (data/raw/history/celex_*.md) into structured JSON.

- act metadata: adoption date, OJ publication date, application date(s)
- CLP ATPs: per-substance RAC opinion dates from the recitals
- cosmetics acts: Annex II entries added (number, name, CAS)
Writes data/raw/history/parsed_acts.json
"""
import json, re, pathlib, datetime as dt

ROOT = pathlib.Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "history"
MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                       "September", "October", "November", "December"], 1)}
DATE = r"(\d{1,2}) (January|February|March|April|May|June|July|August|September|October|November|December) (\d{4})"
CAS = r"\b\d{2,7}-\d{2}-\d\b"


def iso(d, m, y):
    return dt.date(int(y), MONTHS[m], int(d)).isoformat()


def flat(t):
    t = t.replace("\n", " ").replace("|", " ")
    t = re.sub(r"-{3,}", " ", t)
    return re.sub(r"\s+", " ", t)


def meta(celex, t):
    f = flat(t)
    out = {"celex": celex, "url": f"https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:{celex}"}
    m = re.search(r"((?:COMMISSION )?(?:DELEGATED |IMPLEMENTING )?REGULATION \(EU\) (\d{4}/\d+)) of " + DATE, f)
    if m:
        out["title"] = m.group(1)
        out["number"] = m.group(2)
        out["adopted"] = iso(*m.group(3, 4, 5))
        out["adopted_quote"] = m.group(0)
    # publication: new format '| | 2024/2564 | 30.9.2024 |' ; old format '| 3.11.2021 | EN | Official Journal'
    m = re.search(r"\|\s*\|\s*\d{4}/\d+\s*\|\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\s*\|", t) or \
        re.search(r"\|\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\s*\|\s*EN\s*\|", t)
    if m:
        out["published"] = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        out["published_quote"] = m.group(0).strip()
    m = re.search(r"(?:It|This Regulation) shall apply from " + DATE + r"[^.]{0,300}", f)
    if m:
        out["applies"] = iso(*m.group(1, 2, 3))
        out["applies_quote"] = m.group(0)[:300]
    # placing / making-available dates from footnotes
    out["placing_dates"] = sorted({iso(*x) for x in re.findall(r"From " + DATE + r" (?:cosmetic )?products[^.]{0,120}placed on the (?:Union )?market", f)})
    out["available_dates"] = sorted({iso(*x) for x in re.findall(r"From " + DATE + r" (?:cosmetic )?products[^.]{0,120}made available on the (?:Union )?market", f)})
    return out, f


def rac_opinions(f):
    ops = []
    ms = list(re.finditer(r"Opinion (?:of )?" + DATE + r" (?:[Cc]oncerning|on) ", f))
    for i, m in enumerate(ms):
        stop = ms[i + 1].start() if i + 1 < len(ms) else m.end() + 1500
        name = f[m.end():stop]
        cut = re.search(r"\(\d\) (?:[A-Z]|It )|\( ?\d ?\) (?:OJ|ECHA)|Opinions? (?:can|are)|Article \d", name)
        if cut and i + 1 == len(ms):
            name = name[:cut.start()]
        name = re.sub(r"[\s,;—–.]+$", "", name.strip())
        if i + 1 == len(ms):
            name = re.split(r"[;,.] (?=[A-Z(])", name)[0][:300]
        ops.append({"date": iso(*m.group(1, 2, 3)), "name": name.strip(), "quote": m.group(0) + name.strip()[:300]})
    return ops


def annex_ii_added(f):
    """Find 'Annex II ... following entries are added/inserted' then walk sequential entry numbers."""
    a = re.search(r"(?:in )?Annex II(?: to Regulation \(EC\) No 1223/2009)? is amended as follows|in Annex II,? the following entr|Annex II is amended|\(1\) Annex II", f)
    if not a:
        return []
    m = re.compile(r"following entr(?:y is|ies are) (?:added|inserted)").search(f, a.start(), a.start() + 6000)
    if not m:
        return []
    seg = f[m.end(): m.end() + 60000]
    # end of Annex II block: next '(2)' annex instruction
    end = re.search(r"\(\d\) (?:in )?Annex (?:III|IV|V|VI)\b|Annex III is amended|in Annex III", seg)
    if end:
        seg = seg[: end.start()]
    first = re.search(r"[‘'](1[3-9]\d\d) ", seg)
    if not first:
        xs = re.search(r"[‘']x ", seg)
        if not xs:
            return []
        parts = re.split(r"(?:^| )x (?=[A-Za-z0-9(\[])", seg[xs.start() + 1:])
        out = []
        for i, chunk in enumerate([c for c in parts if c.strip()]):
            cas = re.findall(CAS, chunk)
            name = re.split(CAS, chunk)[0].strip(" ’'‘;-")
            out.append({"entry": None, "name": name[:300], "cas": cas, "raw": chunk[:400]})
        return out
    n = int(first.group(1))
    pos = [(n, first.start() + 1)]
    while True:
        nxt = re.search(r"(?<![\d-])%d(?![\d-])\s" % (n + 1), seg[pos[-1][1] + 4:])
        if not nxt:
            break
        n += 1
        pos.append((n, pos[-1][1] + 4 + nxt.start()))
    entries = []
    for i, (num, p) in enumerate(pos):
        chunk = seg[p: pos[i + 1][1] if i + 1 < len(pos) else len(seg)]
        chunk = chunk[len(str(num)):].strip()
        cas = re.findall(CAS, chunk)
        name = re.split(CAS + r"|\s[—-]\s*$", chunk)[0]
        name = re.sub(r"\s+(?:—|-)\s*(?:—|-)?\s*$", "", name).strip(" ’'‘;")
        entries.append({"entry": num, "name": name[:300], "cas": cas, "raw": chunk[:400]})
    return entries


def main():
    res = {}
    for p in sorted(RAW.glob("celex_*.md")):
        celex = p.stem.split("_", 1)[1]
        t = p.read_text()
        m, f = meta(celex, t)
        if "1272/2008" in f[:3000] and "ATP" not in m:
            m["rac_opinions"] = rac_opinions(f)
        m["annex_ii_added"] = annex_ii_added(f)
        res[celex] = m
    (RAW / "parsed_acts.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    for c, m in res.items():
        print(c, m.get("number"), "adopted", m.get("adopted"), "pub", m.get("published"), "applies", m.get("applies"),
              "RAC", len(m.get("rac_opinions", [])), "AnnexII+", len(m["annex_ii_added"]),
              "placing", m["placing_dates"][:2])


if __name__ == "__main__":
    main()
