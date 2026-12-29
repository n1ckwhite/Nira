(() => {
  const root = document.documentElement;
  const mobile = matchMedia("(max-width: 768px)");
  root.classList.add("js");
  try {
    if (localStorage.getItem("nira.theme") === "dark") root.dataset.theme = "dark";
  } catch { /* Storage may be disabled. */ }

  function syncControls() {
    const theme = document.querySelector("[data-theme-toggle]");
    if (!theme) return;
    theme.textContent = root.dataset.theme === "dark" ? "Светлая тема" : "Тёмная тема";
    const expanded = mobile.matches === root.classList.contains("menu-toggled");
    document.querySelector(".menu").setAttribute("aria-expanded", String(expanded));
  }

  function closeMobileMenu() {
    if (mobile.matches) root.classList.remove("menu-toggled");
    syncControls();
  }

  document.addEventListener("DOMContentLoaded", syncControls);
  mobile.addEventListener("change", () => {
    root.classList.remove("menu-toggled");
    syncControls();
  });
  document.addEventListener("click", event => {
    if (event.target.closest(".menu")) {
      root.classList.toggle("menu-toggled");
      syncControls();
    }
    if (event.target.closest("[data-theme-toggle]")) {
      root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
      try { localStorage.setItem("nira.theme", root.dataset.theme); } catch { /* Session only. */ }
      syncControls();
    }
  });

  function showError() {
    const alert = document.createElement("p");
    alert.setAttribute("role", "alert");
    alert.textContent = "Не удалось загрузить данные. Проверьте соединение и обновите страницу.";
    document.querySelector("#feedback").replaceChildren(alert);
  }

  document.addEventListener("htmx:beforeRequest", () => {
    document.querySelector("#feedback").replaceChildren();
  });
  document.addEventListener("htmx:beforeSwap", event => {
    const { xhr } = event.detail;
    if ([403, 404, 409, 413, 415, 422].includes(xhr.status) &&
        xhr.getResponseHeader("Content-Type")?.startsWith("text/html")) {
      event.detail.shouldSwap = true;
      event.detail.isError = false;
    }
  });
  for (const name of ["responseError", "sendError", "timeout", "swapError"]) {
    document.addEventListener("htmx:" + name, showError);
  }
  document.addEventListener("htmx:historyRestore", closeMobileMenu);
  document.addEventListener("htmx:historyCacheMissLoadError", showError);
  let scrollLeft = 0;
  const listContainer = () => document.querySelector(".board") ||
    document.querySelector(".backlog-table")?.parentElement;
  document.addEventListener("htmx:beforeSwap", () => {
    scrollLeft = listContainer()?.scrollLeft || 0;
  });
  document.addEventListener("htmx:afterSettle", event => {
    if (event.detail.target?.id !== "workspace") return;
    closeMobileMenu();
    const drawer = document.querySelector(".issue-drawer");
    if (drawer) {
      const list = listContainer();
      if (list) list.scrollLeft = scrollLeft;
      const link = document.querySelector(`[data-issue="${drawer.dataset.number}"]`);
      drawer.querySelector("[data-close-drawer]").onclick = () => drawer.close();
      drawer.onclose = () => {
        drawer.remove();
        (link || document.querySelector("main")).focus();
      };
      drawer.showModal();
      drawer.querySelector("[role=alert]")?.scrollIntoView({block: "center"});
      return;
    }
    const invalid = document.querySelector("label [role=alert]")?.previousElementSibling;
    (invalid || document.querySelector("[data-board-focus]") || document.querySelector("main")).focus();
  });
})();
