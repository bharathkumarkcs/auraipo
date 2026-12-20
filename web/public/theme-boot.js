// Applies the saved light or dark theme before the page paints. Light is the default.
(function () {
  try {
    if (window.localStorage.getItem("aura_theme") === "dark") {
      document.documentElement.setAttribute("data-theme", "dark");
    }
  } catch {
    // Storage blocked: stay on the light theme.
  }
})();
