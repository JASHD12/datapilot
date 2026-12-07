import { useTranslation } from 'react-i18next'
import { useTitle } from '../lang'

function Todo({ children }: { children: string }) {
  return <mark className="placeholder">[{children}]</mark>
}

export function Impressum() {
  const { t } = useTranslation()
  useTitle('Impressum')
  return (
    <section className="wrap prose">
      <h1>{t('legal.impressum')}</h1>
      <p className="notice">{t('legal.todo')}</p>
      <h2>Angaben gemäß § 5 DDG</h2>
      <p>Jashdeep Singh<br /><Todo>Straße und Hausnummer</Todo><br /><Todo>PLZ Ort</Todo></p>
      <h2>Kontakt</h2>
      <p>E-Mail: <Todo>E-Mail-Adresse</Todo></p>
      <h2>Haftung für Inhalte und Links</h2>
      <p>Dies ist eine private, nicht kommerzielle Portfolio-Seite. Trotz sorgfältiger Prüfung übernehme ich keine Haftung für die Inhalte externer Links; für den Inhalt der verlinkten Seiten sind ausschließlich deren Betreiber verantwortlich.</p>
    </section>
  )
}

export function Datenschutz() {
  const { t } = useTranslation()
  useTitle('Datenschutz')
  return (
    <section className="wrap prose">
      <h1>{t('legal.privacy')}</h1>
      <p className="notice">{t('legal.todo')}</p>
      <h2>Verantwortlicher</h2>
      <p>Jashdeep Singh, <Todo>Anschrift und E-Mail wie im Impressum</Todo></p>
      <h2>Hosting</h2>
      <p>Diese Website wird über Cloudflare Pages ausgeliefert. Dabei verarbeitet der Hosting-Anbieter technisch notwendige Verbindungsdaten (z. B. IP-Adresse, Zeitpunkt, angeforderte Seite) in Server-Logfiles. <Todo>Auftragsverarbeitung/Angaben zum Anbieter prüfen und ergänzen</Todo></p>
      <h2>Schriften, Cookies und Tracking</h2>
      <p>Alle Schriften werden von dieser Website selbst ausgeliefert; es werden keine Daten an Google Fonts übertragen. Die Seite setzt keine Cookies und nutzt keine Analyse- oder Werbedienste. Die Spracheinstellung wird nur lokal in Ihrem Browser gespeichert (localStorage).</p>
      <h2>Playground und Workbench</h2>
      <p>Wenn Sie im Playground Werte eingeben, werden diese an die dort angegebene API-Adresse gesendet und zur Berechnung der Vorhersage sowie als anonyme Merkmalsstatistik (ohne Personenbezug) verarbeitet. Die optionale LLM-Demo der Workbench sendet Ihre Frage an Cloudflare Workers AI. Geben Sie keine personenbezogenen Daten ein.</p>
      <h2>Ihre Rechte</h2>
      <p>Sie haben das Recht auf Auskunft, Berichtigung, Löschung, Einschränkung der Verarbeitung, Datenübertragbarkeit und Widerspruch sowie auf Beschwerde bei einer Datenschutzaufsichtsbehörde.</p>
    </section>
  )
}
