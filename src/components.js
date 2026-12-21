/**
 * Shared UI & chart-frame primitives for panelbeater:
 * - FacetGrid & FacetCard (small multiples, click-to-zoom)
 * - ZoomFrame (screenshot-ready figure card, PNG export, CSV download, GitHub provenance, lineage drawer)
 * - Structured clinical placeholders
 * - Interactive controls & fixed-color lab legend
 */

import { datasetFileUrl, datasetGithubUrl } from "./data.js";
import { getLabColor, getPlotTheme } from "./theme.js";
import { el } from "./dom.js";
import { renderProvenance } from "./provenance.js";

export { el };

export function renderFacetGrid(cards) {
  return el("div", { class: "facet-grid" }, cards);
}

/**
 * Faint framed container visually grouping a set of related facet cards or figure panels.
 */
export function renderFacetGroup({
  title,
  subtitle = "",
  action = null,
  gridClass = "facet-grid",
  items = [],
  footer = null,
}) {
  const headLeft = el(
    "div",
    { class: "facet-group-head-left" },
    el("span", { class: "facet-group-title" }, title),
    subtitle ? el("span", { class: "facet-group-sub" }, subtitle) : null
  );
  const head = el("div", { class: "facet-group-head" }, headLeft, action || null);
  const grid = el("div", { class: gridClass }, ...items);
  // --n (card count) lets small groups share a row on wide screens (see .facet-group in styles.css).
  const section = el("section", { class: "facet-group" }, head, grid, footer || null);
  section.style.setProperty("--n", String(Math.max(1, items.length)));
  return section;
}

/**
 * Clickable small-multiple card for facet views.
 * renderPlot(width) should return an Observable Plot SVG/figure element.
 */
export function renderFacetCard({
  title,
  subtitle = "",
  badge = "",
  badgeTone = "live",
  footerLeft = "",
  footerRight = "Zoom →",
  onClick,
  renderPlot,
}) {
  const plotHost = el("div", { class: "facet-plot" });

  const card = el(
    "article",
    {
      role: "button",
      tabindex: "0",
      class: "facet-card",
      onclick: onClick,
      onkeydown: (e) => {
        if ((e.key === "Enter" || e.key === " ") && onClick) {
          e.preventDefault();
          onClick(e);
        }
      },
    },
    el(
      "div",
      { class: "facet-head" },
      el("div", { class: "facet-title" }, title),
      badge ? el("span", { class: `badge ${badgeTone}` }, badge) : null
    ),
    subtitle ? el("div", { class: "facet-sub" }, subtitle) : null,
    plotHost,
    el(
      "div",
      { class: "facet-foot" },
      el("span", { class: "mono" }, footerLeft),
      el("span", { class: "facet-zoom-cue" }, footerRight)
    )
  );

  // Render once laid out (fallback to 320px if detached)
  requestAnimationFrame(() => {
    const w = Math.max(260, Math.floor(plotHost.clientWidth || 320));
    try {
      const svg = renderPlot(w);
      plotHost.innerHTML = "";
      if (svg) plotHost.appendChild(svg);
    } catch (err) {
      plotHost.innerHTML = "";
      plotHost.appendChild(el("span", { class: "badge warn" }, `Plot error: ${err.message}`));
    }
  });

  return card;
}

export function renderPlaceholderFacet({
  title,
  subtitle = "",
  sourceHint = "",
  targetDatasetId = "",
  chartType = "time-series",
  onClick,
}) {
  return el(
    "button",
    {
      type: "button",
      class: "facet-card is-placeholder",
      onclick: onClick,
    },
    el(
      "div",
      { class: "facet-head" },
      el("div", { class: "facet-title" }, title),
      el("span", { class: "badge placeholder" }, "placeholder")
    ),
    subtitle ? el("div", { class: "facet-sub" }, subtitle) : null,
    el(
      "div",
      { class: "placeholder-box" },
      el("div", { class: "ph-row" }, `chart: ${chartType}`),
      targetDatasetId ? el("div", { class: "ph-row" }, `dataset: /datasets/${targetDatasetId}/`) : null,
      sourceHint ? el("div", { class: "ph-row" }, `source: ${sourceHint}`) : null
    ),
    el(
      "div",
      { class: "facet-foot" },
      el("span", { class: "mono" }, targetDatasetId || "pending"),
      el("span", { class: "facet-zoom-cue" }, "Spec →")
    )
  );
}

/** Export an Observable Plot SVG wrapped with clinical title, subtitle, and provenance footer as a 2x PNG. */
async function exportFigurePng(frameEl, filenameBase, title, subtitle, provenanceLine) {
  const svg = frameEl.querySelector("svg");
  if (!svg) return;
  const theme = getPlotTheme();
  const rect = svg.getBoundingClientRect();
  const svgW = Math.max(600, Math.round(rect.width || Number(svg.getAttribute("width")) || 900));
  const svgH = Math.max(260, Math.round(rect.height || Number(svg.getAttribute("height")) || 420));

  const padX = 28;
  const headerH = subtitle ? 64 : 44;
  const footerH = 34;
  const totalW = svgW + padX * 2;
  const totalH = headerH + svgH + footerH + 12;

  const clone = svg.cloneNode(true);
  clone.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  clone.setAttribute("width", String(svgW));
  clone.setAttribute("height", String(svgH));
  // Ensure computed color carries into standalone SVG image
  clone.style.color = theme.ink;
  clone.style.fontFamily = theme.fontSans;

  const xml = new XMLSerializer().serializeToString(clone);
  const blob = new Blob([xml], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(blob);

  try {
    const img = await new Promise((resolve, reject) => {
      const i = new Image();
      i.onload = () => resolve(i);
      i.onerror = reject;
      i.src = url;
    });

    const scale = 2;
    const canvas = document.createElement("canvas");
    canvas.width = totalW * scale;
    canvas.height = totalH * scale;
    const ctx = canvas.getContext("2d");
    ctx.scale(scale, scale);

    ctx.fillStyle = theme.bg;
    ctx.fillRect(0, 0, totalW, totalH);

    ctx.fillStyle = theme.ink;
    ctx.font = `600 18px ${theme.fontSans}`;
    ctx.fillText(title, padX, 28);

    if (subtitle) {
      ctx.fillStyle = theme.muted;
      ctx.font = `400 12.5px ${theme.fontSans}`;
      ctx.fillText(subtitle.slice(0, 125), padX, 48);
    }

    ctx.drawImage(img, padX, headerH, svgW, svgH);

    ctx.strokeStyle = theme.line;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padX, headerH + svgH + 8);
    ctx.lineTo(totalW - padX, headerH + svgH + 8);
    ctx.stroke();

    ctx.fillStyle = theme.muted;
    ctx.font = `400 11px ${theme.fontSans}`;
    ctx.fillText(provenanceLine, padX, headerH + svgH + 26);

    const a = document.createElement("a");
    a.download = `${filenameBase}.png`;
    a.href = canvas.toDataURL("image/png");
    a.click();
  } finally {
    URL.revokeObjectURL(url);
  }
}

export function renderSourceQuotes(quotes = [], datasetId = "") {
  if (!quotes || !quotes.length) return null;
  return el(
    "div",
    { class: "source-quotes" },
    quotes.map((q) =>
      el(
        "blockquote",
        { class: "source-quote" },
        el("p", { class: "source-quote-text" }, `“${q.quote}”`),
        el(
          "footer",
          { class: "source-quote-cite" },
          "— ",
          q.url
            ? el("a", { href: q.url, target: "_blank", rel: "noopener" }, q.source)
            : el("span", {}, q.source),
          q.location ? ` (${q.location})` : "",
          q.archived_file && datasetId
            ? [
                " · ",
                el(
                  "a",
                  { href: datasetGithubUrl(datasetId, q.archived_file), target: "_blank", rel: "noopener" },
                  q.archived_file
                ),
              ]
            : null
        )
      )
    )
  );
}

/**
 * Sources to credit for a view. Order of preference:
 *   1. meta.series_sources[series]  (the inputs of one series in a composite dataset)
 *   2. meta.sources_note            (one plain line, when every series has its own publisher)
 *   3. meta.sources                 (each publisher of a multi-source dataset, with its own link)
 *   4. meta.source_name / meta.source_url
 */
export function sourceList(meta, series = "") {
  if (!meta) return [];
  const per = series && meta.series_sources ? meta.series_sources[series] : null;
  if (Array.isArray(per) && per.length) return per;
  if (meta.sources_note) return [{ name: meta.sources_note }];
  if (Array.isArray(meta.sources) && meta.sources.length) return meta.sources;
  return meta.source_name ? [{ name: meta.source_name, url: meta.source_url }] : [];
}

export function renderSourceLinks(list) {
  return list.map((s, i) => [
    i > 0 ? " · " : "",
    /^https?:\/\//.test(s.url || "")
      ? el("a", { href: s.url, target: "_blank", rel: "noopener" }, s.name)
      : el("span", {}, s.name),
  ]);
}

/**
 * Lineage drawer for one series of a dataset: only that series' original source, its archived
 * copy and the steps that bring it to the page. `series` = { label, sources, metric?, file?, steps? }.
 */
function renderSeriesLineageDrawer(meta, datasetId, series) {
  const ghUrl = datasetGithubUrl(datasetId);
  const row = (dt, dd) => (dd ? [el("dt", {}, dt), el("dd", {}, dd)] : null);
  return el(
    "details",
    { class: "lineage-drawer" },
    el(
      "summary",
      {},
      el("span", {}, `Data lineage · ${series.label}`),
      el("span", { class: "summary-hint" }, `as of ${meta.as_of} · expand`)
    ),
    el(
      "dl",
      { class: "lineage-grid" },
      row("Original source", renderSourceLinks(series.sources)),
      row("Metric", series.metric),
      row(
        "Archived copy",
        series.file
          ? el("a", { href: datasetGithubUrl(datasetId, series.file), target: "_blank", rel: "noopener" }, series.file)
          : null
      ),
      row("How it gets here", series.steps || meta.method),
      row(
        "Processed data",
        (meta.files || []).map((f, idx) => [
          idx > 0 ? " · " : "",
          el("a", { href: datasetFileUrl(datasetId, f.path), download: `${datasetId}-${f.path}` }, f.path),
        ])
      ),
      row("Dataset", [
        "One series of ",
        el("a", { href: ghUrl, target: "_blank", rel: "noopener" }, `/datasets/${datasetId}/`),
        ". The lineage of the whole dataset is on the tab overview.",
      ])
    )
  );
}

export function renderLineageDrawer(meta, datasetId, series = null) {
  if (!meta) return null;
  if (series && Array.isArray(series.sources) && series.sources.length) {
    return renderSeriesLineageDrawer(meta, datasetId, series);
  }
  const ghUrl = datasetGithubUrl(datasetId);
  const descParas = Array.isArray(meta.description) ? meta.description : [];
  const quotes = Array.isArray(meta.source_quotes) ? meta.source_quotes : [];
  return el(
    "details",
    { class: "lineage-drawer" },
    el(
      "summary",
      {},
      el("span", {}, `Data lineage · /datasets/${datasetId}/`),
      el("span", { class: "summary-hint" }, `as of ${meta.as_of}${quotes.length ? ` · ${quotes.length} source quote${quotes.length > 1 ? "s" : ""}` : ""} · expand`)
    ),
    descParas.length
      ? el(
          "div",
          { class: "lineage-desc" },
          descParas.map((p) => el("p", {}, p))
        )
      : null,
    quotes.length
      ? el(
          "div",
          { class: "lineage-quotes-block" },
          el("div", { class: "lineage-subhead" }, "Primary-source quotes"),
          renderSourceQuotes(quotes, datasetId)
        )
      : null,
    el(
      "dl",
      { class: "lineage-grid" },
      el("dt", {}, "Metric"),
      el("dd", {}, meta.metric),
      el("dt", {}, "Coverage"),
      el("dd", {}, `${meta.coverage} (${meta.cadence})`),
      el("dt", {}, "Upstream"),
      el(
        "dd",
        {},
        renderSourceLinks(sourceList(meta)),
        meta.upstream_repo
          ? [" · vendored via ", el("a", { href: meta.upstream_repo, target: "_blank", rel: "noopener" }, meta.upstream_repo.replace(/^https?:\/\//, ""))]
          : null
      ),
      el("dt", {}, "GitHub folder"),
      el("dd", {}, el("a", { href: ghUrl, target: "_blank", rel: "noopener" }, ghUrl.replace(/^https?:\/\//, ""))),
      el("dt", {}, "Citation"),
      el("dd", {}, meta.citation),
      el("dt", {}, "License"),
      el("dd", {}, meta.license),
      el("dt", {}, "Method"),
      el("dd", {}, meta.method),
      el("dt", {}, "Limitations"),
      el(
        "dd",
        {},
        el(
          "ul",
          {},
          (meta.limitations || []).map((l) => el("li", {}, l))
        )
      ),
      el("dt", {}, "Files"),
      el(
        "dd",
        {},
        (meta.files || []).map((f, idx) =>
          el(
            "span",
            {},
            idx > 0 ? " · " : "",
            el("a", { href: datasetFileUrl(datasetId, f.path), download: `${datasetId}-${f.path}` }, f.path),
            f.rows != null ? ` (${f.rows} rows)` : ""
          )
        )
      ),
      meta.pipeline
        ? [
            el("dt", {}, "Audit & archive"),
            el(
              "dd",
              {},
              meta.pipeline.build_script
                ? el("a", { href: datasetGithubUrl(datasetId, meta.pipeline.build_script), target: "_blank", rel: "noopener" }, meta.pipeline.build_script)
                : null,
              meta.pipeline.sources_manifest
                ? [
                    " · ",
                    el("a", { href: datasetGithubUrl(datasetId, meta.pipeline.sources_manifest), target: "_blank", rel: "noopener" }, "sources/sources.json"),
                  ]
                : null,
              (meta.pipeline.audit_artifacts || []).map((art) => [
                " · ",
                el("a", { href: datasetFileUrl(datasetId, art), target: "_blank", rel: "noopener" }, art.split("/").pop()),
              ])
            ),
          ]
        : null,
      el("dt", {}, "Used in"),
      el(
        "dd",
        {},
        (meta.dashboards || []).map((d) =>
          el("a", { href: `#${d}`, class: "badge", style: { marginRight: "6px" } }, d)
        )
      )
    )
  );
}

/**
 * Screenshot-ready zoomed figure view with controls, PNG/CSV export, deep-link copy, and provenance drawer.
 * Returns { element, redraw() } so interactive controls can trigger fast re-renders.
 */
export function renderZoomFrame({
  title,
  subtitle = "",
  datasetId = "",
  primaryFile = "data.csv",
  meta = null,
  controls = [],
  legendNode = null,
  renderPlot,
  backAction = null,
  footnote = "",
  series = "", // series name (or a function returning it): credits meta.series_sources[series]
  sources = null, // explicit [{ name, url }] for this figure; overrides the dataset credit in the bar
  provenance = null, // optional { dataset, files, intermediate } for derived series
  lineage = null, // optional { label, metric, file, steps } (or a function returning it) for the per-series drawer
}) {
  const seriesName = () => (typeof series === "function" ? series() : series);
  // Per-series drawer whenever this figure credits one series' own sources rather than the dataset's.
  const seriesLineage = () => {
    const name = seriesName();
    const own =
      Array.isArray(sources) && sources.length
        ? sources
        : name && meta && meta.series_sources && meta.series_sources[name];
    if (!own) return null;
    const extra = (typeof lineage === "function" ? lineage() : lineage) || {};
    return { label: name || title, ...extra, sources: own };
  };
  const currentSources = () =>
    Array.isArray(sources) && sources.length
      ? sources
      : sourceList(meta, typeof series === "function" ? series() : series);
  const plotHost = el("div", { class: "figure-canvas" });

  const copyBtn = el(
    "button",
    {
      type: "button",
      class: "action-btn",
      onclick: async () => {
        try {
          await navigator.clipboard.writeText(window.location.href);
          copyBtn.textContent = "Copied link";
          setTimeout(() => (copyBtn.textContent = "Copy link"), 1500);
        } catch {
          copyBtn.textContent = "Copy failed";
        }
      },
    },
    "Copy link"
  );

  const provenanceText = () =>
    meta
      ? `Source: ${currentSources().map((x) => x.name).join(" · ")} · /datasets/${datasetId}/ · As of ${meta.as_of} · panelbeater`
      : `panelbeater`;

  const sourceHost = el("span", {});
  const drawSources = () => {
    sourceHost.replaceChildren();
    for (const n of renderSourceLinks(currentSources()).flat()) sourceHost.append(n);
  };
  drawSources();

  const frameEl = el(
    "section",
    { class: "figure-frame" },
    el(
      "div",
      { class: "figure-head" },
      el("h2", {}, title),
      meta ? el("span", { class: "figure-subtitle" }, meta.unit) : null
    ),
    legendNode,
    plotHost,
    el(
      "div",
      { class: "figure-provenance" },
      el(
        "span",
        {},
        meta
          ? [
              "Source: ",
              sourceHost,
              " · ",
              el("code", {}, `/datasets/${datasetId}/`),
              ` · As of ${meta.as_of}`,
              footnote ? ` · ${footnote}` : "",
            ]
          : footnote || "panelbeater"
      ),
      el("span", { style: { fontFamily: "var(--font-mono)", fontSize: "11px" } }, "panelbeater")
    )
  );

  const pngBtn = el(
    "button",
    {
      type: "button",
      class: "action-btn",
      // Controls can change a figure's title and caption after the frame is created.
      onclick: () => exportFigurePng(
        frameEl, datasetId || "panelbeater-chart",
        frameEl.querySelector(".figure-head h2")?.textContent ?? title,
        captionNode?.textContent ?? subtitle, provenanceText()
      ),
    },
    "PNG"
  );

  const chartFile = () => typeof primaryFile === "function" ? primaryFile() : primaryFile;
  const actions = [copyBtn, pngBtn];
  if (datasetId) {
    actions.push(
      el(
        "a",
        {
          class: "action-btn",
          href: datasetFileUrl(datasetId, chartFile()),
          download: `${datasetId}-${chartFile()}`,
        },
        "CSV"
      ),
      el(
        "a",
        {
          class: "action-btn",
          href: datasetGithubUrl(datasetId),
          target: "_blank",
          rel: "noopener",
        },
        "GitHub ↗"
      )
    );
  }

  const belowBar = el(
    "div",
    { class: "zoom-chrome" },
    el(
      "div",
      { class: "zoom-chrome-left" },
      backAction
        ? el("button", { type: "button", class: "action-btn", onclick: backAction.onClick }, `← ${backAction.label}`)
        : null,
      ...(controls || [])
    ),
    el("div", { class: "zoom-actions" }, actions)
  );

  const captionNode = subtitle ? el("p", { class: "figure-caption" }, subtitle) : null;

  const shell = el(
    "div",
    { class: "zoom-shell" },
    frameEl,
    belowBar,
    captionNode
  );
  let drawer = null;
  let provenanceKey;
  const graph = el("div");
  if (meta?.pipeline && datasetId && provenance !== false) shell.appendChild(graph);
  const drawLineage = () => {
    const series = seriesLineage();
    const config = typeof provenance === "function" ? provenance() : provenance;
    const filename = chartFile();
    const key = JSON.stringify([seriesName(), series?.file, currentSources(), config, filename]);
    const csv = shell.querySelector("a[download]");
    if (csv && typeof primaryFile === "function") {
      csv.href = datasetFileUrl(datasetId, filename);
      csv.download = datasetId + "-" + filename;
    }
    if (graph.parentNode && key !== provenanceKey) {
      provenanceKey = key;
      graph.replaceChildren(renderProvenance({
        datasetId, primaryFile: filename, meta, file: series?.file, sources: currentSources(), provenance: config,
      }));
    }
    const next = renderLineageDrawer(meta, datasetId, series);
    if (!next) return;
    if (drawer) {
      next.open = drawer.open;
      drawer.replaceWith(next);
    } else {
      shell.appendChild(next);
    }
    drawer = next;
  };
  drawLineage();

  const redraw = () => {
    drawSources();
    drawLineage();
    const w = Math.max(520, Math.floor(plotHost.clientWidth || 1040));
    try {
      const svg = renderPlot(w);
      plotHost.innerHTML = "";
      if (svg) plotHost.appendChild(svg);
    } catch (err) {
      plotHost.innerHTML = "";
      plotHost.appendChild(el("div", { class: "badge warn" }, `Plot error: ${err.message}`));
    }
  };

  requestAnimationFrame(redraw);

  // Re-render smoothly on container resize
  let resizeTimer = null;
  const ro = new ResizeObserver(() => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => {
      if (document.body.contains(plotHost)) redraw();
      else ro.disconnect();
    }, 120);
  });
  ro.observe(plotHost);

  return { element: shell, redraw, drawLineage };
}

export function renderPlaceholderZoom({
  title,
  subtitle = "",
  plannedChart = "",
  sourceHint = "",
  targetDatasetId = "",
  plannedControls = [],
  notes = "",
  backAction = null,
}) {
  return el(
    "div",
    { class: "zoom-shell" },
    el(
      "section",
      { class: "figure-frame" },
      el(
        "div",
        { class: "figure-head" },
        el("h2", {}, title),
        el("span", { class: "badge placeholder" }, "placeholder")
      ),
      el(
        "div",
        { class: "placeholder-zoom-body" },
        el(
          "table",
          { class: "spec-table" },
          el(
            "tbody",
            {},
            el("tr", {}, el("th", {}, "Planned chart"), el("td", {}, plannedChart)),
            el(
              "tr",
              {},
              el("th", {}, "Target dataset"),
              el("td", {}, targetDatasetId ? el("code", {}, `/datasets/${targetDatasetId}/`) : "TBD")
            ),
            el("tr", {}, el("th", {}, "Upstream / cannibalize"), el("td", {}, sourceHint || "TBD")),
            plannedControls.length
              ? el("tr", {}, el("th", {}, "Planned controls"), el("td", {}, plannedControls.join(" · ")))
              : null,
            notes ? el("tr", {}, el("th", {}, "Notes"), el("td", {}, notes)) : null
          )
        )
      )
    ),
    backAction
      ? el(
          "div",
          { class: "zoom-chrome" },
          el("button", { type: "button", class: "action-btn", onclick: backAction.onClick }, `← ${backAction.label}`)
        )
      : null,
    subtitle ? el("p", { class: "figure-caption" }, subtitle) : null
  );
}

/** Interactive or static lab legend using fixed canonical hex colors. */
export function renderLabLegend(labs, { activeSet = null, onToggle = null } = {}) {
  return el(
    "div",
    { class: "legend-row" },
    labs.map((lab) => {
      const active = activeSet ? activeSet.has(lab) : true;
      const attrs = {
        type: "button",
        class: `legend-pill${onToggle ? "" : " is-static"}`,
        "aria-pressed": String(active),
      };
      if (onToggle) attrs.onclick = () => onToggle(lab);
      return el(
        "button",
        attrs,
        el("span", { class: "swatch", style: { background: getLabColor(lab) } }),
        lab
      );
    })
  );
}

export function segmentedControl(label, options, value, onChange) {
  const buttons = options.map((opt) => {
    const val = typeof opt === "string" ? opt : opt.value;
    const text = typeof opt === "string" ? opt : opt.label;
    return el(
      "button",
      {
        type: "button",
        "aria-pressed": String(val === value),
        onclick: () => {
          buttons.forEach((b, i) => {
            const ov = typeof options[i] === "string" ? options[i] : options[i].value;
            b.setAttribute("aria-pressed", String(ov === val));
          });
          onChange(val);
        },
      },
      text
    );
  });
  return el("div", { class: "control-group" }, label ? el("span", {}, label) : null, el("div", { class: "seg" }, buttons));
}

export function selectControl(label, options, value, onChange) {
  const sel = el(
    "select",
    {
      class: "ctrl-select",
      onchange: (e) => onChange(e.target.value),
    },
    options.map((opt) => {
      const val = typeof opt === "string" ? opt : opt.value;
      const text = typeof opt === "string" ? opt : opt.label;
      return el("option", { value: val, selected: val === value }, text);
    })
  );
  return el("label", { class: "control-group" }, label ? el("span", {}, label) : null, sel);
}

export function checkboxControl(label, checked, onChange) {
  const inp = el("input", {
    type: "checkbox",
    checked,
    onchange: (e) => onChange(e.target.checked),
  });
  return el("label", { class: "ctrl-check" }, inp, el("span", {}, label));
}

/**
 * Subtle clinical annotation strip for series-level context, breakpoints, and ranges
 * (see STYLE.md Section 4 and datasets/SCHEMA.md).
 */
export function renderAnnotationNotes(annotations = []) {
  if (!annotations || !annotations.length) return null;
  return el(
    "div",
    { class: "annot-strip" },
    annotations.map((a) => {
      const loc =
        a.scope === "point" && a.x !== undefined
          ? String(a.x)
          : a.scope === "range" && a.x1 !== undefined && a.x2 !== undefined
            ? `${a.x1}–${a.x2}`
            : "Series note";
      return el(
        "div",
        { class: "annot-item" },
        el("span", { class: "annot-tag" }, loc),
        el("strong", {}, a.label ? `${a.label}: ` : ""),
        el("span", {}, a.note || ""),
        a.source_url
          ? [
              " ",
              el("a", { href: a.source_url, target: "_blank", rel: "noopener noreferrer" }, "source ↗"),
            ]
          : null
      );
    })
  );
}

/** Collapsible inclusion-criteria box (ordered list plus optional links). */
export function renderInclusionBox({ criteria, links = [], label = "Inclusion criteria" }) {
  const items = Array.isArray(criteria) ? criteria : [criteria];
  const linkNodes = [];
  links.forEach((lnk, idx) => {
    if (idx > 0) linkNodes.push(el("span", { style: { opacity: 0.45 } }, "·"));
    if (lnk.hash) {
      linkNodes.push(
        el(
          "a",
          {
            href: lnk.hash,
            onclick: (e) => {
              e.preventDefault();
              window.location.hash = lnk.hash;
            },
          },
          lnk.label
        )
      );
    } else {
      linkNodes.push(
        el("a", { href: lnk.url, target: "_blank", rel: "noopener noreferrer" }, `${lnk.label} ↗`)
      );
    }
  });

  const listNode = el(
    "ol",
    { class: "cb-inclusion-list" },
    ...items.map((item) =>
      typeof item === "string"
        ? el("li", {}, item)
        : el("li", {}, el("strong", {}, `${item.title}: `), item.text)
    )
  );

  const metaParts = [`${items.length} ${items.length === 1 ? "criterion" : "criteria"}`];
  if (links.length) metaParts.push(`${links.length} external ${links.length === 1 ? "analysis" : "analyses"}`);

  return el(
    "details",
    { class: "cb-inclusion-box" },
    el(
      "summary",
      { class: "cb-inclusion-summary" },
      el(
        "span",
        { class: "cb-inclusion-title" },
        el("span", { class: "cb-inclusion-chevron", "aria-hidden": "true" }, "▸"),
        el("strong", {}, label),
        el("span", { class: "cb-inclusion-meta" }, `· ${metaParts.join(" · ")}`)
      ),
      el("span", { class: "cb-inclusion-hint", "aria-hidden": "true" })
    ),
    el(
      "div",
      { class: "cb-inclusion-body" },
      listNode,
      links.length
        ? el("div", { class: "cb-inclusion-links" }, el("strong", {}, "External analyses:"), ...linkNodes)
        : null
    )
  );
}

/**
 * Keep hover tooltips to one per chart, site-wide.
 *
 * Many charts give each series its own `tip: true`, and Observable Plot then
 * runs one pointer per series, so several tooltips can open at once and cover
 * each other. After every pointer move this keeps only the tooltip whose data
 * point is nearest the cursor and hides the rest. Call once at startup.
 */
export function installSingleTooltip(root = document) {
  let last = null;
  const prune = () => {
    if (!last) return;
    const { svg, x, y } = last;
    if (!svg.isConnected) return;
    const tips = Array.from(svg.querySelectorAll('g[aria-label="tip"] > g'));
    let best = null;
    let bestDist = Infinity;
    for (const g of tips) {
      g.style.display = "";
      const m = g.getScreenCTM();
      if (!m) continue;
      const d = (m.e - x) ** 2 + (m.f - y) ** 2;
      if (d < bestDist) {
        bestDist = d;
        best = g;
      }
    }
    if (tips.length > 1) for (const g of tips) if (g !== best) g.style.display = "none";
  };
  const onPointer = (event) => {
    const svg = event.target instanceof Element ? event.target.closest("svg") : null;
    if (!svg) return;
    last = { svg, x: event.clientX, y: event.clientY };
    // Plot draws most tooltips in its own pointer handler, which has already
    // run by the time the event bubbles here; faceted charts draw a frame later.
    prune();
    requestAnimationFrame(prune);
  };
  root.addEventListener("pointermove", onPointer);
  root.addEventListener("pointerenter", onPointer, true);
  root.addEventListener("pointerdown", onPointer);
}
