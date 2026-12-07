import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'
import BarChart from '../components/BarChart'
import { studies } from '../content'
import { useL, useTitle } from '../lang'
import NotFound from './NotFound'

export default function Project() {
  const { slug } = useParams()
  const { t } = useTranslation()
  const l = useL()
  const index = studies.findIndex((s) => s.slug === slug)
  const study = studies[index]
  useTitle(study ? l(study.title) : 'Not found')
  if (!study) return <NotFound />
  const next = studies[(index + 1) % studies.length]
  return (
    <article className="wrap prose">
      <Link to="/" className="back">{t('cs.back')}</Link>
      <h1>{l(study.title)}</h1>
      <p className="lead">{l(study.tagline)}</p>

      <h2>{t('cs.problem')}</h2>
      <p>{l(study.problem)}</p>

      <h2>{t('cs.approach')}</h2>
      <ul>{l(study.approach).map((x) => <li key={x}>{x}</li>)}</ul>

      <h2>{t('cs.results')}</h2>
      {study.metrics.length > 0 && (
        <BarChart metrics={study.metrics} title={`${l(study.resultsTitle)}`} unit={l(study.chartUnit)} />
      )}
      <p className="takeaway">{l(study.takeaway)}</p>

      <details className="limits" open>
        <summary>{t('cs.limitations')}</summary>
        <ul>{l(study.limitations).map((x) => <li key={x}>{x}</li>)}</ul>
      </details>

      <h2>{t('cs.sources')}</h2>
      <p className="tags">{study.stack.map((x) => <span key={x}>{x}</span>)}</p>
      <ul>{study.docs.map((d) => <li key={d.href}><a href={d.href} rel="noopener">{d.label} ↗</a></li>)}</ul>

      <p className="next"><Link to={`/projects/${next.slug}`}>{t('cs.next')}: {l(next.title)} →</Link></p>
    </article>
  )
}
