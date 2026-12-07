import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { kpis, skills, studies } from '../content'
import { useL, useTitle } from '../lang'
import { site } from '../site'

export default function Home() {
  const { t } = useTranslation()
  const l = useL()
  useTitle('AI / ML / Data Science')
  return (
    <>
      <section className="hero">
        <div className="wrap">
          <p className="eyebrow">{t('hero.eyebrow')}</p>
          <h1>{t('hero.title')}</h1>
          <p className="lead">{t('hero.lead')}</p>
          <p className="badge">
            <span className="dot" aria-hidden="true" />
            {site.availableFrom ? t('hero.available', { date: site.availableFrom }) : t('hero.seeking')}
          </p>
          <div className="cta">
            <a className="btn primary" href="#projects">{t('hero.cta1')}</a>
            <Link className="btn" to="/playground">{t('hero.cta2')}</Link>
            <a className="btn ghost" href={site.github} rel="noopener">GitHub ↗</a>
            {site.cvUrl && <a className="btn ghost" href={site.cvUrl}>CV (PDF)</a>}
          </div>
        </div>
      </section>

      <section className="wrap section" aria-labelledby="kpi-h">
        <h2 id="kpi-h">{t('kpi.title')}</h2>
        <p className="muted">{t('kpi.note')}</p>
        <div className="kpis">
          {kpis.map((k) => (
            <Link key={k.studySlug} to={`/projects/${k.studySlug}`} className="kpi">
              <strong>{k.value}</strong>
              <span>{l(k.label)}</span>
              <em>{t('kpi.more')} →</em>
            </Link>
          ))}
        </div>
      </section>

      <section id="projects" className="wrap section" aria-labelledby="built-h">
        <h2 id="built-h">{t('built.title')}</h2>
        <div className="cards">
          {studies.map((s) => (
            <article key={s.slug} className="card">
              <h3>{l(s.title)}</h3>
              <p>{l(s.tagline)}</p>
              <p className="tags">{s.stack.slice(0, 4).map((x) => <span key={x}>{x}</span>)}</p>
              <Link to={`/projects/${s.slug}`} className="more">{t('built.read')}</Link>
            </article>
          ))}
        </div>
      </section>

      <section className="wrap section" aria-labelledby="stack-h">
        <h2 id="stack-h">{t('stack')}</h2>
        <div className="skills">
          {skills.map((g) => (
            <div key={g.group}>
              <h3>{g.group}</h3>
              <p className="tags">{g.items.map((x) => <span key={x}>{x}</span>)}</p>
            </div>
          ))}
        </div>
      </section>
    </>
  )
}
