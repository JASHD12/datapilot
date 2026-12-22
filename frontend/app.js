/** Start-up, navigation, theme and routing. Each page is a module that loads when it is opened. */
import {analystOrigin} from './api-client.js?v=0.10.0-5ea342dd';
import {setupFinder} from './finder.js?v=0.10.0-5ea342dd';
import {setupFront, showRole} from './front.js?v=0.10.0-5ea342dd';
import {parseShare} from './live.js?v=0.10.0-5ea342dd';
import {labels, main, onRender, render, state} from './state.js?v=0.10.0-5ea342dd';
import {$, $$, icon, nearest} from './ui.js?v=0.10.0-5ea342dd';
import {addShortcuts, readStudyFilters, setView} from './views.js?v=0.10.0-5ea342dd';
import {
  actions,
  loadWorkspace,
  markConnection,
  setupUploads,
  showProjectConnection,
} from './workspace.js?v=0.10.0-5ea342dd';

const data = () => import('./page-data.js?v=0.10.0-5ea342dd');
const evidence = () => import('./page-evidence.js?v=0.10.0-5ea342dd');
/**
 * A page module exports `mount` to fill an element itself, or `views` with one HTML function per route.
 * With `views` it may add `actions`, `forms` and `opened`, which runs after each draw.
 */
const loaders = {
  analyst: () => import('./analyst.js?v=0.10.0-5ea342dd'),
  evaluations: () => import('./page-evaluations.js?v=0.10.0-5ea342dd'),
  demos: () => import('./demos.js?v=0.10.0-5ea342dd'),
  status: () => import('./status.js?v=0.10.0-5ea342dd'),
  project: () => import('./page-project.js?v=0.10.0-5ea342dd'),
  explore: data,
  forecast: data,
  segments: data,
  models: () => import('./page-models.js?v=0.10.0-5ea342dd'),
  reviews: evidence,
  knowledge: evidence,
  ask: evidence,
  studies: () => import('./page-studies.js?v=0.10.0-5ea342dd'),
};
/** @type {Record<string, import('./types.d.ts').Page>} */
const pages = {};
const homeTitle = document.title;
let unmount = null;

function setupNavigation() {
  $$('[data-icon]').forEach(element => (element.innerHTML = icon(element.dataset.icon)));
  const navToggle = $('#nav-toggle');
  const navigation = $('#navigation');
  $$('[data-route]', navigation).forEach(link => {
    link.title = labels[link.dataset.route] || link.textContent.trim();
  });
  // The workbench pages stay in one closed group until a visitor, or a link to one of them, opens it.
  $('#workbench-toggle').addEventListener('click', event => {
    const toggle = event.currentTarget;
    toggle.setAttribute('aria-expanded', String(toggle.getAttribute('aria-expanded') !== 'true'));
  });
  // The compact menu survives route changes and workbench renders.
  const mobile = matchMedia('(max-width: 760px)');
  const expanded = () => navToggle.getAttribute('aria-expanded') === 'true';
  const close = () => navToggle.setAttribute('aria-expanded', 'false');
  navToggle.addEventListener('click', () => {
    navToggle.setAttribute('aria-expanded', String(!expanded()));
    // Move keyboard focus into the menu, which precedes its toggle in the DOM.
    if (expanded()) ($('#workbench-links a.active') || $('#workbench-links a'))?.focus({preventScroll: true});
  });
  document.addEventListener('click', event => {
    if (!expanded() || navToggle.contains(event.target)) return;
    if (!navigation.contains(event.target) || nearest(event, 'a')) close();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && expanded()) {
      close();
      navToggle.focus();
    }
  });
  mobile.addEventListener('change', event => {
    if (!event.matches) close();
  });
  window.addEventListener('hashchange', close);
  $('.skip-link').addEventListener('click', event => {
    event.preventDefault();
    $('#main').focus();
  });
}

// Keep the user's choice on this device. The default continues following the OS.
function setupTheme() {
  const preference = $('#theme');
  const systemDark = matchMedia('(prefers-color-scheme: dark)');
  function applyTheme() {
    const dark = preference.value === 'dark' || (preference.value === 'system' && systemDark.matches);
    document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    $('meta[name=theme-color]').content = dark ? '#142138' : '#305ce8';
  }
  try {
    const saved = localStorage.getItem('datapilot-theme');
    if (['light', 'dark'].includes(saved)) preference.value = saved;
  } catch {
    /* The preference still works when storage is disabled. */
  }
  applyTheme();
  preference.addEventListener('change', () => {
    applyTheme();
    try {
      localStorage.setItem('datapilot-theme', preference.value);
    } catch {
      /* Session only. */
    }
  });
  systemDark.addEventListener('change', applyTheme);
}

function markRoute() {
  const candidate = location.hash.slice(1).split('?')[0];
  state.route = Object.hasOwn(labels, candidate) ? candidate : 'analyst';
  $('#breadcrumb-title').textContent = labels[state.route];
  document.documentElement.dataset.page = state.route;
  document.title = state.route === 'analyst' ? homeTitle : `${labels[state.route]} · DataPilot`;
  if ($(`#workbench-pages [data-route=${state.route}]`)) $('#workbench-toggle').setAttribute('aria-expanded', 'true');
  $$('[data-route]').forEach(link => {
    link.classList.toggle('active', link.dataset.route === state.route);
    link.setAttribute('aria-current', link.dataset.route === state.route ? 'page' : 'false');
  });
}

const showLoading = text => {
  main.innerHTML = `<div class="loading-state"><span class="loader"></span><p>${text}</p></div>`;
};

async function loadPage(route) {
  try {
    pages[route] = await loaders[route]();
  } catch {
    if (state.route !== route) return;
    main.innerHTML = `<div class="error-page"><h1>This page could not be loaded.</h1>
      <p>Check the connection, then reload.</p><button class="button primary" type="button">Reload</button></div>`;
    $('button', main).addEventListener('click', () => location.reload());
    return;
  }
  if (state.route === route) render();
}

/** The analyst, evaluations and status pages fill their own element until they are left. */
function mountPage(page) {
  $('#replay-banner').hidden = true;
  const share = parseShare(location.hash);
  if (state.route === 'analyst') showRole(share.role);
  if (new URLSearchParams(location.search).get('tour') === '1' && !sessionStorage.getItem('datapilot-tour-seen')) {
    sessionStorage.setItem('datapilot-tour-seen', '1');
    share.tour = true;
  }
  const controller = new AbortController();
  unmount = () => controller.abort();
  const root = document.createElement('div');
  root.className = 'dp-analyst';
  main.replaceChildren(root);
  page.mount(root, {
    indicator: $('#connection-indicator'),
    base: analystOrigin(state.config, window.location),
    config: state.config,
    signal: controller.signal,
    share,
  });
}

function draw() {
  unmount?.();
  unmount = null;
  markRoute();
  const page = pages[state.route];
  if (!page) {
    showLoading('Opening the page…');
    loadPage(state.route);
    return;
  }
  if (page.mount) {
    mountPage(page);
    return;
  }
  if (!state.workspace && state.route !== 'project') {
    showLoading('Opening your workspace…');
    loadWorkspace(() => !unmount);
    return;
  }
  if (state.workspace) markConnection();
  else showProjectConnection();
  if (state.route === 'studies') readStudyFilters();
  main.innerHTML = `<div class="workbench">${page.views[state.route]()}</div>`;
  addShortcuts();
  page.opened?.();
}

function setupEvents() {
  document.addEventListener('click', event => {
    const example = nearest(event, '[data-example-input]');
    if (example) {
      const field = $('#' + example.dataset.exampleInput);
      field.value = example.dataset.query;
      field.form.requestSubmit();
      return;
    }
    const choice = nearest(event, '[data-choice]');
    if (choice) {
      setView(choice.dataset.choice, choice.dataset.value);
      $('[data-choice][aria-pressed=true]', main)?.focus({preventScroll: true});
      return;
    }
    const target = nearest(event, '[data-action]');
    if (!target) return;
    const action = pages[state.route]?.actions?.[target.dataset.action] || actions[target.dataset.action];
    action?.(target);
  });
  document.addEventListener('submit', event => {
    const form = nearest(event, '[data-form]');
    if (!form) return;
    event.preventDefault();
    pages[state.route]?.forms?.[form.dataset.form]?.(Object.fromEntries(new FormData(form)), form);
  });
  window.addEventListener('hashchange', () => {
    render();
    $('#main').focus({preventScroll: true});
    window.scrollTo({top: 0, behavior: 'auto'});
  });
}

async function start() {
  setupNavigation();
  setupTheme();
  setupFinder();
  setupUploads();
  setupEvents();
  setupFront(() => state.config);
  onRender(draw);
  try {
    const response = await fetch('./site-config.json');
    if (response.ok) state.config = await response.json();
  } catch {
    /* The defaults work without it. */
  }
  render();
}
start();
