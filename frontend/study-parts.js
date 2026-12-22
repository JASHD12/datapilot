/** Pieces the research studies share. */
import {state} from './state.js?v=0.10.0-5ea342dd';
import {button, esc, number} from './ui.js?v=0.10.0-5ea342dd';

export function studyMetric(value) {
  return value === null || value === undefined ? '—' : number(value, 4);
}

export function studyLoading(kind) {
  if (state.studies.status === 'idle' || state.studies.status === 'loading')
    return `<div class="study-loading" role="status"><span class="loader"></span><p>Opening the versioned experiment…</p></div>`;
  return `<div class="study-unavailable" role="alert"><h2>This study could not be opened.</h2><p>${esc(
    state.studies.errors[kind] || 'The experiment artifact is unavailable at this address.',
  )}</p>${button('reload-studies', 'Retry loading studies', true)}</div>`;
}

export function studyNotice(title, text) {
  return `<div class="study-notice" role="note"><strong>${esc(title)}</strong><p>${esc(text)}</p></div>`;
}

export function semanticProgress(value) {
  if (typeof value === 'string') return value;
  const status = value?.status || 'Loading model';
  return `${status}${value?.file ? ' · ' + String(value.file).split('/').pop() : ''}${
    Number.isFinite(value?.progress) ? ' · ' + Math.round(value.progress) + '%' : ''
  }`;
}
