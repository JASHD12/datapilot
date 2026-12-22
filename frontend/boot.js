/** Runs before the first paint: mark the route and the theme, so nothing flashes or moves later. */
document.documentElement.dataset.page = location.hash.slice(1).split('?')[0] || 'analyst';
try {
  const theme = localStorage.getItem('datapilot-theme');
  const dark = theme === 'dark' || (theme !== 'light' && matchMedia('(prefers-color-scheme: dark)').matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
} catch {
  /* app.js sets the theme when storage is blocked. */
}
