export interface Reason { feature: string; contribution: number; direction: 'increases' | 'decreases' }
export interface ModelRef { bundle_version: string; estimator: string; synthetic: boolean }
export interface LateOut { late_probability: number; risk_band: 'low' | 'medium' | 'high'; reasons: Reason[]; model: ModelRef }
export interface DaysOut { predicted_days: number; reasons: Reason[]; model: ModelRef }
export interface OrderInput {
  order_value: number | null
  freight_value: number | null
  distance_km: number | null
  promised_days: number | null
  items_count: number | null
  category: string | null
}

async function request<T>(base: string, path: string, init?: RequestInit, timeoutMs = 20_000): Promise<T> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetch(`${base.replace(/\/+$/, '')}${path}`, { ...init, signal: controller.signal })
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}))
      throw new Error(typeof detail?.detail === 'string' ? detail.detail : `HTTP ${response.status}`)
    }
    return (await response.json()) as T
  } finally {
    clearTimeout(timer)
  }
}

/** Free hosts may need up to a minute to wake; retry readiness for that long. */
export async function waitUntilReady(base: string, attempts = 6): Promise<boolean> {
  for (let i = 0; i < attempts; i++) {
    try {
      await request(base, '/ready', undefined, 10_000)
      return true
    } catch {
      await new Promise((resolve) => setTimeout(resolve, 2_000 * (i + 1)))
    }
  }
  return false
}

const post = (body: OrderInput) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const predictLate = (base: string, order: OrderInput) => request<LateOut>(base, '/v1/predict/late-delivery', post(order))
export const predictDays = (base: string, order: OrderInput) => request<DaysOut>(base, '/v1/predict/delivery-days', post(order))
