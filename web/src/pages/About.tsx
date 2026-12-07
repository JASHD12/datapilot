import { useTranslation } from 'react-i18next'
import { skills } from '../content'
import { useTitle } from '../lang'
import { site } from '../site'

export default function About() {
  const { t } = useTranslation()
  useTitle(t('about.title'))
  return (
    <section className="wrap prose">
      <h1>{t('about.title')}</h1>
      <p className="lead">{t('about.body')}</p>
      <h2>{t('about.skills')}</h2>
      {skills.map((g) => (
        <p key={g.group}><strong>{g.group}:</strong> {g.items.join(' · ')}</p>
      ))}
      <h2>{t('about.languages')}</h2>
      <p className="placeholder">{t('about.langValue')}</p>
      <h2>{t('about.contact')}</h2>
      <ul>
        <li><a href={site.github} rel="noopener">GitHub ↗</a></li>
        {site.linkedin && <li><a href={site.linkedin} rel="noopener">LinkedIn ↗</a></li>}
        {site.email && <li><a href={`mailto:${site.email}`}>{site.email}</a></li>}
      </ul>
    </section>
  )
}
