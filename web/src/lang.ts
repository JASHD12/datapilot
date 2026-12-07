import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import type { L, Lang } from './content'

export function useLang(): Lang {
  const { i18n } = useTranslation()
  return i18n.language.startsWith('de') ? 'de' : 'en'
}

export function useL() {
  const lang = useLang()
  return <T,>(value: L<T>): T => value[lang]
}

export function useTitle(title: string) {
  useEffect(() => {
    document.title = `${title} · Jashdeep Singh`
  }, [title])
}
