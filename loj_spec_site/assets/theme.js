(() => {
  const KEY = "loj-theme";
  const root = document.documentElement;
  const mq = window.matchMedia("(prefers-color-scheme: dark)");

  function stored() {
    try {
      const value = localStorage.getItem(KEY);
      return value === "dark" || value === "light" ? value : null;
    } catch (e) {
      return null;
    }
  }

  function save(mode) {
    try {
      localStorage.setItem(KEY, mode);
    } catch (e) {
    }
  }

  function apply(mode) {
    if (mode) {
      root.setAttribute("data-theme", mode);
    } else {
      root.removeAttribute("data-theme");
    }
  }

  function isDark() {
    const mode = stored();
    return mode ? mode === "dark" : mq.matches;
  }

  function state(button) {
    const dark = isDark();
    button.setAttribute("aria-pressed", String(dark));
    button.setAttribute("aria-label", `テーマ：${dark ? "ライトにする" : "ダークにする"}`);
  }

  function connect(button) {
    if (!button || button.dataset.themeConnected) return;
    button.dataset.themeConnected = "";
    state(button);
    button.addEventListener("click", () => {
      save(isDark() ? "light" : "dark");
      apply(stored());
      state(button);
    });
  }

  function connectAll() {
    document.querySelectorAll(".theme").forEach(connect);
  }

  root.setAttribute("data-js", "");
  apply(stored());
  window.lojTheme = { connect, connectAll };

  if (!window.lojThemeWatchedSystem) {
    window.lojThemeWatchedSystem = true;
    mq.addEventListener("change", () => {
      if (!stored()) {
        connectAll();
        document.querySelectorAll(".theme").forEach(state);
      }
    });
  }

  if (!window.lojThemeWatchedStorage) {
    window.lojThemeWatchedStorage = true;
    window.addEventListener("storage", (event) => {
      if (event.key !== KEY) return;
      apply(stored());
      connectAll();
      document.querySelectorAll(".theme").forEach(state);
    });
  }

  connectAll();
})();
