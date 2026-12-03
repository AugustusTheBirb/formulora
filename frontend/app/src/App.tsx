import { useEffect, useRef, useState } from 'react'
import { analyzeImage, analyzeText, ApiError, startCheckout, type AnalyzeResult, type CheckoutResult, type Evidence, type Ingredient } from './api'
import demo from './demo_products.json'

type Product = { id: string; name: string; category: string; inci_text: string }
const DEMOS: Product[] = (demo as { products: Product[] }).products.filter(p => ['spf50-fluid', 'lash-serum'].includes(p.id))

type Job = { kind: 'text'; text: string; llm: boolean; label: string } | { kind: 'image'; file: File; llm: boolean; label: string }
type Err = { title: string; body: string }

/* ---------- formatting ---------- */
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
function fmtDate(s?: string | null): string {
  if (!s) return '—'
  const [y, m, d] = s.split('-')
  if (!m) return y
  const mm = MON[parseInt(m, 10) - 1] ?? m
  return d ? `${parseInt(d, 10)} ${mm} ${y}` : `${mm} ${y}`
}
const pct = (p: number) => (p >= 0.995 ? '>99%' : p > 0 && p < 0.01 ? '<1%' : `${Math.round(p * 100)}%`)
const ACR = new Set(['rac', 'seac', 'sccs', 'clp', 'cmr', 'wto', 'reach', 'atp', 'echa', 'eu', 'pbt', 'svhc', 'ed', 'tbt', 'sccp', 'cosing', 'oj'])
function stageName(s?: string | null): string {
  if (!s) return ''
  const named: Record<string, string> = { ban_applies: 'Ban applies', act_adopted: 'Act adopted', wto_notification: 'WTO notice', reach_seac_opinion: 'SEAC opinion', reach_rac_opinion: 'RAC opinion' }
  if (named[s]) return named[s]
  const w = s.split('_').map(x => (ACR.has(x) ? x.toUpperCase() : x))
  w[0] = w[0].charAt(0).toUpperCase() + w[0].slice(1)
  return w.join(' ')
}
const host = (u: string) => { try { return new URL(u).hostname.replace(/^www\./, '') } catch { return u } }

/* ---------- grouping ---------- */
type GroupKey = 'law' | 'likely' | 'watch' | 'clear' | 'unrec'
const GROUPS: { key: GroupKey; title: string; note: string; f: string; c2: string; dot: string }[] = [
  { key: 'law', title: 'Banned or restricted', note: 'Already banned or restricted in the EU, or the date is fixed in law.', f: '#fbd9d6', c2: '#a8321b', dot: '#e8553a' },
  { key: 'likely', title: 'Likely', note: 'The EU is far along the path to a ban or restriction.', f: '#fdefc4', c2: '#80540c', dot: '#f2b045' },
  { key: 'watch', title: 'Watch', note: 'Early signals. Worth keeping an eye on.', f: '#fff3e6', c2: '#80540c', dot: '#f2b045' },
  { key: 'clear', title: 'Clear', note: 'No open EU ban or restriction procedure that we track.', f: '#dcebd5', c2: '#3e6536', dot: '#a9cfa0' },
  { key: 'unrec', title: 'Not recognised', note: 'Not on our watchlist: no known EU ban pipeline.', f: '#fff', c2: '#5c3d32', dot: '#ebcdbd' },
]
function groupOf(i: Ingredient): GroupKey {
  if (!i.tracked || !i.matched_id) return 'clear'
  if (i.status_today === 'banned' || i.forecast.risk === 'imminent') return 'law'
  if (i.forecast.risk === 'likely') return 'likely'
  if (i.forecast.risk === 'watch') return 'watch'
  return 'clear'
}

/* ---------- app ---------- */
export default function App() {
  const [hash, setHash] = useState(location.hash)
  const [result, setResult] = useState<AnalyzeResult | null>(() => { try { return JSON.parse(sessionStorage.getItem('fl.result') || 'null') } catch { return null } })
  const [label, setLabel] = useState<string>(() => sessionStorage.getItem('fl.label') || 'Your formula')
  const [job, setJob] = useState<Job | null>(null)
  const [finishing, setFinishing] = useState(false)
  const [err, setErr] = useState<Err | null>(null)
  const [checkout, setCheckout] = useState<{ product: 'report' | 'watch'; res?: CheckoutResult; err?: string } | null>(null)

  useEffect(() => { const h = () => setHash(location.hash); addEventListener('hashchange', h); return () => removeEventListener('hashchange', h) }, [])

  async function run(j: Job) {
    setErr(null); setJob(j)
    try {
      const r = j.kind === 'text' ? await analyzeText(j.text, j.llm) : await analyzeImage(j.file, j.llm)
      if (!r.ingredients?.length) throw new ApiError('http', j.kind === 'image' ? "We couldn't read any ingredients on that photo. Try a sharper, straight-on shot of the INCI list, or paste the text." : "We couldn't find any ingredients in that text. Paste the INCI list, separated by commas.")
      setFinishing(true); await new Promise(res => setTimeout(res, 550))
      setResult(r); setLabel(j.label)
      try { sessionStorage.setItem('fl.result', JSON.stringify(r)); sessionStorage.setItem('fl.label', j.label) } catch { /* quota */ }
      location.hash = '#report'; scrollTo(0, 0)
    } catch (e) {
      const ae = e instanceof ApiError ? e : new ApiError('http', String(e))
      const ocr = j.kind === 'image'
      setErr({
        title: ae.kind === 'down' ? 'The forecaster is offline' : ocr ? "We couldn't read that label" : "That didn't work",
        body: ocr && ae.kind === 'http' && /answered 5\d\d/.test(ae.message) ? "We couldn't read the ingredients on that photo. Try a sharper, straight-on shot of the INCI list, or paste the text instead." : ae.message,
      })
    } finally { setJob(null); setFinishing(false) }
  }

  async function buy(product: 'report' | 'watch') {
    setCheckout({ product })
    try {
      const res = await startCheckout(product, result?.as_of)
      if (res.checkout_url) { location.href = res.checkout_url; return }
      setCheckout({ product, res })
    } catch (e) { setCheckout({ product, err: e instanceof Error ? e.message : String(e) }) }
  }

  const showReport = hash === '#report' && result
  return (
    <>
      {job ? <Loading job={job} done={finishing} /> : showReport ? <Report r={result} label={label} onBuy={buy} /> : <Landing onRun={run} err={err} clearErr={() => setErr(null)} />}
      {checkout && <CheckoutModal c={checkout} onClose={() => setCheckout(null)} />}
    </>
  )
}

/* ---------- shared bits ---------- */
function Nav({ landing, onNew }: { landing?: boolean; onNew?: () => void }) {
  return (
    <nav>
      <a className="logo" href="#" onClick={e => { e.preventDefault(); history.pushState('', '', location.pathname); dispatchEvent(new HashChangeEvent('hashchange')); scrollTo(0, 0) }}><span className="dia" />Formulora</a>
      <span className="sp" />
      {landing ? (<><a className="l" href="#how">How it works</a><a className="l" href="#proof">Track record</a><a className="l" href="#price">Pricing</a><a className="btn o" href="#check">Sign in</a></>)
        : <button className="btn o" onClick={onNew}>New check</button>}
    </nav>
  )
}
function Footer() {
  return <footer><div><a className="logo" href="#"><span className="dia" />Formulora</a><p style={{ marginTop: 8 }}>Forecasts from ECHA, SCCS, EUR-Lex and WTO records. Payments by CREEM.</p></div></footer>
}

/* ---------- landing ---------- */
function Landing({ onRun, err, clearErr }: { onRun: (j: Job) => void; err: Err | null; clearErr: () => void }) {
  const [text, setText] = useState('')
  const [text2, setText2] = useState('')
  const [llm, setLlm] = useState(false)
  const [drag, setDrag] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  const submit = (t: string) => { const v = t.trim(); if (v) onRun({ kind: 'text', text: v, llm, label: 'Your formula' }) }
  const pickFile = (f?: File | null) => { if (f) onRun({ kind: 'image', file: f, llm, label: f.name.replace(/\.[a-z0-9]+$/i, '') || 'Your label' }) }

  return (
    <>
      <header className="hero"><div className="wrap">
        <Nav landing />
        <div className="hg">
          <div>
            <h1>See EU ingredient bans coming, years ahead</h1>
            <p className="lede">Paste your INCI list or snap the label. We'll tell you what the EU is moving against, and when.</p>
            <form className={'hin' + (drag ? ' drag' : '')} onSubmit={e => { e.preventDefault(); submit(text) }}
              onDragOver={e => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)}
              onDrop={e => { e.preventDefault(); setDrag(false); pickFile(e.dataTransfer.files?.[0]) }}>
              <label htmlFor="hinci" className="sr">INCI list</label>
              <input id="hinci" value={text} onChange={e => setText(e.target.value)} placeholder="Paste INCI list, or drop a photo" />
              <input ref={fileRef} type="file" accept="image/*" className="sr" onChange={e => pickFile(e.target.files?.[0])} />
              <button type="button" className="btn o photo" onClick={() => fileRef.current?.click()}>Photo</button>
              <button className="btn c">Check free</button>
            </form>
            <div className="opts">
              <label className="tog"><input type="checkbox" checked={llm} onChange={e => setLlm(e.target.checked)} /><span className="sw" />Ask the AI panel (slower)</label>
            </div>
            <div className="chips"><span>Try an example</span>
              <div className="exs">{DEMOS.map(p => <button key={p.id} type="button" className="ex" onClick={() => onRun({ kind: 'text', text: p.inci_text, llm, label: p.name })}><b>{p.name}</b><small>{p.id === 'lash-serum' ? 'Lash serum' : 'Sunscreen'}</small></button>)}</div>
            </div>
            {err && <div className="alert" role="alert"><b>{err.title}</b><span>{err.body}</span><button className="x" onClick={clearErr} aria-label="Dismiss">Close</button></div>}
          </div>
          <Diagram />
        </div>
      </div></header>

      <section id="how"><div className="wrap">
        <h2>Bans don't come out of nowhere</h2>
        <p className="lede" style={{ maxWidth: '56ch' }}>Every EU cosmetics ban follows the same public steps. We timed them across 176 past cases.</p>
        <div className="path">
          {[['Risk committee', "ECHA's RAC calls it a CMR", '44 mo', 'median to ban'], ['Classification', 'CLP Annex VI is amended', '19 mo', 'median to ban'], ['WTO notice', 'The draft act goes public', '12 mo', 'median to ban'], ['Act adopted', 'The date is written into law', 'Final', 'exact date set'], ['Ban applies', "Unsold stock can't be sold", '0 mo', 'no sell-through']].map(([b, s, e, sm]) =>
            <div className="stop" key={b}><span className="node" /><b>{b}</b><span>{s}</span><em>{e}<small>{sm}</small></em></div>)}
        </div>
      </div></section>

      <section id="proof" style={{ paddingTop: 0 }}><div className="wrap proof">
        <div className="hero-n">30 of 34<small>EU bans flagged two years before they applied, using only what was public at the time.</small></div>
        <div><h2>It saw the last wave coming</h2><p className="lede" style={{ maxWidth: '48ch', margin: 0 }}>We froze the model on 1 January 2024. All 18 substances banned in the May 2026 wave were already on its list, 28 months early.</p></div>
      </div></section>

      <section id="price" style={{ paddingTop: 0 }}><div className="wrap">
        <h2>One report, or your whole range</h2>
        <div className="plans">
          <div className="plan"><div className="a">€49<small>per product</small></div><ul><li>Status today for every ingredient, with the legal text</li><li>Forecast date, range and what to watch next</li><li>A PDF for your safety assessor</li></ul><a className="btn o" href="#check">Get one report</a></div>
          <div className="plan main"><span className="tagr">Recommended</span><div className="a">€29<small>per month</small></div><ul><li>Your whole range, watched</li><li>A heads-up when any ingredient moves a step</li><li>Fresh forecasts after every new opinion</li><li>Cancel anytime</li></ul><a className="btn c" href="#check">Start watching</a></div>
        </div>
      </div></section>

      <section id="check" style={{ paddingTop: 0 }}><div className="wrap"><div className="close">
        <h2>What's in your formula?</h2>
        <form onSubmit={e => { e.preventDefault(); submit(text2) }}><label htmlFor="inci" className="sr">INCI list</label><textarea id="inci" value={text2} onChange={e => setText2(e.target.value)} placeholder="Aqua, Glycerin, Octocrylene, Aminomethyl Propanol, Parfum…" /><button className="btn c">Forecast it</button></form>
      </div>
        <Footer />
      </div></section>
    </>
  )
}

function Diagram() {
  const st = useRef<HTMLDivElement>(null), w = useRef<SVGSVGElement>(null)
  useEffect(() => {
    const S0 = st.current!, W = w.current!
    const draw = () => {
      if (getComputedStyle(W).display === 'none') return
      const S = S0.getBoundingClientRect(); let o = ''
      S0.querySelectorAll<HTMLElement>('.card[data-pin]').forEach(c => {
        const p = S0.querySelector('#' + c.dataset.pin); if (!p) return
        const P = p.getBoundingClientRect(), C = c.getBoundingClientRect()
        const px = P.left + P.width / 2 - S.left, py = P.top + P.height / 2 - S.top, left = c.closest('.col')!.classList.contains('l')
        const cx = (left ? C.right : C.left) - S.left, cy = C.top + C.height / 2 - S.top, mx = (px + cx) / 2
        o += `<path d="M${cx} ${cy} C ${mx} ${cy}, ${mx} ${py}, ${px} ${py}" fill="none" stroke="#b9876f" stroke-width="1.25"/><circle cx="${cx}" cy="${cy}" r="3" fill="#b9876f"/>`
      })
      W.innerHTML = o
    }
    const ro = new ResizeObserver(draw); ro.observe(S0); document.fonts?.ready.then(draw); draw()
    return () => ro.disconnect()
  }, [])
  return (
    <div className="dg" ref={st}>
      <svg className="wires" ref={w} aria-hidden="true" />
      <div className="col l">
        <div className="card" data-pin="p1" style={{ ['--f' as string]: '#fbd9d6', ['--c2' as string]: '#a8321b' }}><span className="t">Restricted</span><b>DHHB</b><div className="v">1 Jan 2027</div></div>
        <div className="card" data-pin="p2" style={{ ['--f' as string]: '#fdefc4', ['--c2' as string]: '#80540c' }}><span className="t">Likely</span><b>Octocrylene</b><div className="v">78%<small>by end 2029</small></div></div>
      </div>
      <div className="shot">
        <svg viewBox="0 0 250 338" preserveAspectRatio="xMidYMid slice" aria-label="Sunscreen bottle">
          <rect width="250" height="338" fill="#ffd2bb" /><ellipse cx="125" cy="306" rx="78" ry="11" fill="#f0b499" />
          <rect x="97" y="22" width="56" height="40" rx="8" fill="#3a2419" /><rect x="106" y="59" width="38" height="14" fill="#5a3d30" />
          <rect x="62" y="70" width="126" height="238" rx="32" fill="#fffaf6" /><rect x="68" y="82" width="18" height="214" rx="9" fill="#fff" />
          <text x="125" y="100" textAnchor="middle" fontFamily="Fraunces,serif" fontWeight="600" fontSize="16" fill="#3a2419">SPF 50</text>
          <rect x="80" y="112" width="90" height="164" rx="10" fill="#fff3e6" />
          <g fill="#dcc6b9">{[[126, 64], [138, 70], [150, 52], [162, 66], [174, 46], [186, 68], [198, 56], [210, 64], [222, 42], [234, 66], [246, 50], [258, 60]].map(([y, wd]) => <rect key={y} x="92" y={y} width={wd} height="4" rx="2" />)}</g>
          <rect id="p1" x="82" y="134" width="8" height="8" rx="2" transform="rotate(45 86 138)" fill="#e8553a" />
          <rect id="p2" x="82" y="182" width="8" height="8" rx="2" transform="rotate(45 86 186)" fill="#f2b045" />
          <rect id="p3" x="160" y="158" width="8" height="8" rx="2" transform="rotate(45 164 162)" fill="#f2b045" />
          <rect id="p4" x="160" y="230" width="8" height="8" rx="2" transform="rotate(45 164 234)" fill="#a9cfa0" />
        </svg>
      </div>
      <div className="col r">
        <div className="card" data-pin="p3" style={{ ['--f' as string]: '#fdefc4', ['--c2' as string]: '#80540c' }}><span className="t">Likely</span><b>Aminomethyl Propanol</b><div className="v">70%<small>by mid 2029</small></div></div>
        <div className="card" data-pin="p4" style={{ ['--f' as string]: '#dcebd5', ['--c2' as string]: '#3e6536' }}><span className="t">Clear</span><b>Everything else</b><div className="v">No action</div></div>
      </div>
    </div>
  )
}

/* ---------- loading ---------- */
function Loading({ job, done: finished }: { job: Job; done?: boolean }) {
  const [t, setT] = useState(0)
  useEffect(() => { const s = performance.now(); const id = setInterval(() => setT(performance.now() - s), 100); return () => clearInterval(id) }, [])
  const steps = [
    ...(job.kind === 'image' ? [['Reading the label photo', 9000]] as [string, number][] : []),
    ['Matching INCI names to substances', 600] as [string, number],
    ['Checking EU annexes and pending acts', 600] as [string, number],
    ['Timing each ban pipeline', 600] as [string, number],
    ...(job.llm ? [['Asking the AI panel to review each forecast', 24000]] as [string, number][] : []),
  ]
  const total = steps.reduce((a, s) => a + s[1], 0)
  const frac = finished ? 1 : Math.min(0.95, 1 - Math.exp(-t / (total * 0.6)))
  let acc = 0; const done = frac * total
  return (
    <header className="hero full"><div className="wrap">
      <Nav onNew={() => { }} />
      <div className="loadbox">
        <h2>Reading {job.label === 'Your formula' ? 'your formula' : job.label}</h2>
        <div className="bar"><i style={{ width: `${frac * 100}%` }} /></div>
        <ul className="steps">{steps.map(([s, d]) => { const a = acc; acc += d; const state = done >= acc ? 'ok' : done >= a ? 'now' : ''; return <li key={s} className={state}><span className="node" />{s}</li> })}</ul>
        <p className="mute">{(t / 1000).toFixed(0)} s{job.llm ? ' · the AI panel usually takes about 25 seconds' : ''}</p>
      </div>
    </div></header>
  )
}

/* ---------- report ---------- */
function Report({ r, label, onBuy }: { r: AnalyzeResult; label: string; onBuy: (p: 'report' | 'watch') => void }) {
  const groups = GROUPS.map(g => ({ ...g, items: r.ingredients.filter(i => groupOf(i) === g.key) }))
  const count = (k: GroupKey) => groups.find(g => g.key === k)!.items.length
  const tracked = r.ingredients.filter(i => i.tracked).length
  const goHome = () => { history.pushState('', '', location.pathname); dispatchEvent(new HashChangeEvent('hashchange')); scrollTo(0, 0) }
  return (
    <>
      <header className="hero"><div className="wrap">
        <Nav onNew={goHome} />
        <div className="rhead">
          <div>
            <span className="eyebrow">EU forecast · as of {fmtDate(r.as_of)}{r.llm_adjusted ? ' · reviewed by the AI panel' : ''}</span>
            <h1 className="rh1">{label}</h1>
            <p className="lede" style={{ maxWidth: '60ch' }}>{r.summary.headline.replace(/~?(\d{4})-(\d{2})/g, (_: string, y: string, m: string) => ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][+m - 1] + ' ' + y).replace(/\((\w{3} \d{4})\)/, 'in $1')}</p>
            <div className="pay">
              <button className="btn c" onClick={() => onBuy('report')}>Download full report — €49</button>
              <button className="btn o" onClick={() => onBuy('watch')}>Watch this product — €29/mo</button>
            </div>
          </div>
          <div className="tally">
            {([['law', 'Banned or restricted'], ['likely', 'Likely'], ['watch', 'Watch'], ['clear', 'Clear']] as [GroupKey, string][]).map(([k, t]) => {
              const g = GROUPS.find(x => x.key === k)!
              return <div key={k} className="card" style={{ ['--f' as string]: g.f, ['--c2' as string]: g.c2 }}><span className="t">{t}</span><div className="v">{count(k)}</div></div>
            })}
            <p className="mute small">{r.summary.n} ingredients read, {tracked} on our watchlist.</p>
          </div>
        </div>
      </div></header>

      <main className="wrap rbody">
        {r.ocr_text && <details className="ocr"><summary>Text we read from the label</summary><p>{r.ocr_text}</p></details>}
        {tracked === 0 && <div className="empty"><h2>Nothing on our watchlist</h2><p className="lede">None of these {r.summary.n} ingredients has an EU ban or restriction moving. Check the spelling matches the INCI names on the label if you expected a hit.</p></div>}
        {groups.filter(g => g.items.length).map(g => (
          <section key={g.key} className="grp">
            <div className="gh"><span className="gdot" style={{ background: g.dot }} /><h2>{g.title}</h2><span className="gn">{g.items.length}</span></div>
            <p className="mute">{g.note}</p>
            {g.key === 'unrec'
              ? <div className="unrec">{g.items.map((i, k) => <span key={k}>{i.input}</span>)}</div>
              : <div className="rcards">{g.items.map(i => <IngCard key={i.input + i.matched_id} i={i} g={g} />)}</div>}
          </section>
        ))}
        <div className="close upsell">
          <h2>Take this to your safety assessor</h2>
          <div className="pay">
            <button className="btn c" onClick={() => onBuy('report')}>Download full report — €49</button>
            <button className="btn o" onClick={() => onBuy('watch')}>Watch this product — €29/mo</button>
          </div>
        </div>
        <Footer />
      </main>
    </>
  )
}

function IngCard({ i, g }: { i: Ingredient; g: typeof GROUPS[number] }) {
  const [open, setOpen] = useState(false)
  const f = i.forecast
  const showName = i.name && i.name.toLowerCase() !== i.input.toLowerCase()
  let big: string, sub: string
  if (g.key === 'law') {
    if (f.expected_date && f.expected_date > (f.as_of ?? '')) { big = fmtDate(f.expected_date); sub = i.status_today === 'banned' ? 'banned · applies from' : 'applies' }
    else { big = 'Banned'; sub = 'in force now' }
  } else if (g.key === 'clear') { big = 'No action'; sub = i.status_today === 'restricted' ? 'restricted today, no new move' : 'allowed today' }
  else { big = pct(f.p_ban_36m); sub = 'chance of a ban within 36 months' }
  return (
    <article className="card rc" style={{ ['--f' as string]: g.f, ['--c2' as string]: g.c2 }}>
      <div className="rtop">
        <div><span className="t">{g.key === 'law' ? (i.status_today === 'banned' ? 'Banned' : i.status_today === 'restricted' ? 'Restricted' : 'Banned from ' + fmtDate(i.forecast.expected_date ?? '')) : g.title + (i.status_today === 'restricted' && g.key !== 'clear' ? ' · restricted today' : '')}</span><b>{i.input}</b>{showName && <span className="aka">{i.name}</span>}</div>
        <div className="v">{big}<small>{sub}</small></div>
      </div>
      {g.key === 'law' && f.expected_date && f.expected_date > (f.as_of ?? '') && (
        <p className="when"><b>Applies from {fmtDate(f.expected_date)}</b> · fixed by an adopted act</p>)}
      {(g.key === 'likely' || g.key === 'watch') && f.expected_date && (
        <p className="when"><b>Expected {fmtDate(f.expected_date)}</b>{f.interval_80 && <> · 80% range {fmtDate(f.interval_80[0])} to {fmtDate(f.interval_80[1])}</>}</p>)}
      <p className="why">{f.reason}</p>
      {f.next_signal && <p className="next"><span>Next signal</span>{f.next_signal}</p>}
      <button className="more" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Hide details' : `Details and ${i.evidence.length} sources`}</button>
      {open && (
        <div className="det">
          <div className="probs">{([['12 months', f.p_ban_12m], ['24 months', f.p_ban_24m], ['36 months', f.p_ban_36m]] as [string, number][]).map(([l, p]) =>
            <div key={l}><span>{l}</span><b>{pct(p)}</b><i><em style={{ width: `${Math.round(p * 100)}%`, background: g.dot }} /></i></div>)}</div>
          {i.hazard_class && <p className="mute small">Concern: {i.hazard_class}</p>}
          <Timeline ev={i.evidence} today={f.as_of} />
        </div>
      )}
    </article>
  )
}

function Timeline({ ev, today }: { ev: Evidence[]; today?: string }) {
  const t = today || new Date().toISOString().slice(0, 10)
  const rows = [...ev].sort((a, b) => (a.date || '9999').localeCompare(b.date || '9999'))
  const out: (Evidence | 'today')[] = []
  let placed = false
  for (const e of rows) { if (!placed && (e.date || '9999') > t) { out.push('today'); placed = true } out.push(e) }
  if (!placed) out.push('today')
  return (
    <ol className="tl">
      {out.map((e, k) => e === 'today'
        ? <li key="today" className="today"><span className="node" /><div><b>Today</b><span className="d">{fmtDate(t)}</span></div></li>
        : <li key={k} className={e.status === 'occurred' ? 'past' : 'future'}>
          <span className="node" />
          <div>
            <b>{stageName(e.stage)}</b><span className="d">{fmtDate(e.date)}{e.status && e.status !== 'occurred' ? ` · ${e.status}` : ''}</span>
            {e.detail && <p>{e.detail}</p>}
            {e.quote && <blockquote>“{e.quote}”</blockquote>}
            {e.source_url && <a href={e.source_url} target="_blank" rel="noreferrer" className="src">{host(e.source_url)}{e.verified === true && <span className="ver" title="Quote verified on the source page">verified</span>}</a>}
          </div>
        </li>)}
    </ol>
  )
}

/* ---------- checkout ---------- */
function CheckoutModal({ c, onClose }: { c: { product: 'report' | 'watch'; res?: CheckoutResult; err?: string }; onClose: () => void }) {
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); addEventListener('keydown', k); return () => removeEventListener('keydown', k) }, [onClose])
  const what = c.product === 'report' ? { t: 'Full report', p: '€49', u: 'one product' } : { t: 'Watch this product', p: '€29', u: 'per month' }
  return (
    <div className="modal" onClick={onClose}>
      <div className="mbox" role="dialog" aria-modal="true" onClick={e => e.stopPropagation()}>
        <span className="tagr">Checkout via CREEM</span>
        <h2>{what.t}</h2>
        <div className="plan-a">{what.p}<small>{what.u}</small></div>
        {!c.res && !c.err && <p className="mute">Opening secure checkout…</p>}
        {c.res && <p className="mute">Secure payment by CREEM opens here. Checkout is being connected for the demo, so no card is charged yet.</p>}
        {c.err && <p className="mute">Checkout is unavailable right now: {c.err}</p>}
        <button className="btn" onClick={onClose}>Back to the report</button>
      </div>
    </div>
  )
}
