/** Train the three sample models in a Web Worker. */
import {render, source, state} from './state.js?v=0.10.0-5ea342dd';
import {revealResult, toast} from './ui.js?v=0.10.0-5ea342dd';

let sampleRequestId = 0;

let sampleWorker = null;

let samplePayload = null;

export function clearSampleExperiments() {
  sampleRequestId += 1;
  sampleWorker?.terminate();
  sampleWorker = null;
  state.samplePending = null;
  state.sampleResults = {};
  state.sampleErrors = {};
}

export async function runSampleComparison(task, target) {
  if (state.samplePending) return;
  const id = ++sampleRequestId,
    workspaceHash = state.workspace.dataset_hash;
  state.samplePending = {id, task};
  state.sampleErrors[task] = null;
  render();
  let worker, timer;
  try {
    if (typeof Worker === 'undefined')
      throw new Error('This browser does not support background model training. Use a current browser.');
    if (!samplePayload) {
      const response = await fetch('./olist-training-sample.json', {cache: 'no-cache'});
      if (!response.ok) throw new Error('The training sample could not be downloaded.');
      samplePayload = await response.json();
    }
    if (id !== sampleRequestId || state.workspace.dataset_hash !== workspaceHash) return;
    const dataset = samplePayload.tasks?.[task];
    if (!dataset || dataset.target !== target)
      throw new Error('The public sample supports only its fixed delivery targets.');
    if (samplePayload.source?.archive_sha256 !== source().archive_sha256)
      throw new Error('The sample does not match this workspace source.');
    worker = new Worker(new URL('./browser-training.js?v=0.10.0-5ea342dd', document.baseURI));
    sampleWorker = worker;
    const result = await new Promise((resolve, reject) => {
      timer = setTimeout(() => reject(new Error('Training exceeded the 30-second demo limit.')), 30000);
      worker.onerror = () => reject(new Error('The browser training worker could not run.'));
      worker.onmessageerror = () => reject(new Error('The training result could not be read.'));
      worker.onmessage = event => {
        const message = event.data;
        if (message?.id !== id) return;
        if (message.error) reject(new Error(message.error));
        else if (message.result) resolve(message.result);
      };
      worker.postMessage({id, task, target, dataset, seed: 42});
    });
    if (id !== sampleRequestId || state.workspace.dataset_hash !== workspaceHash) return;
    result.split = dataset.split;
    result.limitations = [...(result.limitations || []), ...(dataset.limitations || [])];
    result.provenance = {
      execution: 'Live training in a browser Web Worker',
      source: samplePayload.source,
      sample_sha256: dataset.sample_sha256,
      seed: 42,
      recorded_at: new Date().toISOString(),
    };
    state.sampleResults[task] = result;
    toast('Sample comparison complete. The full-data benchmark is unchanged.');
  } catch (error) {
    if (id === sampleRequestId) state.sampleErrors[task] = error.message;
  } finally {
    clearTimeout(timer);
    worker?.terminate();
    if (id === sampleRequestId) {
      sampleWorker = null;
      state.samplePending = null;
      if (state.route === 'models') {
        render();
        if (state.sampleResults[task]) revealResult('sample-' + task);
      }
    }
  }
}
