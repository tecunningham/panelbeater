import { el, installSingleTooltip } from "./components.js";
import { getManifest } from "./data.js";
import { DASHBOARDS, DEFAULT_DASHBOARD_ID, findDashboard } from "./dashboards/index.js";
import { renderDatasetsCatalog } from "./dashboards/datasets-catalog.js";
import { SCRATCH_COUNT, renderScratchView } from "./dashboards/scratch.js";
import { buildHash, navigate, onRouteChange, parseHash } from "./router.js";
import { REPO_GITHUB_URL } from "./theme.js";

const appEl = document.getElementById("app");
installSingleTooltip();
let currentRouteToken = 0;

function initTheme() {
  const saved = localStorage.getItem("panelbeater-theme");
  if (saved === "light" || saved === "dark") {
    document.documentElement.setAttribute("data-theme", saved);
  }
}

function getEffectiveTheme() {
  const explicit = document.documentElement.getAttribute("data-theme");
  if (explicit === "light" || explicit === "dark") return explicit;
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function toggleTheme() {
  const next = getEffectiveTheme() === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  localStorage.setItem("panelbeater-theme", next);
  renderApp(parseHash());
}

function renderTopBar(activeDashId, hasSubbar = true) {
  return el(
    "header",
    { class: hasSubbar ? "topbar" : "topbar no-subbar" },
    el(
      "div",
      { class: "topbar-inner" },
      el("a", { class: "brand", href: buildHash(DEFAULT_DASHBOARD_ID) }, "panelbeater"),
      el(
        "nav",
        { class: "dash-nav", "aria-label": "Dashboards" },
        DASHBOARDS.map((d) =>
          el(
            "a",
            {
              href: buildHash(d.id, d.defaultTab),
              "aria-current": d.id === activeDashId ? "page" : null,
            },
            d.label
          )
        )
      )
    )
  );
}

function renderSubBar(dashboard, activeTabId) {
  if (!dashboard) return null;
  return el(
    "div",
    { class: "subbar" },
    el(
      "div",
      { class: "subbar-inner" },
      el(
        "nav",
        { class: "subtabs", "aria-label": `${dashboard.label} tabs` },
        dashboard.tabs.map((t) =>
          el(
            "a",
            {
              href: buildHash(dashboard.id, t.id),
              "aria-current": t.id === activeTabId ? "page" : null,
            },
            t.label
          )
        )
      )
    )
  );
}

function renderNavShell(activeDashId, dashboard = null, activeTabId = null) {
  return el(
    "div",
    { class: "nav-shell" },
    renderTopBar(activeDashId, Boolean(dashboard)),
    renderSubBar(dashboard, activeTabId)
  );
}

function renderFooter(datasetCount) {
  const themeLabel = getEffectiveTheme() === "dark" ? "Light mode" : "Dark mode";
  return el(
    "footer",
    { class: "site-footer" },
    el(
      "div",
      { class: "site-footer-inner" },
      el("span", {}, "panelbeater"),
      el(
        "div",
        { class: "footer-links" },
        el("a", { href: buildHash("datasets") }, `Datasets (${datasetCount})`),
        el("a", { href: buildHash("scratch") }, `Scratch (${SCRATCH_COUNT})`),
        el("a", { href: REPO_GITHUB_URL, target: "_blank", rel: "noopener" }, "GitHub ↗"),
        el(
          "button",
          {
            type: "button",
            onclick: toggleTheme,
            style: {
              border: 0,
              background: "none",
              padding: 0,
              color: "inherit",
              cursor: "pointer",
              fontSize: "inherit",
            },
          },
          themeLabel
        )
      )
    )
  );
}

async function renderApp(route) {
  const token = ++currentRouteToken;

  // Forward existing RSI bookmarks, including scenario settings.
  if (route.dashboard === "rsi") {
    window.location.replace("https://elasticity-ai.github.io/rsi-dash/" + window.location.hash);
    return;
  }

  let datasetCount = "…";
  getManifest()
    .then((m) => {
      if (token !== currentRouteToken) return;
      const link = document.querySelector('.footer-links a[href="#datasets"]');
      if (link) link.textContent = `Datasets (${m.dataset_count})`;
    })
    .catch(() => {});

  // Normalize empty route to default dashboard/tab
  if (!route.dashboard) {
    const def = findDashboard(DEFAULT_DASHBOARD_ID);
    navigate(def.id, def.defaultTab);
    return;
  }

  const pageEl = el("main", { class: "page" });

  // Utility routes: #datasets and #scratch[/<slug>]
  if (route.dashboard === "datasets") {
    document.title = "Datasets · panelbeater";
    appEl.innerHTML = "";
    appEl.append(renderNavShell(""), pageEl, renderFooter(datasetCount));
    try {
      await renderDatasetsCatalog(pageEl);
    } catch (err) {
      if (token === currentRouteToken) {
        pageEl.appendChild(el("div", { class: "badge warn" }, `Error loading catalog: ${err.message}`));
      }
    }
    return;
  }

  if (route.dashboard === "scratch") {
    document.title = route.tab ? `${route.tab} · Scratch · panelbeater` : "Scratch · panelbeater";
    appEl.innerHTML = "";
    appEl.append(renderNavShell(""), pageEl, renderFooter(datasetCount));
    try {
      await renderScratchView(pageEl, route.tab, route.params);
    } catch (err) {
      if (token === currentRouteToken) {
        pageEl.appendChild(el("div", { class: "badge warn" }, `Error loading scratch view: ${err.message}`));
      }
    }
    return;
  }

  const dashboard = findDashboard(route.dashboard) || findDashboard(DEFAULT_DASHBOARD_ID);
  const tab =
    dashboard.tabs.find((t) => t.id === route.tab || (Array.isArray(t.aliases) && t.aliases.includes(route.tab))) ||
    dashboard.tabs.find((t) => t.id === dashboard.defaultTab) ||
    dashboard.tabs[0];

  document.title = `${tab.label} · ${dashboard.label} · panelbeater`;
  appEl.innerHTML = "";
  appEl.append(renderNavShell(dashboard.id, dashboard, tab.id), pageEl, renderFooter(datasetCount));

  try {
    await tab.render(pageEl, route.params);
  } catch (err) {
    if (token === currentRouteToken) {
      pageEl.innerHTML = "";
      pageEl.appendChild(el("div", { class: "badge warn" }, `Failed to render ${dashboard.id}/${tab.id}: ${err.message}`));
    }
  }
}

initTheme();
onRouteChange((route) => renderApp(route));
renderApp(parseHash());
