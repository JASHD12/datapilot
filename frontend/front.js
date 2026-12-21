/** The role cards and demo buttons of the first screen. The markup is static, in index.html. */
import {$, $$, nearest, waitFor} from './ui.js?v=0.7.0-5dde1bb4';

const ready = '.dp-queue-panel:not([aria-busy])';
/** Each demo presses a control that is on the page, then shows its result. */
const demos = {
  refusal: {
    after: '.dp-suggestions button:enabled',
    press: '[data-attack="5"]',
    show: '.dp-question',
    open: '.dp-break',
  },
  rankings: {after: ready, press: '[data-count="80"]', show: '.dp-queue-panel'},
  budget: {after: ready, press: '[data-count="20"]', show: '.dp-queue-panel'},
};

/** Open one role card, or close all without a role. */
export function showRole(role) {
  for (const link of $$('[data-role]')) {
    const open = link.dataset.role === role;
    link.setAttribute('aria-expanded', String(open));
    $('#role-' + link.dataset.role).classList.toggle('open', open);
  }
}

async function runDemo({after, press, show, open}) {
  if (!(await waitFor(after))) return;
  if (open) $(open).open = true;
  $(press).click();
  $(show).scrollIntoView({block: 'start'});
  $(show).focus({preventScroll: true});
}

/** @param {() => import('./types.d.ts').SiteConfig} config */
export function setupFront(config) {
  $('#front').addEventListener('click', async event => {
    const link = nearest(event, '[data-role]');
    if (link && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
      event.preventDefault();
      const role = link.getAttribute('aria-expanded') === 'true' ? '' : link.dataset.role;
      showRole(role);
      // The address names the open card, so it can be sent to someone.
      const query = new URLSearchParams(location.hash.split('?')[1]);
      query.delete('role');
      if (role) query.set('role', role);
      history.replaceState(null, '', `#analyst${query.size ? '?' + query : ''}`);
    }
    const demo = nearest(event, '[data-demo]');
    if (demo) runDemo(demos[demo.dataset.demo]);
    if (nearest(event, '.dp-tour-start')) (await import('./tour.js?v=0.7.0-5dde1bb4')).startTour({config: config()});
  });
}
