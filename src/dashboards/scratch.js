import * as Plot from "@observablehq/plot";
import { el, renderZoomFrame } from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { buildHash, navigate } from "../router.js";
import { getLabColor, getPlotTheme, normalizeLab, plotStyle } from "../theme.js";

/**
 * Unlisted scratch dashboards live here (or in separate files imported below).
 * Accessible by direct URL (#scratch/<id>) and via the subtle footer "Scratch" index link.
 * Intentionally excluded from the main top navigation bar.
 */

const SCRATCH_PAGES = [
  {
    id: "example-sandbox",
    title: "ECI Release Cadence by Lab (Example Scratch)",
    date: "2026-12-13",
    note: "Template demonstrating a minimal unlisted scratch analysis reusing /datasets/eci-frontier/models.csv.",
    async render(container) {
      const [meta, raw] = await Promise.all([
        getMeta("eci-frontier"),
        loadCsv("eci-frontier", "models.csv", (r) => ({
          model: r.model,
          lab: normalizeLab(r.lab),
          date: new Date(r.date + "T00:00:00Z"),
          year: Number(r.date.slice(0, 4)),
          eci: Number(r.eci),
        })),
      ]);

      const zoom = renderZoomFrame({
        title: "Scratch: ECI-Evaluated Model Releases per Year by Lab",
        subtitle: "Quick exploratory count of models in Epoch's ECI snapshot grouped by release year and lab.",
        datasetId: "eci-frontier",
        primaryFile: "models.csv",
        meta,
        backAction: { label: "Scratch index", onClick: () => navigate("scratch") },
        renderPlot: (width) => {
          const theme = getPlotTheme();
          return Plot.plot({
            width,
            height: 360,
            marginLeft: 56,
            marginRight: 18,
            marginTop: 18,
            marginBottom: 38,
            style: plotStyle(),
            x: { label: "Release year", labelAnchor: "center", tickFormat: "d" },
            y: { label: "Models in ECI dataset", labelAnchor: "center" },
            marks: [
              Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
              Plot.barY(
                raw,
                Plot.groupX(
                  { y: "count" },
                  {
                    x: "year",
                    fill: (d) => getLabColor(d.lab),
                    tip: true,
                    title: (d) => `${d.lab} (${d.year})`,
                  }
                )
              ),
            ],
          });
        },
      });
      container.appendChild(zoom.element);
    },
  },
];

export const SCRATCH_COUNT = SCRATCH_PAGES.length;

export async function renderScratchView(container, slug, params) {
  container.appendChild(
    el(
      "div",
      { class: "scratch-banner" },
      el("span", {}, "Scratch area — unlisted, unpolished analyses. Accessible by direct URL without cluttering main dashboards."),
      slug ? el("a", { href: buildHash("scratch") }, "All scratch views") : null
    )
  );

  if (!slug) {
    container.appendChild(
      el(
        "div",
        { class: "page-header" },
        el(
          "div",
          {},
          el("h1", {}, "Scratch Dashboards"),
          el("p", { class: "page-desc" }, "Quick exploratory views stored in src/dashboards/scratch.js. Shareable via direct #scratch/<id> deep links.")
        )
      )
    );
    container.appendChild(
      el(
        "div",
        { class: "data-table-wrap" },
        el(
          "table",
          { class: "data-table" },
          el(
            "thead",
            {},
            el("tr", {}, el("th", {}, "ID"), el("th", {}, "Title"), el("th", {}, "Date"), el("th", {}, "Notes"))
          ),
          el(
            "tbody",
            {},
            SCRATCH_PAGES.map((p) =>
              el(
                "tr",
                {},
                el("td", {}, el("a", { href: buildHash("scratch", p.id), style: { fontFamily: "var(--font-mono)" } }, p.id)),
                el("td", {}, p.title),
                el("td", { style: { fontFamily: "var(--font-mono)", whiteSpace: "nowrap" } }, p.date),
                el("td", { style: { color: "var(--muted)" } }, p.note)
              )
            )
          )
        )
      )
    );
    return;
  }

  const page = SCRATCH_PAGES.find((p) => p.id === slug);
  if (!page) {
    container.appendChild(
      el("p", { style: { color: "var(--muted)" } }, `Unknown scratch view "${slug}". `, el("a", { href: buildHash("scratch") }, "Return to scratch index."))
    );
    return;
  }

  await page.render(container, params);
}
