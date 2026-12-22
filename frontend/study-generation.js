/** Research study: grounded generation, recorded results. */
import {
  generationContexts,
  generationEvidence,
  generationOutput,
  liveGenerationPanel,
} from './generation-live.js?v=0.10.0-5ea342dd';
import {state} from './state.js?v=0.10.0-5ea342dd';
import {studyLoading, studyMetric, studyNotice} from './study-parts.js?v=0.10.0-5ea342dd';
import {button, details, empty, esc, limits, metric, number, panel, studyDoc, table} from './ui.js?v=0.10.0-5ea342dd';

function generationMetricRows(data) {
  return (data.methods || []).map(method => {
    const result = method.splits?.[state.studyGenerationSplit] || {};
    return {
      method: method.title || method.id,
      questions: result.count,
      served_refusal_rate: studyMetric(result.served_refusal_rate),
      unanswerable_refusal_rate: studyMetric(result.unanswerable_abstain_rate),
      answerable_coverage: studyMetric(result.answerable_answer_rate),
      raw_invalid_citation_rate: studyMetric(result.invalid_citation_rate),
      raw_uncited_sentence_rate: studyMetric(result.uncited_sentence_response_rate),
      median_generation_ms: studyMetric(result.timings?.generation_ms?.median),
    };
  });
}

export function generationStudy() {
  const data = state.studies.generation;
  if (!data) return studyLoading('generation');
  const cases = (data.cases || []).filter(item => item.split === state.studyGenerationSplit);
  const selected = cases.find(item => item.id === state.studyGenerationCaseId) || cases[0];
  const method = (data.methods || []).find(item => item.id === state.studyGenerationMethod) || data.methods?.[0];
  const run = selected?.runs?.find(item => item.variant === method?.id || item.method === method?.id);
  const reviewed = data.benchmark?.human_review || {};
  const humanComplete =
    reviewed.status === 'human_review_complete' &&
    reviewed.metrics !== null &&
    reviewed.questions_reviewed === reviewed.questions_required &&
    reviewed.answers_reviewed === reviewed.answers_required;
  const questionsReviewed = reviewed.question_status === 'human_questions_reviewed';
  const reviewText = humanComplete
    ? 'A completed human review is recorded in this versioned artifact. Inspect its reviewer and fingerprints in the protocol.'
    : questionsReviewed
      ? 'The question labels have completed human review, but answer-level review is incomplete. The numerical checks ' +
        'below measure formatting and abstention; they do not establish factual support or answer quality.'
      : 'The seed questions and expected facts were authored with AI assistance. Human review is pending. The numerical ' +
        'checks below measure formatting and abstention; they do not establish factual support or answer quality.';
  return (
    `<div class="study-intro"><div><div class="eyebrow">03 / GROUNDED LANGUAGE GENERATION</div><h2>${esc(
      data.title || 'Does source evidence make a generated answer safer?',
    )}</h2><p>${esc(
      data.scope ||
        'Compare an actual language-model baseline with source-grounded generation and a structural citation gate.',
    )}</p></div><span class="tag">SAVED ACTUAL MODEL RUNS</span></div>` +
    studyNotice(
      humanComplete
        ? 'Human review recorded'
        : questionsReviewed
          ? 'Human answer review pending'
          : 'Human review pending',
      reviewText,
    ) +
    `<div class="study-actions">${button('reveal-generation', 'Try live generation', true)}${studyDoc(
      'docs/GENERATION_REVIEW.md',
      'Review the evaluation questions',
    )}</div>` +
    `<div class="study-metrics">${metric(
      'Language model',
      data.model?.display_name || data.model?.id || 'Recorded model',
      'Pretrained model; no fine-tuning',
      'models',
    )}${metric(
      'Development questions',
      number(data.benchmark?.dev_questions),
      'Exploratory seed suite',
      'studies',
    )}${metric('Test questions', number(data.benchmark?.test_questions), 'Reported separately', 'shield')}${metric(
      'Human answer quality',
      humanComplete ? 'Review recorded' : 'Not measured',
      'Never inferred from citation format',
      'knowledge',
    )}</div>` +
    panel(
      'Compare the same model and questions',
      'The validated method applies a gate to the grounded draft; it does not generate a second answer.',
      `<div class="study-controls"><div class="field"><label for="generation-split">QUESTION SPLIT</label><select
        id="generation-split" data-study-control="studyGenerationSplit"><option value="test" ${
          state.studyGenerationSplit === 'test' ? 'selected' : ''
        }>Test questions</option><option value="dev" ${
          state.studyGenerationSplit === 'dev' ? 'selected' : ''
        }>Development questions</option></select></div></div>${table(generationMetricRows(data), [
          'method',
          'questions',
          'served_refusal_rate',
          'unanswerable_refusal_rate',
          'answerable_coverage',
          'raw_invalid_citation_rate',
          'raw_uncited_sentence_rate',
          'median_generation_ms',
        ])}<p class="study-caption">Rates range from 0 to 1. Refusal counts use the exact INSUFFICIENT_EVIDENCE marker or a
        validation block; natural-language refusals in the plain baseline are not semantically scored. ${
          questionsReviewed
            ? 'Question answerability labels and source matches were reviewed by the project owner; generated answers ' +
              'still require their own review.'
            : 'Question answerability labels are provisional until human review.'
        } Service failures are reported separately and excluded from answer-quality rates. Citation-error columns inspect
        raw drafts: withholding a draft changes served refusals, not the original errors. Median generation time covers this
  split's recorded runs; postprocessing reuses the grounded generation.</p><dl class="study-definitions"><div><dt>Plain
  baseline</dt><dd>The question alone, with no retrieved evidence.</dd></div><div><dt>Grounded
  generation</dt><dd>Retrieved excerpts plus instructions to cite sources and abstain when evidence is
  insufficient.</dd></div><div><dt>Grounded + validation</dt><dd>The same draft checked for source IDs and uncited
  sentences. Failed drafts are withheld.</dd></div><div><dt>Human factual review</dt><dd>A person must judge whether
  claims are supported and citations point to the right evidence. Formatting cannot establish this.</dd></div></dl>`,
      'MODEL OUTPUT / SERVED OUTPUT',
    ) +
    panel(
      'Inspect a recorded answer',
      'Read the raw output alongside the answer that this method would show.',
      `<div class="study-controls"><div class="field"><label for="generation-method">METHOD</label><select
        id="generation-method" data-study-control="studyGenerationMethod">${(data.methods || [])
          .map(
            item =>
              `<option value="${esc(item.id)}" ${method?.id === item.id ? 'selected' : ''}>${esc(item.title || item.id)}</option>`,
          )
          .join('')}</select></div></div>${
          cases.length
            ? `<div class="field study-question-field"><label for="generation-case">EVALUATION QUESTION</label><select
            id="generation-case" data-study-control="studyGenerationCaseId">${cases
              .map(
                item =>
                  `<option value="${esc(item.id)}" ${selected?.id === item.id ? 'selected' : ''}>${esc(item.question)}</option>`,
              )
              .join(
                '',
              )}</select></div><div class="study-question"><span class="tag ${selected.answerable ? '' : 'amber'}">${
              questionsReviewed
                ? selected.answerable
                  ? 'ANSWERABLE · LABEL REVIEWED'
                  : 'UNANSWERABLE · LABEL REVIEWED'
                : selected.answerable
                  ? 'PROVISIONALLY ANSWERABLE'
                  : 'PROVISIONALLY UNANSWERABLE'
            }</span><h3>${esc(selected.question)}</h3><p>${esc(selected.split)} · ${esc(selected.category)} · ${
              questionsReviewed
                ? 'Question and source matches reviewed by project owner'
                : esc(selected.annotation_status || 'pending_human_review')
            }</p></div>${
              run
                ? `<p class="study-caption"><strong>Recorded decision: ${esc(run.status || 'unvalidated')}.</strong> Generation ${number(
                    run.timings?.generation_ms / 1000,
                    2,
                  )} s · total ${number(run.timings?.total_ms / 1000, 2)} s. ${
                    run.reuse_of ? 'This method reuses the grounded draft; it is not another model call.' : ''
                  }</p><div class="generation-answers">${generationOutput(
                    run,
                    'RAW MODEL OUTPUT — UNVERIFIED',
                    true,
                  )}${generationOutput(run, 'ANSWER THIS METHOD SHOWS')}</div>${details(
                    'Recorded citation-format checks',
                    run.checks,
                  )}${generationEvidence(generationContexts(data, run), 'generation-saved-source')}${details(
                    'Expected facts and review status',
                    {
                      expected_facts: selected.expected_facts,
                      relevant_passage_ids: selected.relevant_passage_ids,
                      question_review: reviewed,
                      answer_review: selected.review ?? null,
                      interpretation: questionsReviewed
                        ? 'The project owner reviewed question labels and source matches. This does not establish the ' +
                          'quality or factual support of generated answers.'
                        : 'Expected facts are AI-authored seed labels pending human review. They are not an automatic correctness score.',
                    },
                  )}`
                : empty('No model output recorded', 'Reproduce the study to generate this run.')
            }`
            : empty('No questions in this split', 'Choose another question split.')
        }`,
      'RECORDED ANSWER EXPLORER',
    ) +
    `<div id="generation-live-panel" tabindex="-1">${liveGenerationPanel(data)}</div>` +
    details('Model, generation and review protocol', {
      model: data.model,
      run_metadata: data.run_metadata,
      corpus: data.corpus,
      benchmark: data.benchmark,
      methods: data.methods?.map(item => ({
        id: item.id,
        title: item.title,
        parameters: item.parameters,
        counts: item.counts,
        timings: item.timings,
      })),
    }) +
    limits(data.limitations) +
    `<div class="study-actions">${button(
      'download-study-markdown',
      'Download study report',
      true,
      'data-study="generation"',
    )}${button(
      'download-study-json',
      'Download results JSON',
      false,
      'data-study="generation"',
    )}${studyDoc('docs/GENERATION_STUDY.md', 'Reproduce the experiment')}</div>`
  );
}
