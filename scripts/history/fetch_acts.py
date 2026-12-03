"""Fetch EUR-Lex acts (cosmetics amendments + CLP ATPs) via Keenable into data/raw/history/celex_*.md"""
import sys, pathlib, concurrent.futures as cf
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import kfetch
CELEX = sys.argv[1:]
def one(c):
    out = kfetch.RAW / f"celex_{c}.md"
    if out.exists() and out.stat().st_size > 2000:
        return c, "cached", out.stat().st_size
    url = f"https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:{c}"
    try:
        js = kfetch.fetch([url], max_chars=300000)
        txt = kfetch.page_text(js)[0][1]
    except Exception as e:
        return c, "ERR " + str(e)[:100], 0
    if len(txt) < 1500:
        return c, "SHORT " + txt[:150].replace("\n", " "), len(txt)
    out.write_text(f"<!-- source: {url} -->\n" + txt)
    return c, "ok", len(txt)
with cf.ThreadPoolExecutor(4) as ex:
    for c, s, n in ex.map(one, CELEX):
        print(c, s, n)
