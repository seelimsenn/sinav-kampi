// The light or the dark view: the system's, until the student chooses the other one.
(() => {
  const root = document.documentElement;
  const system = matchMedia("(prefers-color-scheme: dark)");
  const stored = () => localStorage.getItem("theme");
  const dark = () => (stored() ? stored() === "dark" : system.matches);
  const apply = () => {
    if (stored()) root.dataset.theme = stored();
    else delete root.dataset.theme;
  };
  window.theme = {
    dark,
    toggle() {
      const next = dark() ? "light" : "dark";
      // Choosing what the system shows anyway means following the system again.
      if ((next === "dark") === system.matches) localStorage.removeItem("theme");
      else localStorage.setItem("theme", next);
      apply();
    },
    onSystem: (run) => system.addEventListener("change", run),
  };
  apply();
})();
