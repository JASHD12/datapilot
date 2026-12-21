/** Search the supplied excerpts and compose a report from stored results. */
import {datasetUrl, profile, results, source, state} from './state.js?v=0.10.0-5c61732c';
import {download, number} from './ui.js?v=0.10.0-5c61732c';

export function reviewAnalysis() {
  return state.workspace.review_analysis?.analysis || state.workspace.review_analysis || {};
}

function normalizedTerms(value) {
  return (
    String(value)
      .toLowerCase()
      .normalize('NFKD')
      .replace(/[\u0300-\u036f]/g, '')
      .match(/[\p{L}\p{N}]{2,}/gu) || []
  );
}

export function rankedSearch(query, corpus = null, limit = 6) {
  const chunks = corpus || state.workspace.knowledge_chunks || [];
  let terms = [...new Set(normalizedTerms(query))];
  const translations = {
    delivery: ['entrega', 'atraso'],
    late: ['atraso', 'demora'],
    shipping: ['frete', 'entrega'],
    quality: ['qualidade', 'defeito'],
    refund: ['reembolso', 'devolucao'],
    damaged: ['quebrado', 'avariado'],
    reviews: ['avaliacao', 'entrega'],
  };
  terms = [...new Set(terms.flatMap(term => [term, ...(translations[term] || [])]))];
  const stop = new Set([
    'the',
    'and',
    'what',
    'which',
    'this',
    'that',
    'about',
    'with',
    'from',
    'does',
    'have',
    'show',
    'tell',
    'can',
    'you',
    'customer',
    'customers',
    'say',
  ]);
  terms = terms.filter(term => !stop.has(term));
  if (!terms.length) return [];
  const docs = chunks.map(chunk => ({
    chunk,
    tokens: normalizedTerms(`${chunk.title || ''} ${chunk.section || ''} ${chunk.text || ''}`),
  }));
  const average = docs.reduce((sum, row) => sum + row.tokens.length, 0) / Math.max(1, docs.length);
  const frequencies = Object.fromEntries(
    terms.map(term => [term, docs.filter(row => row.tokens.includes(term)).length]),
  );
  return docs
    .map(({chunk, tokens}) => {
      let score = 0;
      for (const term of terms) {
        const count = tokens.filter(token => token === term).length;
        if (!count) continue;
        const idf = Math.log(1 + (docs.length - frequencies[term] + 0.5) / (frequencies[term] + 0.5));
        score += (idf * count * 2.2) / (count + 1.2 * (0.25 + (0.75 * tokens.length) / Math.max(1, average)));
      }
      return {...chunk, score};
    })
    .filter(row => row.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, limit);
}

function metricReport(result, title) {
  if (!result?.models?.length) return `${title}: no experiment is available.`;
  return `${title} — target ${result.target || 'rating group'}:\n${result.models
    .map(
      model =>
        `  ${model.name}: ${Object.entries(model.metrics || {})
          .map(([name, value]) => `${name}=${value === null ? 'unavailable' : number(value, 4)}`)
          .join(', ')}`,
    )
    .join('\n')}`;
}

export function browserAnswer(question) {
  const query = question.toLowerCase(),
    r = results(),
    p = profile(),
    a = reviewAnalysis();
  const combined = /combined|complete report|workspace report/.test(query);
  const evidence = [],
    calls = [],
    paragraphs = [];
  const include = (name, data, text) => {
    paragraphs.push(text);
    evidence.push({tool: name, result: data});
    calls.push({name, arguments: {}, execution: 'browser read-only artifact tool'});
  };
  if (/cause|causal|prove|guarantee/.test(query)) {
    paragraphs.push(
      'This observational workspace cannot establish causality or guarantee an individual delivery. Predictions, ' +
        'correlations and review keywords support hypotheses and further investigation.',
    );
  } else {
    if (combined || /workspace|dataset|summary|summarize|how many|missing|data quality/.test(query))
      include(
        'read_dataset_profile',
        {rows: p.rows, columns: p.columns, missing_cells: p.missing_cells, source: source()},
        `Workspace: ${source().label}. ${number(p.rows)} modeled rows, ${number(
          p.columns ?? p.column_count,
        )} columns and ${number(p.missing_cells)} missing cells. ${source().description || ''}`,
      );
    if (combined || /model|classification|regression|accuracy|auc|precision|recall|baseline|duration/.test(query)) {
      include(
        'read_model_results',
        {classification: r.classification, regression: r.regression},
        metricReport(r.classification, 'Late-delivery classification') +
          '\n\n' +
          metricReport(r.regression, 'Delivery-duration regression'),
      );
      paragraphs.push(
        'These fixed-model comparisons do not imply that the most complex model wins. Read class balance, temporal ' +
          'split and baseline errors before interpreting a score.',
      );
    }
    if (combined || /forecast|volume|next week|order count/.test(query)) {
      const f = r.forecast;
      include(
        'read_recorded_forecast',
        f ? {split: f.split, models: f.models, forecast: f.forecast} : null,
        f
          ? `${metricReport(f, 'Historical order-count forecast')}\nRecorded projection starts ${
              f.forecast?.[0]?.date || 'after the observed period'
            }: ${(f.forecast || [])
              .slice(0, 7)
              .map(row => `${row.date}: ${number(row.predicted, 1)} orders`)
              .join(
                '; ',
              )}. These are historical projections following the recorded cutoff, not a forecast of current marketplace orders.`
          : 'No forecast is present in this workspace.',
      );
    }
    if (combined || /segment|cluster|outlier|anomal/.test(query))
      include(
        'read_operational_profiles',
        r.segments ? {clusters: r.segments.clusters, anomaly_count: r.segments.anomaly_count} : null,
        r.segments
          ? `${number(r.segments.rows)} order profiles were grouped into ${number(
              r.segments.cluster_count,
            )} exploratory clusters. Isolation Forest flagged ${number(
              r.segments.anomaly_count,
            )} unusual profiles. These are not verified fraud or seller-quality labels.`
          : 'No operational profile analysis is available.',
      );
    if (combined || /review|complaint|sentiment|feedback/.test(query)) {
      include(
        'read_review_analysis',
        {models: a.models, themes: a.complaint_themes, labeled_rows: a.labeled_rows},
        a.models?.length
          ? `${metricReport(a, 'Review rating-group classification')}\nLow-rating keyword themes: ${(
              a.complaint_themes || []
            )
              .map(row => `${row.theme}: ${number(row.count)}`)
              .join('; ')}. Themes may overlap, and rating groups are proxies for sentiment.`
          : 'No review experiment is available.',
      );
    }
    if ((combined || /sample|browser training/.test(query)) && Object.keys(state.sampleResults).length) {
      include(
        'read_live_browser_comparisons',
        state.sampleResults,
        'Live browser sample experiments — separate from the recorded full-data study:\n' +
          Object.values(state.sampleResults)
            .map(
              result =>
                `${number(result.train_rows)} training / ${number(result.test_rows)} later holdout orders. ${metricReport(
                  result,
                  result.task + ' sample comparison',
                )}`,
            )
            .join('\n\n'),
      );
    }
  }
  const complaintQuestion = /complaint|problem|negative review/.test(query);
  const corpus = complaintQuestion
    ? (state.workspace.knowledge_chunks || []).filter(
        hit => !String(hit.id || '').startsWith('review-') || hit.label === 'negative',
      )
    : null;
  const hits = rankedSearch(
    combined ? 'delivery delays entrega atraso dataset validation cohort' : question,
    corpus,
    4,
  );
  if (hits.length) {
    evidence.push(...hits);
    calls.push({
      name: 'search_public_evidence',
      arguments: {query: question},
      method: 'ranked lexical retrieval with documented English/Portuguese keyword expansion',
      result_count: hits.length,
    });
  }
  if (!paragraphs.length && hits.length)
    paragraphs.push(
      'Retrieved relevant source excerpts. The browser returns the evidence below; it does not generate an unsupported ' +
        'summary of documents.',
    );
  if (!paragraphs.length)
    paragraphs.push(
      'I could not find supporting evidence for that question. Ask about dataset quality, delivery-model metrics, the ' +
        'historical forecast, order profiles, review themes or indexed documentation.',
    );
  if (hits.length)
    paragraphs.push(
      'Source excerpts:\n' +
        hits.map((hit, i) => `[${i + 1}] ${hit.title} / ${hit.section || ''}: ${hit.text}`).join('\n\n'),
    );
  const sources = hits.map(hit => ({
    id: hit.id,
    title: hit.title,
    source: hit.source,
    section: hit.section,
    url: hit.source_url || hit.url || datasetUrl,
  }));
  if (calls.some(call => call.name.startsWith('read_'))) {
    sources.push({
      title: 'Versioned Olist experiment artifacts',
      source: 'olist-snapshot.json',
      section: 'Saved evaluations and data provenance',
      url: 'https://github.com/JASHD12/datapilot/blob/main/frontend/olist-snapshot.json',
    });
    paragraphs.push(
      `Numerical artifact source: [${sources.length}] Versioned Olist experiment artifacts. The tool trace exposes the exact values used.`,
    );
  }
  return {
    answer: paragraphs.join('\n\n'),
    mode: 'deterministic',
    workflow: 'Browser: route → read numerical artifacts → rank sources → compose evidence report',
    evidence,
    tool_calls: calls,
    sources,
    limitations: [
      'This report is deterministic; it does not use an LLM or make provider calls.',
      'Evaluation uses historical data and the supplied cohort. It does not establish current production performance.',
      'Review keyword counts are descriptive and may overlap. Associations are not causal explanations.',
    ],
  };
}

export function downloadReport() {
  const response = browserAnswer('Generate combined report');
  const markdown = `# DataPilot — ${
    source().kind === 'public' ? 'Olist' : 'current'
  } workspace report\n\n${response.answer}\n\n## Limitations\n\n${response.limitations
    .map(item => '- ' + item)
    .join('\n')}\n\n## Source\n\n${datasetUrl}\nCC BY-NC-SA 4.0. Independent portfolio demonstration.\n`;
  download(
    new Blob([markdown], {type: 'text/markdown;charset=utf-8'}),
    source().kind === 'public' ? 'datapilot-olist-report.md' : 'datapilot-workspace-report.md',
  );
}
