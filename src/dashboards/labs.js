import * as Plot from "@observablehq/plot";
import {
  checkboxControl,
  el,
  renderFacetCard,
  renderFacetGrid,
  renderPlaceholderFacet,
  renderZoomFrame,
  segmentedControl,
} from "../components.js";
import { getMeta, loadCsv } from "../data.js";
import { navigate, replaceParams } from "../router.js";
import { PRIMARY_LABS, getLabColor, getPlotTheme, labSlug, normalizeLab, plotStyle } from "../theme.js";

function parseModelRow(r) {
  return {
    model: r.model,
    lab: normalizeLab(r.lab),
    date: new Date(r.date + "T00:00:00Z"),
    dateStr: r.date,
    eci: Number(r.eci),
    eci_lo: Number(r.eci_lo),
    eci_hi: Number(r.eci_hi),
  };
}

function frontierOf(rows) {
  const out = [];
  let best = -Infinity;
  for (const r of [...rows].sort((a, b) => a.date - b.date)) {
    if (r.eci > best) {
      best = r.eci;
      out.push(r);
    }
  }
  return out;
}

async function renderLabsOverview(container) {
  const models = await loadCsv("eci-frontier", "models.csv", parseModelRow);
  const globalFrontier = frontierOf(models);
  const xDomain = [new Date("2023-01-01T00:00:00Z"), new Date("2026-12-01T00:00:00Z")];
  const yDomain = [75, 182];

  const cards = PRIMARY_LABS.map((lab) => {
    const labRows = models.filter((m) => m.lab === lab);
    const labFront = frontierOf(labRows);
    const latest = labFront[labFront.length - 1];
    const color = getLabColor(lab);

    return renderFacetCard({
      title: lab,
      subtitle: `${labRows.length} models · frontier ${latest ? latest.eci.toFixed(1) : "—"} ECI (${latest ? latest.model : ""})`,
      badge: "live · shared",
      badgeTone: "live",
      footerLeft: "eci-frontier (shared)",
      footerRight: "Lab subtab →",
      onClick: () => navigate("labs", labSlug(lab)),
      renderPlot: (width) => {
        const theme = getPlotTheme();
        return Plot.plot({
          width,
          height: 160,
          marginLeft: 34,
          marginRight: 10,
          marginTop: 10,
          marginBottom: 26,
          style: plotStyle(true),
          x: { type: "utc", domain: xDomain, label: null, ticks: 4 },
          y: { domain: yDomain, label: null, ticks: 4 },
          marks: [
            Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.65 }),
            Plot.line(globalFrontier, {
              x: "date",
              y: "eci",
              stroke: theme.muted,
              strokeDasharray: "3,3",
              strokeWidth: 1.2,
              strokeOpacity: 0.65,
              curve: "step-after",
            }),
            Plot.line(labFront, {
              x: "date",
              y: "eci",
              stroke: color,
              strokeWidth: 2,
              curve: "step-after",
            }),
            Plot.dot(labRows, {
              x: "date",
              y: "eci",
              fill: color,
              r: 2.6,
              fillOpacity: 0.78,
            }),
          ],
        });
      },
    });
  });

  container.appendChild(
    el("div", { class: "facet-section-title" }, "Per-lab ECI frontier vs global frontier (reusing /datasets/eci-frontier/)")
  );
  container.appendChild(renderFacetGrid(cards));
}

function makeLabTabRenderer(labName) {
  return async function renderLabTab(container, params) {
    const [meta, models] = await Promise.all([
      getMeta("eci-frontier"),
      loadCsv("eci-frontier", "models.csv", parseModelRow),
    ]);

    const state = {
      from: ["2023", "2024", "2025"].includes(params.from) ? params.from : "2023",
      showGlobal: params.global !== "0",
      showCi: params.ci === "1",
    };
    let redrawFn = () => {};
    const sync = () => {
      replaceParams({
        from: state.from === "2023" ? "" : state.from,
        global: state.showGlobal ? "" : "0",
        ci: state.showCi ? "1" : "",
      });
      redrawFn();
    };

    const color = getLabColor(labName);
    const legendNode = el(
      "div",
      { class: "legend-row" },
      el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: color } }), `${labName} models & frontier`),
      el("span", { class: "legend-pill is-static" }, el("span", { class: "swatch", style: { background: "#9aa3b5" } }), "Industry frontier (reference)")
    );

    const zoom = renderZoomFrame({
      title: `${labName} — Capability Frontier (ECI)`,
      subtitle: `Released models from ${labName} plotted against the industry-wide ECI frontier (shared dataset /datasets/eci-frontier/).`,
      datasetId: "eci-frontier",
      primaryFile: "models.csv",
      meta,
      legendNode,
      backAction: { label: "All Labs", onClick: () => navigate("labs", "overview") },
      controls: [
        segmentedControl(
          "From",
          [
            { value: "2023", label: "2023+" },
            { value: "2024", label: "2024+" },
            { value: "2025", label: "2025+" },
          ],
          state.from,
          (v) => {
            state.from = v;
            sync();
          }
        ),
        checkboxControl("Show industry frontier", state.showGlobal, (v) => {
          state.showGlobal = v;
          sync();
        }),
        checkboxControl("90% CI bars", state.showCi, (v) => {
          state.showCi = v;
          sync();
        }),
      ],
      renderPlot: (width) => {
        const theme = getPlotTheme();
        const minDate = new Date(`${state.from}-01-01T00:00:00Z`);
        const allFiltered = models.filter((m) => m.date >= minDate);
        const labRows = allFiltered.filter((m) => m.lab === labName);
        const labFront = frontierOf(labRows);
        const globalFront = frontierOf(allFiltered);

        const marks = [
          Plot.gridY({ stroke: theme.grid, strokeOpacity: 0.7 }),
          Plot.gridX({ stroke: theme.grid, strokeOpacity: 0.45 }),
        ];
        if (state.showGlobal) {
          marks.push(
            Plot.line(globalFront, {
              x: "date",
              y: "eci",
              stroke: theme.muted,
              strokeDasharray: "4,4",
              strokeWidth: 1.5,
              curve: "step-after",
            })
          );
        }
        if (state.showCi) {
          marks.push(
            Plot.link(labRows, {
              x1: "date",
              x2: "date",
              y1: "eci_lo",
              y2: "eci_hi",
              stroke: color,
              strokeOpacity: 0.45,
              strokeWidth: 1.5,
            })
          );
        }
        marks.push(
          Plot.line(labFront, {
            x: "date",
            y: "eci",
            stroke: color,
            strokeWidth: 2.2,
            curve: "step-after",
          }),
          Plot.dot(labRows, {
            x: "date",
            y: "eci",
            fill: color,
            stroke: theme.bg,
            strokeWidth: 0.9,
            r: 4.5,
            tip: true,
            title: (d) => `${d.model}\nDate: ${d.dateStr}\nECI: ${d.eci.toFixed(1)} (${d.eci_lo.toFixed(1)}–${d.eci_hi.toFixed(1)})`,
          })
        );

        return Plot.plot({
          width,
          height: 380,
          marginLeft: 50,
          marginRight: 20,
          marginTop: 16,
          marginBottom: 36,
          style: plotStyle(),
          x: { type: "utc", label: "Release date" },
          y: { label: "ECI score" },
          marks,
        });
      },
    });

    redrawFn = zoom.redraw;
    container.appendChild(zoom.element);

    const slug = labSlug(labName);
    container.appendChild(el("div", { class: "facet-section-title" }, `${labName} — AI R&D parameter series (Stage 2 placeholders)`));
    container.appendChild(
      renderFacetGrid([
        renderPlaceholderFacet({
          title: "AI R&D speedup & internal automation",
          subtitle: "System-card AI R&D evals & self-reported coding/research speedup",
          chartType: "time-series",
          targetDatasetId: `labs-${slug}-rnd`,
          sourceHint: "ai-rnd-benchmarks / tom-dashboard",
        }),
        renderPlaceholderFacet({
          title: "Training compute frontier (FLOPs)",
          subtitle: "Estimated training compute of flagship models over time",
          chartType: "log time-series",
          targetDatasetId: `labs-${slug}-compute`,
          sourceHint: "Epoch Notable Models / tom-dashboard",
        }),
        renderPlaceholderFacet({
          title: "Research staff & compute per researcher",
          subtitle: "Headcount, cluster capacity (H100-eq), and capex allocation",
          chartType: "time-series",
          targetDatasetId: `labs-${slug}-resources`,
          sourceHint: "open-labs / tom-dashboard",
        }),
      ])
    );
  };
}

export const labsDashboard = {
  id: "labs",
  label: "Labs",
  description: "Per-lab time-series for capability frontiers and AI R&D parameters using fixed lab hex colors.",
  defaultTab: "overview",
  tabs: [
    { id: "overview", label: "Overview", kind: "facet", render: renderLabsOverview },
    ...PRIMARY_LABS.map((lab) => ({
      id: labSlug(lab),
      label: lab,
      kind: "zoom",
      render: makeLabTabRenderer(lab),
    })),
  ],
};
