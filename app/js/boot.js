/* Sets the theme before first paint: the saved choice, else the system preference (dark when there is none). */
(function () {
  var saved = null, theme = 'dark';
  try { saved = window.localStorage.getItem('ladder-theme'); } catch (e) { saved = null; }
  if (saved === 'light' || saved === 'dark') theme = saved;
  else {
    try { if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches) theme = 'light'; } catch (e) { /* no matchMedia */ }
  }
  document.documentElement.setAttribute('data-theme', theme);
})();
