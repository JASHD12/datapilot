export type Lang = 'en' | 'de'
export type L<T> = Record<Lang, T>

export interface Metric { label: string; value: number; display: string; highlight?: boolean }
export interface Study {
  slug: string
  title: L<string>
  tagline: L<string>
  problem: L<string>
  approach: L<string[]>
  resultsTitle: L<string>
  chartUnit: L<string>
  lowerIsBetter: boolean
  metrics: Metric[]
  takeaway: L<string>
  limitations: L<string[]>
  stack: string[]
  docs: { label: string; href: string }[]
}

const repo = 'https://github.com/JASHD12/datapilot/blob/main/docs/'

export const studies: Study[] = [
  {
    slug: 'delivery-prediction',
    title: { en: 'Late-delivery prediction on real marketplace data', de: 'Vorhersage von Lieferverzug auf realen Marktplatzdaten' },
    tagline: {
      en: 'A leakage-aware chronological benchmark that honestly shows simple baselines winning — and what to try next.',
      de: 'Ein leckagebewusster, zeitlich getrennter Benchmark, der ehrlich zeigt, dass einfache Baselines gewinnen — und was als Nächstes zu tun ist.',
    },
    problem: {
      en: 'Predict at order time whether an Olist order will arrive after its promised date, and how many days delivery will take. Outcome fields (delivery date, review score) must never leak into the inputs.',
      de: 'Bestimme zum Bestellzeitpunkt, ob eine Olist-Bestellung nach dem zugesagten Termin ankommt und wie viele Tage die Lieferung dauert. Ergebnisfelder (Lieferdatum, Bewertung) dürfen nie in die Eingaben gelangen.',
    },
    approach: {
      en: [
        '96,470 delivered orders from 99,441 raw orders; items aggregated before joining to avoid duplicated rows.',
        'Chronological split: 75,128 training rows, 19,294 later holdout rows; 2,048 training labels purged because they were not yet known at the cutoff.',
        'Preprocessing fitted on training rows only; models and hyperparameters fixed before looking at the holdout.',
        'Majority and median baselines reported next to logistic regression, ridge and random forest.',
      ],
      de: [
        '96.470 gelieferte Bestellungen aus 99.441 Rohbestellungen; Positionen vor dem Join aggregiert, um doppelte Zeilen zu vermeiden.',
        'Zeitliche Trennung: 75.128 Trainings- und 19.294 spätere Test-Zeilen; 2.048 Trainingslabels entfernt, weil sie zum Stichtag noch nicht bekannt waren.',
        'Vorverarbeitung nur auf Trainingszeilen gefittet; Modelle und Hyperparameter vor dem Blick auf den Holdout festgelegt.',
        'Majority- und Median-Baselines neben logistischer Regression, Ridge und Random Forest.',
      ],
    },
    resultsTitle: { en: 'Delivery-duration MAE on the later holdout (days, lower is better)', de: 'MAE der Lieferdauer auf dem späteren Holdout (Tage, niedriger ist besser)' },
    chartUnit: { en: 'days', de: 'Tage' },
    lowerIsBetter: true,
    metrics: [
      { label: 'Training-median baseline', value: 4.888, display: '4.888', highlight: true },
      { label: 'Random forest', value: 5.026, display: '5.026' },
      { label: 'Ridge regression', value: 5.094, display: '5.094' },
    ],
    takeaway: {
      en: 'The training-median baseline beats both learned regressors. For late-delivery classification logistic regression reaches ROC-AUC 0.686 (recall 0.871, precision 0.050), while the random forest scores 0.479, below chance. The result is a published failure that sets the agenda: richer order-time features, gradient boosting and a new frozen test period.',
      de: 'Die Median-Baseline schlägt beide gelernten Regressoren. Bei der Klassifikation erreicht die logistische Regression ROC-AUC 0,686 (Recall 0,871, Precision 0,050), der Random Forest nur 0,479 und liegt damit unter Zufall. Das veröffentlichte Scheitern bestimmt die Agenda: reichere Bestellzeit-Features, Gradient Boosting und ein neuer eingefrorener Testzeitraum.',
    },
    limitations: {
      en: ['Historical offline results; no business impact was measured.', 'Source timestamps are naive and no timezone is established.', 'Improved models are planned work, not results.'],
      de: ['Historische Offline-Ergebnisse; kein geschäftlicher Nutzen wurde gemessen.', 'Zeitstempel der Quelle sind ohne Zeitzone.', 'Verbesserte Modelle sind geplante Arbeit, keine Ergebnisse.'],
    },
    stack: ['Python', 'pandas', 'scikit-learn', 'chronological validation'],
    docs: [{ label: 'Benchmark report', href: `${repo}BENCHMARKS.md` }, { label: 'Data card', href: `${repo}DATA_CARD.md` }],
  },
  {
    slug: 'review-nlp',
    title: { en: 'Portuguese review classification under repeated wording', de: 'Klassifikation portugiesischer Rezensionen bei wiederholten Formulierungen' },
    tagline: {
      en: 'Validation-only model selection, per-class errors and a duplicate-text audit instead of a single headline score.',
      de: 'Modellauswahl nur auf Validierungsdaten, Fehler pro Klasse und ein Duplikat-Audit statt einer einzelnen Kennzahl.',
    },
    problem: {
      en: 'Classify Olist review comments into rating groups. Many reviews repeat the same wording, which can inflate scores if train and test share text.',
      de: 'Ordne Olist-Rezensionen Bewertungsgruppen zu. Viele Rezensionen wiederholen denselben Wortlaut, was Ergebnisse aufblähen kann, wenn Training und Test Texte teilen.',
    },
    approach: {
      en: [
        'Chronological train / validation / test partitions; two predeclared TF-IDF variants (word and character).',
        'Selection by validation macro-F1 only; the test period is not used to choose or tune.',
        'Robustness subset whose normalised wording never appeared during fitting or selection (6,548 reviews).',
        'Cluster-bootstrap confidence intervals that resample identical-text groups together.',
      ],
      de: [
        'Zeitlich getrennte Trainings-, Validierungs- und Testabschnitte; zwei vorab festgelegte TF-IDF-Varianten (Wort und Zeichen).',
        'Auswahl ausschließlich nach Validierungs-Makro-F1; der Testzeitraum wird weder zur Auswahl noch zum Tuning genutzt.',
        'Robustheits-Teilmenge, deren normalisierter Wortlaut beim Fitten und Auswählen nie vorkam (6.548 Rezensionen).',
        'Cluster-Bootstrap-Konfidenzintervalle, die identische Textgruppen gemeinsam ziehen.',
      ],
    },
    resultsTitle: { en: 'Macro-F1 on 8,085 final-period reviews (higher is better)', de: 'Makro-F1 auf 8.085 Rezensionen des Endzeitraums (höher ist besser)' },
    chartUnit: { en: 'macro-F1', de: 'Makro-F1' },
    lowerIsBetter: false,
    metrics: [
      { label: 'Selected: character TF-IDF + logistic regression', value: 0.6533, display: '0.6533', highlight: true },
      { label: 'Training-majority baseline', value: 0.2717, display: '0.2717' },
    ],
    takeaway: {
      en: 'The selected model more than doubles the majority baseline, and on the 6,548-review unseen-wording subset it scores 0.6475 versus 0.2605. It does not establish an improvement over the earlier public word-TF-IDF model (0.6558, different training size). The weak neutral class is documented, not hidden.',
      de: 'Das gewählte Modell mehr als verdoppelt die Majority-Baseline; auf der Teilmenge mit ungesehenem Wortlaut (6.548 Rezensionen) erreicht es 0,6475 gegenüber 0,2605. Eine Verbesserung gegenüber dem früheren öffentlichen Wort-TF-IDF-Modell (0,6558, andere Trainingsgröße) ist damit nicht belegt. Die schwache neutrale Klasse ist dokumentiert, nicht versteckt.',
    },
    limitations: {
      en: ['Retrospective study: the dataset had been inspected before.', 'Ratings are proxy labels, not independent sentiment annotations.', 'A transformer fine-tune is planned and not yet done.'],
      de: ['Retrospektive Studie: Der Datensatz war zuvor schon betrachtet worden.', 'Bewertungen sind Proxy-Labels, keine unabhängigen Stimmungsannotationen.', 'Ein Transformer-Fine-Tuning ist geplant, aber noch nicht umgesetzt.'],
    },
    stack: ['scikit-learn', 'TF-IDF', 'bootstrap', 'text classification'],
    docs: [{ label: 'Review study', href: `${repo}REVIEW_STUDY.md` }],
  },
  {
    slug: 'retrieval-and-generation',
    title: { en: 'Multilingual retrieval and grounded LLM generation', de: 'Mehrsprachiges Retrieval und fundierte LLM-Generierung' },
    tagline: {
      en: 'Lexical vs dense vs hybrid search over 94 bilingual passages, then a hosted Llama model that must cite evidence or refuse.',
      de: 'Lexikalische, dichte und hybride Suche über 94 zweisprachige Passagen, dann ein gehostetes Llama-Modell, das Quellen zitieren oder ablehnen muss.',
    },
    problem: {
      en: 'Answer English and Portuguese questions from a source corpus with visible evidence, and abstain when the corpus cannot support an answer.',
      de: 'Beantworte englische und portugiesische Fragen aus einem Quellkorpus mit sichtbarer Evidenz und verweigere die Antwort, wenn der Korpus sie nicht stützt.',
    },
    approach: {
      en: [
        'Compared TF-IDF, quantised multilingual E5-small embeddings and reciprocal-rank fusion on 40 questions in 20 bilingual pairs.',
        'Abstention thresholds selected on development questions only; test results reported separately.',
        'Grounded generation on Cloudflare Workers AI (Llama 3.1 8B) with bounded evidence, structural citation checks and unsupported-question tests.',
        'Raw outputs, failures and latencies published; optional in-browser encoder with numerical compatibility checks.',
      ],
      de: [
        'TF-IDF, quantisierte mehrsprachige E5-small-Embeddings und Reciprocal-Rank-Fusion auf 40 Fragen in 20 zweisprachigen Paaren verglichen.',
        'Abstention-Schwellen nur auf Entwicklungsfragen gewählt; Testergebnisse getrennt berichtet.',
        'Fundierte Generierung auf Cloudflare Workers AI (Llama 3.1 8B) mit begrenzter Evidenz, strukturellen Zitatprüfungen und Tests mit nicht beantwortbaren Fragen.',
        'Rohausgaben, Fehlschläge und Latenzen veröffentlicht; optionaler Encoder im Browser mit numerischen Kompatibilitätsprüfungen.',
      ],
    },
    resultsTitle: { en: 'Recall@3 on 14 answerable test questions (higher is better)', de: 'Recall@3 auf 14 beantwortbaren Testfragen (höher ist besser)' },
    chartUnit: { en: 'Recall@3', de: 'Recall@3' },
    lowerIsBetter: false,
    metrics: [
      { label: 'E5 dense', value: 0.5714, display: '0.5714', highlight: true },
      { label: 'RRF hybrid', value: 0.5079, display: '0.5079' },
      { label: 'TF-IDF', value: 0.4405, display: '0.4405' },
    ],
    takeaway: {
      en: 'Dense retrieval leads lexical search, and its dev-selected threshold abstained on 90% of unanswerable test questions. In the grounded-generation test, 4 of 5 answerable questions received a draft, 3 of 3 unsupported questions were refused, none of 8 drafts had invalid citation labels, and the median binding latency was 283.5 ms.',
      de: 'Dichtes Retrieval liegt vor der lexikalischen Suche; sein auf Entwicklungsdaten gewählter Schwellenwert lehnte 90 % der nicht beantwortbaren Testfragen ab. Im Test der fundierten Generierung erhielten 4 von 5 beantwortbaren Fragen einen Entwurf, 3 von 3 nicht gestützten Fragen wurden abgelehnt, keiner der 8 Entwürfe hatte ungültige Zitatlabels, die mediane Latenz lag bei 283,5 ms.',
    },
    limitations: {
      en: ['Relevance labels were drafted with AI assistance and await independent human review.', 'Generated-answer correctness has not been human-reviewed; citation checks are structural.', 'Small same-corpus benchmark; no claim of generalisation.'],
      de: ['Relevanzlabels wurden KI-gestützt entworfen und warten auf unabhängige menschliche Prüfung.', 'Die inhaltliche Richtigkeit generierter Antworten wurde nicht menschlich geprüft; Zitatprüfungen sind strukturell.', 'Kleiner Benchmark auf demselben Korpus; keine Verallgemeinerung behauptet.'],
    },
    stack: ['RAG', 'E5 embeddings', 'ONNX Runtime Web', 'Llama 3.1', 'Cloudflare Workers AI'],
    docs: [{ label: 'Retrieval study', href: `${repo}RETRIEVAL_STUDY.md` }, { label: 'Generation study', href: `${repo}GENERATION_STUDY.md` }],
  },
  {
    slug: 'serving-and-mlops',
    title: { en: 'Model serving, monitoring and guarded SQL', de: 'Model Serving, Monitoring und abgesicherte SQL-Abfragen' },
    tagline: {
      en: 'The production scaffolding around the models: a versioned API, drift checks, metrics, CI and a read-only SQL layer.',
      de: 'Das Produktionsgerüst um die Modelle: versionierte API, Drift-Prüfung, Metriken, CI und eine schreibgeschützte SQL-Schicht.',
    },
    problem: {
      en: 'Turn notebook-style experiments into something that can be called, observed and trusted: validated inputs, explainable outputs, operational limits and monitoring.',
      de: 'Experimente im Notebook-Stil in etwas verwandeln, das aufgerufen, beobachtet und dem vertraut werden kann: validierte Eingaben, erklärbare Ausgaben, betriebliche Grenzen und Monitoring.',
    },
    approach: {
      en: [
        'FastAPI /v1 endpoints with Pydantic schemas that reject outcome fields; per-request linear reasons; hashed model bundles verified on load.',
        'API-key auth on batch routes, rate limiting, CORS allow-list, request IDs, JSON logs and a Prometheus /metrics endpoint with a provisioned Grafana dashboard.',
        'Population-stability-index drift report on logged traffic against the training window.',
        'pandera data contracts; a sqlglot + DuckDB query runner that allows only allow-listed read-only SELECTs with a timeout.',
        'CI with ruff, mypy, pytest-cov and 143 tests; Docker image and compose stack written.',
      ],
      de: [
        'FastAPI-/v1-Endpunkte mit Pydantic-Schemas, die Ergebnisfelder ablehnen; lineare Begründungen pro Anfrage; gehashte Modellbündel, beim Laden verifiziert.',
        'API-Key-Auth auf Batch-Routen, Rate-Limiting, CORS-Allowlist, Request-IDs, JSON-Logs und Prometheus-/metrics mit bereitgestelltem Grafana-Dashboard.',
        'Drift-Bericht per Population Stability Index auf geloggtem Traffic gegenüber dem Trainingszeitraum.',
        'pandera-Datenverträge; ein sqlglot-+-DuckDB-Runner, der nur erlaubte, schreibgeschützte SELECTs mit Timeout zulässt.',
        'CI mit ruff, mypy, pytest-cov und 143 Tests; Docker-Image und Compose-Stack geschrieben.',
      ],
    },
    resultsTitle: { en: 'Verification status', de: 'Verifikationsstand' },
    chartUnit: { en: '', de: '' },
    lowerIsBetter: false,
    metrics: [],
    takeaway: {
      en: 'The API, drift check and SQL guard are covered by automated tests (new code 93–100% line coverage; 17 attack strings rejected). The served model is trained on a synthetic fixture and is labelled as such; a model trained on real data replaces it once the pipeline has run on the full dataset. The Docker image has not yet been built in a daemon-equipped environment.',
      de: 'API, Drift-Prüfung und SQL-Guard sind durch automatisierte Tests abgedeckt (neuer Code 93–100 % Zeilenabdeckung; 17 Angriffs-Strings abgewiesen). Das ausgelieferte Modell ist auf einem synthetischen Datensatz trainiert und so gekennzeichnet; ein Modell auf realen Daten ersetzt es, sobald die Pipeline auf dem vollständigen Datensatz gelaufen ist. Das Docker-Image wurde noch nicht in einer Umgebung mit Docker-Daemon gebaut.',
    },
    limitations: {
      en: ['No load test or latency figures have been recorded yet.', 'Reasons are linear contributions, not causal explanations.', 'Deployment to a hosted Space is configured but not yet performed.'],
      de: ['Es wurden noch keine Lasttests oder Latenzwerte erfasst.', 'Begründungen sind lineare Beiträge, keine kausalen Erklärungen.', 'Das Deployment auf einen gehosteten Space ist konfiguriert, aber noch nicht durchgeführt.'],
    },
    stack: ['FastAPI', 'Pydantic', 'Prometheus', 'Grafana', 'Docker', 'DuckDB', 'sqlglot', 'GitHub Actions'],
    docs: [{ label: 'Serving docs', href: `${repo}SERVING.md` }, { label: 'Architecture', href: `${repo}ARCHITECTURE.md` }],
  },
]

export const kpis: { value: string; label: L<string>; studySlug: string }[] = [
  { value: '96,470', label: { en: 'real orders, chronological holdout with label-availability purge', de: 'reale Bestellungen, zeitlicher Holdout mit Label-Verfügbarkeitsprüfung' }, studySlug: 'delivery-prediction' },
  { value: '0.65 vs 0.27', label: { en: 'macro-F1 vs majority baseline on 8,085 later Portuguese reviews', de: 'Makro-F1 vs. Majority-Baseline auf 8.085 späteren portugiesischen Rezensionen' }, studySlug: 'review-nlp' },
  { value: '3 / 3', label: { en: 'unsupported questions refused by the grounded LLM, 0 of 8 drafts with invalid citations', de: 'nicht gestützte Fragen vom fundierten LLM abgelehnt, 0 von 8 Entwürfen mit ungültigen Zitaten' }, studySlug: 'retrieval-and-generation' },
]

export const skills: { group: string; items: string[] }[] = [
  { group: 'ML / DS', items: ['Python', 'pandas', 'scikit-learn', 'chronological validation', 'bootstrap statistics', 'NLP (TF-IDF)'] },
  { group: 'GenAI', items: ['Retrieval (E5, RRF)', 'grounded generation', 'LLM evaluation', 'ONNX Runtime Web'] },
  { group: 'Engineering', items: ['FastAPI', 'Pydantic', 'Docker', 'GitHub Actions', 'pytest', 'ruff / mypy'] },
  { group: 'Data & Ops', items: ['SQL (DuckDB, sqlglot)', 'pandera', 'Prometheus / Grafana', 'drift monitoring (PSI)'] },
]
