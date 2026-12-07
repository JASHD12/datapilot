import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { type DaysOut, type LateOut, type OrderInput, predictDays, predictLate, waitUntilReady } from '../api'
import { useTitle } from '../lang'
import { site } from '../site'

type Status = 'idle' | 'checking' | 'online' | 'offline'
const CATEGORIES = ['home', 'electronics', 'fashion', 'sports', 'books']
const initial = { order_value: '120', freight_value: '15.5', distance_km: '900', promised_days: '4', items_count: '2', category: 'home' }

const num = (value: string): number | null => (value.trim() === '' || Number.isNaN(Number(value)) ? null : Number(value))

export default function Playground() {
  const { t } = useTranslation()
  useTitle(t('pg.title'))
  const [base, setBase] = useState(site.apiUrl || 'http://127.0.0.1:8000')
  const [status, setStatus] = useState<Status>('idle')
  const [form, setForm] = useState(initial)
  const [late, setLate] = useState<LateOut | null>(null)
  const [days, setDays] = useState<DaysOut | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const check = async () => {
    setStatus('checking')
    setStatus((await waitUntilReady(base)) ? 'online' : 'offline')
  }

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    const order: OrderInput = {
      order_value: num(form.order_value),
      freight_value: num(form.freight_value),
      distance_km: num(form.distance_km),
      promised_days: num(form.promised_days),
      items_count: num(form.items_count),
      category: form.category || null,
    }
    try {
      const [a, b] = await Promise.all([predictLate(base, order), predictDays(base, order)])
      setLate(a)
      setDays(b)
      setStatus('online')
    } catch (e) {
      setError(e instanceof TypeError || (e instanceof DOMException && e.name === 'AbortError') ? `${t('pg.status.offline')}. ${t('pg.offlineHelp')}` : e instanceof Error ? e.message : String(e))
      setLate(null)
      setDays(null)
    } finally {
      setBusy(false)
    }
  }

  const field = (key: keyof typeof form, type: 'number' | 'select') => (
    <label key={key}>
      <span>{t(`pg.form.${key}`)}</span>
      {type === 'select' ? (
        <select value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })}>
          {CATEGORIES.map((c) => <option key={c}>{c}</option>)}
        </select>
      ) : (
        <input type="number" inputMode="decimal" min="0" step="any" value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
      )}
    </label>
  )

  return (
    <section className="wrap prose">
      <h1>{t('pg.title')}</h1>
      <p className="lead">{t('pg.lead')}</p>

      <div className="panel">
        <label className="api-row">
          <span>{t('pg.apiUrl')}</span>
          <input type="url" value={base} onChange={(e) => { setBase(e.target.value); setStatus('idle') }} />
        </label>
        <div className="api-actions">
          <button type="button" className="btn" onClick={check} disabled={status === 'checking'}>{t('pg.check')}</button>
          <span className={`status ${status}`} role="status">{t(`pg.status.${status}`)}</span>
        </div>
        {status === 'offline' && <p className="muted">{t('pg.offlineHelp')}</p>}
      </div>

      <form className="panel form" onSubmit={submit}>
        {field('order_value', 'number')}
        {field('freight_value', 'number')}
        {field('distance_km', 'number')}
        {field('promised_days', 'number')}
        {field('items_count', 'number')}
        {field('category', 'select')}
        <button className="btn primary" type="submit" disabled={busy}>{t('pg.predict')}</button>
      </form>

      {error && <p className="error" role="alert">{error}</p>}

      {late && days && (
        <div className="results" aria-live="polite">
          <div className="result-cards">
            <div className={`result risk-${late.risk_band}`}>
              <small>{t('pg.risk')}</small>
              <strong>{(late.late_probability * 100).toFixed(1)}%</strong>
              <span>{late.risk_band}</span>
            </div>
            <div className="result">
              <small>{t('pg.days')}</small>
              <strong>{days.predicted_days.toFixed(1)}</strong>
            </div>
          </div>
          {late.model.synthetic && <p className="notice">{t('pg.synthetic')} · v{late.model.bundle_version}</p>}
          <h2>{t('pg.reasons')}</h2>
          <ul className="reasons">
            {late.reasons.map((r) => (
              <li key={r.feature}><code>{r.feature}</code> {t(`pg.${r.direction}`)} <small>({r.contribution > 0 ? '+' : ''}{r.contribution})</small></li>
            ))}
          </ul>
        </div>
      )}

      <p className="muted">{t('pg.workbench')} <a href={site.liveWorkbench}>{t('nav.workbench')} →</a></p>
    </section>
  )
}
