/**
 * Hash-based deep-linking router for GitHub Pages.
 * Format: #<dashboard>/<tab>?k=v&k2=v2
 * Examples:
 *   #benchmarks/eci?labs=OpenAI,Anthropic&from=2024
 *   #curve-bending/overview?zoom=cyber-curl
 *   #scratch/example-sandbox
 *   #datasets
 */

export function parseHash(hashStr = window.location.hash) {
  const raw = (hashStr || "").replace(/^#\/?/, "");
  const [pathPart, queryPart = ""] = raw.split("?");
  const segments = pathPart ? pathPart.split("/").filter(Boolean) : [];
  const params = {};
  if (queryPart) {
    const sp = new URLSearchParams(queryPart);
    for (const [k, v] of sp.entries()) {
      params[k] = v;
    }
  }
  return {
    dashboard: segments[0] || "",
    tab: segments[1] || "",
    params,
  };
}

export function buildHash(dashboard, tab = "", params = {}) {
  const cleanDash = encodeURIComponent(dashboard);
  const path = tab ? `#${cleanDash}/${encodeURIComponent(tab)}` : `#${cleanDash}`;
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params || {})) {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  }
  const qs = sp.toString();
  return qs ? `${path}?${qs}` : path;
}

export function navigate(dashboard, tab = "", params = {}) {
  const next = buildHash(dashboard, tab, params);
  if (window.location.hash !== next) {
    window.location.hash = next;
  }
}

/** Update query params in-place without adding browser history entries or triggering full reroute. */
export function replaceParams(updates) {
  const cur = parseHash();
  const merged = { ...cur.params };
  for (const [k, v] of Object.entries(updates)) {
    if (v === undefined || v === null || v === "") {
      delete merged[k];
    } else {
      merged[k] = String(v);
    }
  }
  const next = buildHash(cur.dashboard, cur.tab, merged);
  if (window.location.hash !== next) {
    history.replaceState(null, "", next);
  }
}

export function onRouteChange(callback) {
  const handler = () => callback(parseHash());
  window.addEventListener("hashchange", handler);
  return () => window.removeEventListener("hashchange", handler);
}
