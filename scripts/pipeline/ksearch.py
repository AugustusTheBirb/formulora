"""Run several Keenable searches, print compact results. args: after_date then queries."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__file__))
from keenable import search
after = sys.argv[1] if sys.argv[1] != "-" else None
for q in sys.argv[2:]:
    print("\n######", q)
    d = search(q, after, 8)
    for r in d.get("results", []):
        sn = r.get("snippet","").replace("\n"," ")
        print(f"- {(r.get("published_at") or "")[:10]} {r.get('title','')[:100]}\n  {r.get('url')}\n  {sn[:900]}")
