const KEY = "theme";
const DARK = "(prefers-color-scheme: dark)";

/**
 * Runs in the <head>, before the first paint: later, the page would flash in the wrong theme.
 * It follows the system, live, until the person chooses the other theme.
 */
export const THEME_SCRIPT = `(function () {
  var system = matchMedia("${DARK}");
  function apply() {
    var chosen = null;
    try { chosen = localStorage.getItem("${KEY}"); } catch (e) {}
    var dark = chosen ? chosen === "dark" : system.matches;
    document.documentElement.classList.toggle("dark", dark);
  }
  apply();
  system.addEventListener("change", apply);
})();`;

export function toggleTheme() {
  const dark = document.documentElement.classList.toggle("dark");
  try {
    // Back to what the system uses: forget the choice, and follow the system again
    if (dark === window.matchMedia(DARK).matches) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, dark ? "dark" : "light");
  } catch {
    // Storage can be blocked. The theme still changes, only until the next reload.
  }
}
