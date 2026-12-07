import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

const en = {
  nav: { home: 'Home', playground: 'Playground', about: 'About', workbench: 'Full workbench', projects: 'Projects' },
  skip: 'Skip to content',
  hero: {
    eyebrow: 'AI / ML / Data Science · Germany',
    title: 'I build machine-learning systems that show their evidence — including when they fail.',
    lead: 'DataPilot is my end-to-end project: evaluated models on real Olist data, multilingual retrieval, grounded LLM answers and a model-serving API with monitoring. Every number on this site comes from a recorded experiment.',
    cta1: 'See the case studies',
    cta2: 'Try the API',
    available: 'Looking for a Werkstudent role · available from {{date}}',
    seeking: 'Looking for a Werkstudent role in AI / ML / Data Science',
  },
  kpi: { title: 'Measured results', note: 'Real data, fixed protocols, limitations stated on each page.', more: 'Read the study' },
  built: { title: 'What I built', read: 'Case study →' },
  stack: 'Tech stack',
  cs: { problem: 'Problem', approach: 'Approach', results: 'Results', limitations: 'Limitations', sources: 'Sources', back: '← All projects', next: 'Next case study', lower: 'lower is better', higher: 'higher is better' },
  pg: {
    title: 'Playground',
    lead: 'Call the serving API live. The default model is trained on synthetic data, so scores illustrate the interface, not real delivery risk.',
    apiUrl: 'API base URL',
    check: 'Check API',
    status: { idle: 'Not checked', checking: 'Contacting API… free hosts can take up to a minute to wake', online: 'API online', offline: 'API unreachable' },
    offlineHelp: 'Start it locally with: datapilot serve-api --host 127.0.0.1 --port 8000, then use http://127.0.0.1:8000.',
    synthetic: 'Synthetic demo model',
    form: { order_value: 'Order value (BRL)', freight_value: 'Freight (BRL)', distance_km: 'Distance (km)', promised_days: 'Promised days', items_count: 'Items', category: 'Category' },
    predict: 'Predict',
    risk: 'Late-delivery risk', days: 'Predicted delivery days', reasons: 'Top reasons (linear contributions)', increases: 'increases', decreases: 'decreases',
    workbench: 'Looking for browser model training, semantic search and the grounded LLM demo? They live in the full workbench.',
  },
  about: {
    title: 'About',
    body: 'I am a student focused on AI, machine learning and data science, looking for a Werkstudent position in Germany. I like work where results can be checked: fixed protocols, honest baselines and published failures.',
    skills: 'Skills', languages: 'Languages', langValue: 'Fill in your language levels (e.g. German B2, English C1).', contact: 'Contact',
  },
  legal: { impressum: 'Legal notice (Impressum)', privacy: 'Privacy policy (Datenschutz)', todo: 'Owner action required: replace the highlighted placeholders before publishing.' },
  footer: { source: 'Source code', legal: 'Legal', built: 'Built with React, Vite and TypeScript. Fonts are self-hosted.' },
  notFound: { title: 'Page not found', back: 'Back to home' },
}

const de: typeof en = {
  nav: { home: 'Start', playground: 'Playground', about: 'Über mich', workbench: 'Gesamte Workbench', projects: 'Projekte' },
  skip: 'Zum Inhalt springen',
  hero: {
    eyebrow: 'KI / ML / Data Science · Deutschland',
    title: 'Ich baue Machine-Learning-Systeme, die ihre Belege zeigen — auch wenn sie scheitern.',
    lead: 'DataPilot ist mein End-to-End-Projekt: evaluierte Modelle auf realen Olist-Daten, mehrsprachiges Retrieval, fundierte LLM-Antworten und eine Model-Serving-API mit Monitoring. Jede Zahl auf dieser Seite stammt aus einem dokumentierten Experiment.',
    cta1: 'Fallstudien ansehen',
    cta2: 'API ausprobieren',
    available: 'Auf der Suche nach einer Werkstudentenstelle · verfügbar ab {{date}}',
    seeking: 'Auf der Suche nach einer Werkstudentenstelle in KI / ML / Data Science',
  },
  kpi: { title: 'Gemessene Ergebnisse', note: 'Reale Daten, feste Protokolle, Einschränkungen auf jeder Seite.', more: 'Zur Studie' },
  built: { title: 'Was ich gebaut habe', read: 'Fallstudie →' },
  stack: 'Technologien',
  cs: { problem: 'Problem', approach: 'Vorgehen', results: 'Ergebnisse', limitations: 'Einschränkungen', sources: 'Quellen', back: '← Alle Projekte', next: 'Nächste Fallstudie', lower: 'niedriger ist besser', higher: 'höher ist besser' },
  pg: {
    title: 'Playground',
    lead: 'Rufe die Serving-API live auf. Das Standardmodell ist auf synthetischen Daten trainiert; die Werte zeigen die Schnittstelle, nicht reales Lieferrisiko.',
    apiUrl: 'API-Basis-URL',
    check: 'API prüfen',
    status: { idle: 'Nicht geprüft', checking: 'Kontaktiere API… kostenlose Hosts brauchen bis zu einer Minute zum Aufwachen', online: 'API online', offline: 'API nicht erreichbar' },
    offlineHelp: 'Lokal starten mit: datapilot serve-api --host 127.0.0.1 --port 8000, dann http://127.0.0.1:8000 verwenden.',
    synthetic: 'Synthetisches Demo-Modell',
    form: { order_value: 'Bestellwert (BRL)', freight_value: 'Fracht (BRL)', distance_km: 'Entfernung (km)', promised_days: 'Zugesagte Tage', items_count: 'Artikel', category: 'Kategorie' },
    predict: 'Vorhersage',
    risk: 'Risiko für Lieferverzug', days: 'Vorhergesagte Lieferdauer (Tage)', reasons: 'Wichtigste Gründe (lineare Beiträge)', increases: 'erhöht', decreases: 'senkt',
    workbench: 'Du suchst Modelltraining im Browser, semantische Suche und die fundierte LLM-Demo? Sie sind in der gesamten Workbench.',
  },
  about: {
    title: 'Über mich',
    body: 'Ich bin Student mit Schwerpunkt KI, Machine Learning und Data Science und suche eine Werkstudentenstelle in Deutschland. Mir gefällt Arbeit, deren Ergebnisse überprüfbar sind: feste Protokolle, ehrliche Baselines und veröffentlichte Fehlschläge.',
    skills: 'Fähigkeiten', languages: 'Sprachen', langValue: 'Sprachniveaus ergänzen (z. B. Deutsch B2, Englisch C1).', contact: 'Kontakt',
  },
  legal: { impressum: 'Impressum', privacy: 'Datenschutzerklärung', todo: 'Aktion des Inhabers nötig: Hervorgehobene Platzhalter vor der Veröffentlichung ersetzen.' },
  footer: { source: 'Quellcode', legal: 'Rechtliches', built: 'Gebaut mit React, Vite und TypeScript. Schriften werden selbst gehostet.' },
  notFound: { title: 'Seite nicht gefunden', back: 'Zur Startseite' },
}

const saved = typeof localStorage !== 'undefined' ? localStorage.getItem('lang') : null
const browser = typeof navigator !== 'undefined' && navigator.language.toLowerCase().startsWith('de') ? 'de' : 'en'

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, de: { translation: de } },
  lng: saved === 'de' || saved === 'en' ? saved : browser,
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
})

export default i18n
