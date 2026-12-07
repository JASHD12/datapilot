import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { site } from '../site'

export default function Layout() {
  const { t, i18n } = useTranslation()
  const { pathname } = useLocation()
  const lang = i18n.language.startsWith('de') ? 'de' : 'en'

  useEffect(() => {
    document.documentElement.lang = lang
  }, [lang])
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [pathname])

  const switchTo = (next: 'en' | 'de') => {
    void i18n.changeLanguage(next)
    try {
      localStorage.setItem('lang', next)
    } catch {
      /* storage unavailable */
    }
  }

  return (
    <>
      <a className="skip" href="#main">{t('skip')}</a>
      <header className="nav">
        <div className="wrap nav-inner">
          <Link to="/" className="brand" aria-label="DataPilot home">
            <svg viewBox="0 0 32 32" width="26" height="26" aria-hidden="true"><rect width="32" height="32" rx="8" fill="currentColor" opacity=".14" /><path d="M6 22 12 14 18 17 26 7" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" /></svg>
            <span>DataPilot</span>
          </Link>
          <nav aria-label="Primary" className="links">
            <NavLink to="/" end>{t('nav.home')}</NavLink>
            <NavLink to="/playground">{t('nav.playground')}</NavLink>
            <NavLink to="/about">{t('nav.about')}</NavLink>
            <a href={site.liveWorkbench}>{t('nav.workbench')}</a>
          </nav>
          <div className="lang" role="group" aria-label="Language">
            <button type="button" aria-pressed={lang === 'en'} onClick={() => switchTo('en')}>EN</button>
            <button type="button" aria-pressed={lang === 'de'} onClick={() => switchTo('de')}>DE</button>
          </div>
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        <Outlet />
      </main>
      <footer className="footer">
        <div className="wrap footer-inner">
          <span>© Jashdeep Singh · {t('footer.built')}</span>
          <span className="footer-links">
            <a href={site.github} rel="noopener">{t('footer.source')}</a>
            <Link to="/impressum">Impressum</Link>
            <Link to="/datenschutz">Datenschutz</Link>
          </span>
        </div>
      </footer>
    </>
  )
}
