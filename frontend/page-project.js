/** About this project. */
import {pathsByRole} from './roles.js?v=0.10.0-5c61732c';
import {datasetUrl, repoButton} from './state.js?v=0.10.0-5c61732c';
import {esc, heading, icon, revealResult, studyDoc} from './ui.js?v=0.10.0-5c61732c';
import {options, viewChoice} from './views.js?v=0.10.0-5c61732c';

function project() {
  const selected = viewChoice('view', Object.keys(pathsByRole));
  const role = pathsByRole[selected];
  const architecture = [
    ['analyst', 'Question', 'FastAPI validates the request.', 'src/datapilot/analyst/api.py'],
    ['models', 'Plan', 'Rules select a typed action.', 'src/datapilot/analyst/planner.py'],
    ['database', 'Evidence', 'Read a query result or retrieve a passage.', 'src/datapilot/analyst/tools.py'],
    ['shield', 'Answer', 'Check the evidence, cite it or decline.', 'src/datapilot/analyst/engine.py'],
  ];
  return (
    heading(
      'Engineering case study',
      'About DataPilot',
      'Which orders deserve a closer look when a team can review only a fraction of them? DataPilot tests that decision ' +
        'with historical Brazilian marketplace orders.',
      repoButton(),
    ) +
    `
    <section class="case-architecture" id="architecture">
      <h2>From question to evidence</h2>
      <p>Follow a supported request through the public analyst. Each step opens its implementation.</p>
      <ol>${architecture
        .map(
          ([
            glyph,
            title,
            text,
            path,
          ]) => `<li><a href="https://github.com/JASHD12/datapilot/blob/main/${path}" target="_blank" rel="noopener noreferrer">
        <span class="case-icon">${icon(glyph)}</span><strong>${title} <span
          aria-hidden="true">↗</span></strong><span>${text}</span></a></li>`,
        )
        .join('')}</ol>
      <p class="case-summary">The public analyst reads historical Olist results. The local workbench can train models on
        private data. The two workspaces stay separate.</p>
    </section>
    <section class="case-section" id="contribution" tabindex="-1">
      <div class="eyebrow">My contribution</div>
      <h2>Design decisions and trade-offs</h2>
      <p>DataPilot is an independent educational project by Jashdeep Singh. AI tools assisted with implementation,
        evaluation fixtures, tests and documentation.</p>
      ${options(
        'view',
        'Choose an engineering perspective',
        Object.entries(pathsByRole).map(([id, path]) => [id, path.title]),
      )}
      <article class="case-role" aria-labelledby="case-question">
        <div class="case-metric"><strong>${esc(role.finding)}</strong><span>${esc(role.unit)}</span>
          <a href="https://github.com/JASHD12/datapilot/blob/main/${role.report}" target="_blank"
            rel="noopener noreferrer">Read the evidence ↗</a></div>
        <div class="case-detail">
          <h3 id="case-question">${esc(role.question)}</h3>
          <p>${esc(role.decision)}</p><p>${esc(role.result)}</p>
          <h4>Limit and next experiment</h4><p>${esc(role.limit)}</p>
          <div class="page-actions"><a class="button primary" href="${role.demo[0]}">${esc(role.demo[1])} →</a>
            ${studyDoc(...role.source)}${studyDoc(role.test, 'Tests')}</div>
        </div>
      </article>
    </section>
    <section class="case-footer">
      <div><h2>Run and verify</h2><p>Inspect the evaluation rules, automated checks and deployment procedure.</p>
      <div class="page-actions">${studyDoc('docs/WALKTHROUGH.md', 'Walkthrough')}${studyDoc(
        '.github/workflows/ci.yml',
        'CI checks',
      )}${studyDoc('docs/RUNBOOK.md', 'Runbook')}</div></div>
      <div><h2>Contact</h2><p>Jashdeep Singh</p><div class="page-actions"><a class="button"
        href="mailto:jashdeep188@gmail.com">Email</a><a class="button" href="https://huggingface.co/Jash700" target="_blank"
  rel="noopener noreferrer">Hugging Face ↗</a></div></div>
    </section>
    <p class="source-attribution">Original data · <a href="${datasetUrl}" target="_blank"
      rel="noopener noreferrer">Olist Brazilian e-commerce ↗</a> · 2016–2018 · CC BY-NC-SA 4.0. Independent of Olist.</p>`
  );
}

let reveal = true;
window.addEventListener('hashchange', () => (reveal = true));

export const views = {project};

/** A link to one perspective opens at the contribution. Changing the perspective in place does not scroll. */
export function opened() {
  if (reveal && location.hash.includes('?view=')) requestAnimationFrame(() => revealResult('contribution'));
  reveal = false;
}
