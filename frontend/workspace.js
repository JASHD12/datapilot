/** Load the workspace, show its source and run the actions several pages share. */
import {api, post} from './api-client.js?v=0.10.0-5c61732c';
import {clearSampleExperiments} from './sample-training.js?v=0.10.0-5c61732c';
import {main, render, results, source, state} from './state.js?v=0.10.0-5c61732c';
import {$, download, toast} from './ui.js?v=0.10.0-5c61732c';

async function loadOlist() {
  try {
    const response = await fetch('./olist-snapshot.json');
    if (!response.ok) throw new Error('The Olist artifact is unavailable. Build scripts/build_olist_demo.py first.');
    clearSampleExperiments();
    state.workspace = await response.json();
    state.replay = true;
    state.answer = null;
    state.prediction = null;
    state.search = [];
    markConnection();
    render();
    toast('Historical Olist workspace opened. Browser tools are live; evaluations are saved.');
  } catch (error) {
    toast(error.message, true);
  }
}

// The project page is static and needs no workspace.
export function showProjectConnection() {
  const indicator = $('#connection-indicator');
  indicator.className = 'connection replay';
  indicator.innerHTML = '<span class="status-dot"></span>Project overview';
  $('#replay-banner').hidden = true;
}

export function markConnection() {
  const indicator = $('#connection-indicator');
  indicator.className = `connection${state.replay ? ' replay' : ''}`;
  indicator.innerHTML = `<span class="status-dot"></span>${
    state.replay ? (source().kind === 'public' ? 'Public Olist demo' : 'Synthetic replay') : 'Local API connected'
  }`;
  $('#replay-banner').hidden = !state.replay || state.route === 'project';
  if (state.replay)
    $('#replay-banner').innerHTML = `<span class="replay-mark" aria-hidden="true">i</span><span><strong>${
      source().kind === 'public' ? 'Saved Olist results' : 'Synthetic demonstration'
    }</strong> · Browser experiments run locally. Uploads and full training require the Python app.</span><a
      href="#project">How it works ↗</a>`;
}

export async function mutate(operation, message) {
  if (state.replay) return toast('This is a saved replay. Run DataPilot locally to upload data or train models.');
  if (state.busy) return;
  state.busy = true;
  document.querySelectorAll('button').forEach(button => (button.disabled = true));
  toast('Working locally. The result will appear when the operation completes.');
  try {
    await operation();
    clearSampleExperiments();
    state.workspace = await api('/api/workspace');
    state.answer = null;
    render();
    toast(message);
  } catch (error) {
    toast(error.message, true);
    render();
  } finally {
    state.busy = false;
  }
}

// The analyst reads public artifacts only. Load the local user's separate
// workbench lazily, without blocking the analyst or requesting private data.
// `wanted` says whether the visitor is still on a page that shows the workspace.
let loading = false;
export async function loadWorkspace(wanted) {
  if (loading) return;
  loading = true;
  // Only the local app has this route. Its /site-config.json says so.
  try {
    if (!state.config.workspace_api) throw new Error('No workspace API');
    state.workspace = await api('/api/workspace');
  } catch {
    try {
      let snapshot = await fetch('./olist-snapshot.json');
      if (!snapshot.ok) snapshot = await fetch('./demo-snapshot.json');
      if (!snapshot.ok) throw new Error('Snapshot not found');
      state.workspace = await snapshot.json();
      state.replay = true;
    } catch {
      loading = false;
      if (!wanted()) return;
      $('#connection-indicator').className = 'connection offline';
      $('#connection-indicator').textContent = 'Not connected';
      main.innerHTML =
        '<div class="error-page"><div class="eyebrow">WORKSPACE UNAVAILABLE</div><h1>Start the local ' +
        'application.</h1><p>The Python API and saved demonstration are unavailable at this address. From the project ' +
        'directory, install the dependencies and run <code>datapilot serve</code>.</p><p>To prepare a demonstration, ' +
        'run <code>python scripts/build_olist_demo.py --help</code>.</p><button class="button primary" ' +
        'data-action="reload">Try again</button></div>';
      main.querySelector('[data-action=reload]').addEventListener('click', () => location.reload());
      return;
    }
  }
  loading = false;
  if (wanted()) render();
}

function exportResults() {
  const data = {
    source: source(),
    dataset_hash: state.workspace.dataset_hash,
    recorded_full_data_results: results(),
    live_browser_sample_results: state.sampleResults,
  };
  const blob = new Blob([JSON.stringify(data, null, 2)], {type: 'application/json'});
  download(blob, 'datapilot-results.json');
}

function chooseFile(id) {
  if (state.replay) toast('Uploads run in the local Python application. See the project README for setup.');
  else $(id).click();
}

/** Actions that several workbench pages offer. */
export const actions = {
  'upload-dataset': () => chooseFile('#dataset-file'),
  'upload-knowledge': () => chooseFile('#knowledge-file'),
  'load-olist': loadOlist,
  'reset-demo': () => mutate(() => post('/api/datasets/demo'), 'Synthetic demonstration loaded.'),
  'export-results': exportResults,
};

export function setupUploads() {
  const inputs = [
    ['#dataset-file', '/api/datasets/upload', 'Dataset uploaded.'],
    ['#knowledge-file', '/api/knowledge/upload', 'Document added.'],
  ];
  for (const [id, path, message] of inputs) {
    $(id).addEventListener('change', event => {
      const file = event.target.files[0];
      if (!file) return;
      const body = new FormData();
      body.append('file', file);
      mutate(() => api(path, {method: 'POST', body}), message);
      event.target.value = '';
    });
  }
}
