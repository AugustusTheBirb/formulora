"""Inline docs/calibration/calibration.json into docs/calibration/index.html (before/after reliability + eval table)."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P = ROOT / "docs/calibration/index.html"
C = json.loads((ROOT / "docs/calibration/calibration.json").read_text())
s = P.read_text()
i = s.index("const R=") + len("const R=")
_, j = json.JSONDecoder().raw_decode(s, i)
s = (s[:i] + json.dumps({h: C[h] for h in ("12", "24", "36")}) + s[j:])
s = s.replace("const H=", "const B=" + json.dumps(C["before"]) + ",EV=" + json.dumps(C["eval"]) + ";\nconst H=", 1)
s = re.sub(r"<h1>.*?</h1>", "<h1>Banwatch after recalibration: sharper at 12 and 24 months, the middle still thin</h1>", s, flags=re.S)
s = re.sub(r'<p class="lede">.*?</p>', '<p class="lede">Rolling backtest: the model was frozen at 16 dates from Jan 2018 to Jul 2025, '
           'trained only on what had happened by then, and asked for each substance already in the pipeline whether it would be '
           'banned within 12, 24 and 36 months. Filled dots: current engine. Hollow grey dots: the engine before this change. '
           'On the diagonal is perfect calibration. Model choices were scored by <b>act-grouped, point-in-time cross-validation</b> '
           '(the scored Omnibus act never trains its own forecast) on origins before 2024, and checked on a <b>hold-out</b> of the '
           'four origins from Jan 2024.</p>', s, flags=re.S)
s = s.replace("document.getElementById('figs').innerHTML=H.map(h=>{const r=R[h];return `<div><b>${pct(1-r.brier/r.clim)}</b><span>Brier skill at ${h} months",
              "document.getElementById('figs').innerHTML=H.map(h=>{const r=R[h];return `<div><b>${pct(1-B[h].brier/B[h].clim)} → ${pct(1-r.brier/r.clim)}</b><span>Brier skill at ${h} months (before → after)")
s = s.replace(" const mx=Math.max(...R[h].bins.map(b=>b.n));",
              " const mx=Math.max(...R[h].bins.map(b=>b.n));\n B[h].bins.forEach(b=>{o+=`<circle cx=\"${x(b.pred)}\" cy=\"${y(b.obs)}\" r=\"${4+10*Math.sqrt(b.n/mx)}\" fill=\"none\" stroke=\"var(--mute)\" stroke-width=\"1.5\" opacity=\".7\"/>`});")
s = s.replace("s.querySelectorAll('circle')", "s.querySelectorAll('circle[data-i]')")
bul = """<ul>
<li><b>What was wrong.</b> Two timing failures produced most of the middle-bin error. (1) After a CLP ATP fixed a future applicability date, the model still conditioned on "time elapsed since the ATP" against short lead times seen so far, so near-certain bans on that date were scored 20–30% (e.g. 13 ATP-13 substances at Jul 2019: predicted 28%, all banned within 12 months). (2) For CMR substances at the RAC-opinion stage, the single "RAC → ban" lead distribution was learned only from already-banned cases, so it was biased short and spread probability over the wrong months (24-month forecasts of 50–90% came true 20–30%).</li>
<li><b>Fix 1, CLP-date rule.</b> Once the ATP fixes the date, P(ban on that date) is learned from all resolved CMR cases, with Art. 15 exemptions counted as misses; a CMR substance with an SCCS assessment on record (the trace of an exemption request: 6 of 6 such cases were exempted) gets its own, much lower rate.</li>
<li><b>Fix 2, stage-by-stage model at the RAC stage.</b> Ban = ATP applicability date, so P(ban within h) = rate × P(RAC→ATP wait + ATP→applicability lag lands in the window), with the RAC→ATP wait estimated by Kaplan-Meier from every RAC opinion visible at the time (including those still waiting), not only from finished bans. Used for 12 and 24 months; at 36 months it did not beat the old model in cross-validation, so the old stage model is kept there (made monotone).</li>
<li><b>Still weak.</b> The 36-month 20–30% bin still comes true about 60% of the time, and at 12 months the 20–50% bins rarely come true. Outcomes arrive in act-sized batches (about 20 acts), so every reliability point rests on a handful of independent events; treat the whiskers as optimistic.</li>
<li><b>Honesty notes.</b> The exemption flag was found while looking at hold-out errors (silver, hexyl salicylate, o-phenylphenol), so its hold-out gain is not clean; it also improved the pre-2024 cross-validation. History is mostly substances that did get regulated, so absolute ban rates are biased upward. Legally fixed dates are excluded.</li>
</ul>
<h2>Candidates (act-grouped CV on origins before 2024 · hold-out from 2024)</h2>
<div class="scroll"><table id="ev"></table></div>"""
s = re.sub(r"<ul>.*?</ul>", bul, s, count=1, flags=re.S)
s = s.replace("}</script></body></html>",
              "document.getElementById('ev').innerHTML='<tr><th>Model</th><th>Split</th>'+H.map(h=>`<th>${h} mo Brier</th><th>${h} mo log loss</th>`).join('')+'</tr>'"
              "+Object.entries(EV).flatMap(([k,v])=>['dev','holdout'].map(sp=>`<tr><td>${k}</td><td>${sp==='dev'?'CV':'hold-out'}</td>`+H.map(h=>`<td>${v[sp][h].brier.toFixed(3)}</td><td>${v[sp][h].logloss.toFixed(3)}</td>`).join('')+'</tr>')).join('');\n}</script></body></html>")
P.write_text(s)
