export type Risk = 'none' | 'watch' | 'likely' | 'imminent'
export interface Evidence { stage?: string; date?: string | null; status?: string; detail?: string; source_url?: string | null; quote?: string | null; verified?: boolean | null }
export interface Forecast {
  risk: Risk; stage: string | null; stage_date?: string | null
  p_ban_12m: number; p_ban_24m: number; p_ban_36m: number
  expected_date: string | null; interval_80: [string, string] | null
  reason: string; next_signal: string | null; method?: string; llm?: unknown; in_force?: boolean; as_of?: string
}
export interface Ingredient {
  input: string; matched_id: string | null; name: string | null; tracked: boolean
  status_today: string; status_note?: string; hazard_class?: string; cosmetic_uses?: string
  forecast: Forecast; evidence: Evidence[]
}
export interface Summary { n: number; banned: number; restricted: number; at_risk: number; watch?: number; untracked?: number; headline: string }
export interface AnalyzeResult { as_of: string; llm_adjusted?: boolean; ingredients: Ingredient[]; summary: Summary; ocr_text?: string }

export class ApiError extends Error { kind: 'down' | 'http'; constructor(kind: 'down' | 'http', msg: string) { super(msg); this.kind = kind } }

async function call<T>(url: string, init: RequestInit): Promise<T> {
  let r: Response
  try { r = await fetch(url, init) } catch { throw new ApiError('down', "We can't reach the forecasting service right now. Check that it is running and try again.") }
  if (!r.ok) {
    let msg = `The service answered ${r.status}.`
    try { const j = await r.json(); if (j?.detail) msg = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail) } catch { /* not json */ }
    if (r.status === 502 || r.status === 503 || r.status === 504) throw new ApiError('down', "The forecasting service isn't answering. Try again in a moment.")
    throw new ApiError('http', msg)
  }
  return r.json() as Promise<T>
}

export function analyzeText(inci_text: string, llm: boolean) {
  return call<AnalyzeResult>('/api/analyze', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ inci_text, markets: ['EU'], llm }) })
}

export function analyzeImage(file: File, llm: boolean) {
  const fd = new FormData(); fd.append('image', file); fd.append('llm', String(llm))
  return call<AnalyzeResult>('/api/analyze-image', { method: 'POST', body: fd })
}

export interface CheckoutResult { status: string; product: string; checkout_url: string | null; message?: string }
/** Single place where payments are started. CREEM gets wired behind /api/checkout. */
export function startCheckout(product: 'report' | 'watch', report_id?: string) {
  return call<CheckoutResult>('/api/checkout', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ product, report_id }) })
}
