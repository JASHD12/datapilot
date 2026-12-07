import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { useTitle } from '../lang'

export default function NotFound() {
  const { t } = useTranslation()
  useTitle('404')
  return (
    <section className="wrap prose">
      <h1>{t('notFound.title')}</h1>
      <p><Link to="/">{t('notFound.back')}</Link></p>
    </section>
  )
}
