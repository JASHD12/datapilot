/** Download a research study as JSON or as a Markdown report. */
import {datasetUrl, state} from './state.js?v=0.10.0-5c61732c';
import {retrievalMetrics} from './study-retrieval.js?v=0.10.0-5c61732c';
import {download, toast} from './ui.js?v=0.10.0-5c61732c';

const docs = 'https://github.com/JASHD12/datapilot/blob/main/docs';
const list = items => (items || []).map(item => '- ' + item).join('\n');
/** Blocks separated by an empty line, with a line break at the end of the file. */
const markdown = (...blocks) => blocks.flat().join('\n\n') + '\n';

function studyExport(kind) {
  const data = state.studies[kind];
  if (!data) throw new Error('Open the study before downloading its results.');
  if (kind === 'review' || kind === 'generation') return data;
  const {passage_embeddings, lexical_index, ...result} = data;
  const {probe, ...model} = result.model || {};
  return {...result, model, embedding_artifact: 'retrieval-study.json (vectors omitted from this results download)'};
}

export function reviewMarkdown(data) {
  const cohorts = Object.entries(data.evaluations || {}).flatMap(([cohort, result]) => [
    `### ${cohort}`,
    [
      `Reviews: ${result.rows}`,
      `Macro F1: ${result.metrics?.macro_f1}`,
      `Majority macro F1: ${result.baseline_metrics?.macro_f1}`,
      `Accuracy: ${result.metrics?.accuracy}`,
    ].join('\n'),
  ]);
  return markdown(
    `# ${data.title}`,
    data.question,
    '## Protocol',
    'Retrospective chronological study. Candidate selection uses validation only. Test results were already ' +
      'inspected in earlier work; this is not pristine unseen research evidence.',
    `Selected model: ${data.selected_model?.name}`,
    '## Results',
    cohorts,
    '## Findings',
    list(data.findings),
    '## Limitations',
    list(data.limitations),
    `Source: ${data.source?.source_url || datasetUrl}`,
    `Full experiment: ${docs}/REVIEW_STUDY.md`,
  );
}

export function retrievalMarkdown(data) {
  const methods = (data.methods || []).flatMap(method => [
    `### ${method.label || method.id}`,
    ...['dev', 'test'].map(split => `${split}: ${JSON.stringify(retrievalMetrics(method, split))}`),
  ]);
  return markdown(
    `# ${data.title}`,
    data.scope,
    `${data.benchmark?.annotation_status}`,
    '## Retrieval comparison',
    methods,
    '## Limitations',
    list(data.limitations),
    `Full experiment: ${docs}/RETRIEVAL_STUDY.md`,
  );
}

const indented = value =>
  String(value ?? 'No text recorded.')
    .split('\n')
    .map(line => '    ' + line)
    .join('\n');

const runBlocks = run => [
  `**${run.variant} / ${run.status}**`,
  'Raw model output:',
  indented(run.raw_answer),
  'Served answer:',
  indented(run.answer),
  `Checks: ${JSON.stringify(run.checks)}`,
  `Timings: ${JSON.stringify(run.timings)}`,
  `Context IDs: ${(run.context_ids || run.contexts?.map(context => context.id) || []).join(', ')}`,
];

export function generationMarkdown(data) {
  const review = data.benchmark?.human_review || {};
  const reviewed = review.question_status === 'human_questions_reviewed';
  const questions = reviewed ? 'Project owner reviewed the question labels and source matches' : 'Pending human review';
  const answers =
    review.status === 'human_review_complete'
      ? 'Complete; inspect the versioned review record'
      : 'Pending; factual answer quality has not been measured';
  const methods = (data.methods || []).flatMap(method => [
    `### ${method.title || method.id}`,
    JSON.stringify({splits: method.splits, timings: method.timings}, null, 2),
  ]);
  const cases = (data.cases || []).flatMap(item => [
    `### ${item.id} / ${item.split}`,
    item.question,
    `${reviewed ? 'Reviewed question label' : 'Provisional question label'}: ` +
      `${item.answerable ? 'answerable' : 'unanswerable'}. ` +
      `Question review: ${reviewed ? 'Project owner review recorded' : 'pending'}. ` +
      `Generated-answer review: ${item.review ? 'see JSON review record' : 'pending'}.`,
    ...(item.runs || []).flatMap(runBlocks),
  ]);
  return markdown(
    `# ${data.title}`,
    data.scope,
    `Question review: ${questions}. Generated-answer review: ${answers}. ` +
      'Citation-format checks do not establish factual support.',
    '## Model',
    JSON.stringify(data.model, null, 2),
    '## Recorded comparison',
    methods,
    '## Recorded answers',
    cases,
    '## Limitations',
    list(data.limitations),
    `Review instructions: ${docs}/GENERATION_REVIEW.md`,
    `Reproduction: ${docs}/GENERATION_STUDY.md`,
  );
}

const reports = {review: reviewMarkdown, retrieval: retrievalMarkdown, generation: generationMarkdown};

export function downloadStudy(kind, format) {
  try {
    const data = studyExport(kind);
    if (format === 'json') {
      const blob = new Blob([JSON.stringify(data, null, 2)], {type: 'application/json'});
      download(blob, `datapilot-${kind}-study.json`);
    } else {
      const blob = new Blob([reports[kind](data)], {type: 'text/markdown;charset=utf-8'});
      download(blob, `datapilot-${kind}-study.md`);
    }
  } catch (error) {
    toast(error.message, true);
  }
}
