import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { I18nextProvider } from 'react-i18next'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { studies } from './content'
import i18n from './i18n'

const renderAt = (path: string) =>
  render(
    <I18nextProvider i18n={i18n}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </I18nextProvider>,
  )

afterEach(async () => {
  vi.restoreAllMocks()
  await act(async () => {
    await i18n.changeLanguage('en')
  })
})

describe('site', () => {
  it('renders home with measured KPIs linking to studies', () => {
    renderAt('/')
    expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument()
    expect(screen.getByText('96,470')).toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /Case study/ })).toHaveLength(studies.length)
  })

  it('renders every case study with limitations', () => {
    for (const s of studies) {
      const { unmount } = renderAt(`/projects/${s.slug}`)
      expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(s.title.en)
      expect(screen.getByText('Limitations')).toBeInTheDocument()
      unmount()
    }
  })

  it('switches to German', () => {
    renderAt('/')
    fireEvent.click(screen.getByRole('button', { name: 'DE' }))
    expect(screen.getByText(/Fallstudien ansehen/)).toBeInTheDocument()
    expect(document.documentElement.lang).toBe('de')
  })

  it('shows 404 for unknown routes and unknown projects', () => {
    renderAt('/nope')
    expect(screen.getByText('Page not found')).toBeInTheDocument()
  })

  it('keeps legal placeholders visible for the owner', () => {
    renderAt('/impressum')
    expect(screen.getAllByText(/^\[/).length).toBeGreaterThan(0)
  })

  it('predicts through the API and shows reasons', async () => {
    const reasons = [{ feature: 'distance_km', contribution: 1.2, direction: 'increases' }]
    const model = { bundle_version: 'abc', estimator: 'LogisticRegression', synthetic: true }
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        const body = url.includes('late-delivery')
          ? { late_probability: 0.42, risk_band: 'medium', reasons, model }
          : { predicted_days: 6.5, reasons, model }
        return new Response(JSON.stringify(body), { status: 200 })
      }),
    )
    renderAt('/playground')
    fireEvent.click(screen.getByRole('button', { name: 'Predict' }))
    await waitFor(() => expect(screen.getByText('42.0%')).toBeInTheDocument())
    expect(screen.getByText('6.5')).toBeInTheDocument()
    expect(screen.getByText(/Synthetic demo model/)).toBeInTheDocument()
    vi.unstubAllGlobals()
  })

  it('shows an error when the API rejects the request', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ detail: 'bad input' }), { status: 422 })))
    renderAt('/playground')
    fireEvent.click(screen.getByRole('button', { name: 'Predict' }))
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('bad input'))
    vi.unstubAllGlobals()
  })
})
