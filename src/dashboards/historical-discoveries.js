import * as Plot from "@observablehq/plot";
import {
  el, renderFacetCard, renderFacetGroup, renderInclusionBox, renderLineageDrawer,
  renderSourceLinks, renderZoomFrame,
} from "../components.js";
import { datasetFileUrl, getMeta, loadCsv } from "../data.js";
import { navigate } from "../router.js";
import { getPlotTheme, plotStyle, SERIES_COLORS } from "../theme.js";

const ID = "historical-discoveries";
const number = (n) => Number(n).toLocaleString("en-US");
const series = [
  {
    key: "papyri",
    title: "The Oxyrhynchus Papyri",
    metric: "Numbered entries published",
    date: "Publication year",
    subtitle: "Numbered entries per year · line shows the trailing five-year mean",
    badge: "Publication proxy",
    file: "sources/sources.json",
    steps: "Check volumes 66–89 for continuous numbering. Sum each volume’s inclusive range by publication year from 2000. Average five complete years at a time.",
    caption: "The annual average fell from 54.8 entries in 2016–2020 to 30 in 2021–2025. Editors publish entries in batches. These include fragments, copies of known works and even drawings. A zero means no volume appeared that year. The line averages five complete years, including zeros. The outlined bar shows the provisional 2026 count.",
  },
  {
    key: "treasure",
    title: "Reported treasure cases",
    metric: "Cases reported",
    date: "Year",
    subtitle: "Cases per year in England, Wales and Northern Ireland",
    badge: "Historical excerpt",
    file: "sources/treasure/dcms.xlsx",
    steps: "Read the totals in DCMS Table A and verify the sum across the three countries. Table C gives the discovery method for 2015.",
    caption: "One case can cover an entire hoard. Metal detecting accounted for 967 of the 1,005 cases in 2015. The outlined 2016 bar is the provisional figure in this release. Later years are unavailable here, so this excerpt cannot establish a recent change in pace.",
  },
];

function annualPlot(s, rows, width, compact) {
  const theme = getPlotTheme();
  const papyri = s.key === "papyri";
  const ticks = papyri ? [2000, 2005, 2010, 2015, 2020, 2026] : rows.map(r => r.year);
  const bars = { x1: r => r.year - 0.34, x2: r => r.year + 0.34, y1: 0, y2: "value" };
  const provisional = rows.filter(r => r.status === "provisional");
  const tip = r => [
    r.year + (r.status === "provisional" ? " · provisional" : ""),
    number(r.value) + (papyri ? " entries" : " cases"),
    papyri ? r.volumes.replace(" · ", "\n") :
      `England ${number(r.england)}\nWales ${r.wales}\nNorthern Ireland ${r.northern_ireland}`,
    r.mean_5y && `Five-year mean ${r.mean_5y}`,
  ].filter(Boolean).join("\n");
  return Plot.plot({
    width, height: compact ? 185 : 385, style: plotStyle(compact),
    ariaLabel: `${s.title} · ${s.metric} by year`,
    marginLeft: compact ? 38 : 68, marginBottom: compact ? 26 : 44,
    marginRight: 16, marginTop: 18,
    x: {
      domain: [rows[0].year - 0.65, rows.at(-1).year + 0.65], ticks, tickFormat: String,
      label: compact ? null : s.date, labelAnchor: "center",
    },
    y: { zero: true, nice: true, grid: true, ticks: compact ? 4 : 6,
      label: compact ? null : s.metric, labelAnchor: "center" },
    marks: [
      papyri && Plot.rectX([{ x1: 2025.5, x2: 2026.5 }], {
        x1: "x1", x2: "x2", fill: SERIES_COLORS.ai, fillOpacity: 0.1,
      }),
      Plot.rect(rows.filter(r => r.status !== "provisional"), {
        ...bars, fill: theme.accent, fillOpacity: 0.68,
      }),
      Plot.rect(provisional, { ...bars, fill: "none", strokeWidth: 1.7,
        stroke: papyri ? SERIES_COLORS.ai : theme.accent }),
      Plot.ruleY([0], { stroke: theme.muted }),
      papyri && Plot.lineY(rows.filter(r => r.mean_5y), {
        x: "year", y: r => Number(r.mean_5y), stroke: theme.ink, strokeWidth: 2,
      }),
      !papyri && Plot.text(rows, { x: "year", y: "value", text: r => number(r.value), dy: -8 }),
      Plot.tip(rows, Plot.pointerX({ x: "year", y: "value", title: tip, fill: theme.bg })),
    ].filter(Boolean),
  });
}

function ledger(papyri, rows) {
  const headers = papyri
    ? ["Volume", "Year", "Item numbers", "Entries", "Section labelled new"]
    : ["Year", "England", "Wales", "Northern Ireland", "Cases", "Status"];
  const cells = r => papyri ? [
    el("a", { href: datasetFileUrl(ID, "sources/oxyrhynchus/" + r.source), target: "_blank", rel: "noopener" }, r.volume),
    r.year, `${r.first}–${r.last}`, r.last - r.first + 1, r.new_text_section ? `${r.new_text_entries} in “${r.new_text_section}”` : "—",
  ] : [r.year, number(r.england), r.wales, r.northern_ireland, number(r.cases), r.status];
  const classified = rows.filter(r => r.new_text_section);
  const newEntries = classified.reduce((sum, r) => sum + Number(r.new_text_entries), 0);
  return el("details", { class: "lineage-drawer history-ledger" },
    el("summary", {}, papyri ? "Volumes and new texts" : "Cases by country",
      el("span", { class: "summary-hint" }, papyri ? `${rows.length} volumes` : "DCMS Table A")),
    papyri && el("p", {},
      `The editors list ${newEntries} entries in sections labelled “New” across ${classified.length} volumes. A dash means the record gives no comparable count. Volume numbers link to the source records. `,
      el("a", { href: datasetFileUrl(ID, "volumes.csv"), download: "volumes.csv" }, "Download volumes CSV")),
    el("div", { class: "data-table-wrap" },
      el("table", { class: "data-table" },
        el("thead", {}, el("tr", {}, headers.map(h => el("th", { scope: "col" }, h)))),
        el("tbody", {}, rows.map(r => el("tr", {}, cells(r).map(c => el("td", {}, c))))))));
}

function caseStudy(title, date, result, caveat, sources) {
  return el("article", { class: "history-study" },
    el("div", { class: "facet-head" }, el("h3", { class: "facet-title" }, title), el("span", {}, date)),
    el("p", {}, result),
    el("p", { class: "facet-sub" }, caveat),
    el("div", { class: "facet-foot" }, el("span", {}, renderSourceLinks(sources))));
}

export async function renderHistoricalDiscoveriesTab(container, params) {
  const selected = series.find(s => s.key === params?.series);
  const shown = selected ? [selected] : series;
  const needVolumes = !selected || selected.key === "papyri";
  const [meta, volumes, ...tables] = await Promise.all([
    getMeta(ID),
    needVolumes ? loadCsv(ID, "volumes.csv") : Promise.resolve([]),
    ...shown.map(s => loadCsv(ID, s.key + ".csv", r => ({
      ...r, year: Number(r.year), value: Number(r.entries ?? r.cases),
    }))),
  ]);
  if (!container.isConnected) return;

  if (selected) {
    const s = selected;
    const papyri = s.key === "papyri";
    const rows = tables[0];
    const detail = papyri ? volumes : rows;
    const zoom = renderZoomFrame({
      title: papyri ? s.title : "Treasure cases in England, Wales and Northern Ireland",
      subtitle: s.caption, datasetId: ID, primaryFile: s.key + ".csv",
      meta: { ...meta, unit: s.metric + " per year" }, series: s.key,
      provenance: { files: papyri ? ["oxyrhynchus/"] : [s.file.slice("sources/".length)] },
      lineage: { label: s.title, metric: s.metric, file: s.file, steps: s.steps },
      backAction: { label: "Historical Discoveries", onClick: () => navigate("curve-bending", ID) },
      renderPlot: width => annualPlot(s, rows, width, false),
    });
    zoom.element.classList.add("history-zoom");
    container.append(zoom.element, ledger(papyri, detail));
    return;
  }

  const footerFor = (s, rows) => {
    const span = `${rows[0].year}–${rows.at(-1).year}`;
    if (s.key === "papyri") {
      const total = rows.reduce((sum, r) => sum + r.value, 0);
      return `${span} · ${number(total)} entries in ${volumes.length} volumes`;
    }
    return `${span} · no recent observations`;
  };

  container.append(
    renderInclusionBox({
      label: "What counts as a historical discovery?",
      criteria: [
        { title: "Date the event", text: "Excavation, publication and decipherment can be decades apart. Keep the date and unit of each record explicit." },
        { title: "Look for a baseline", text: "Require 15 years before 2026 to assess changes in pace. Only the papyri series spans that period, and editorial schedules can shift its peaks." },
        { title: "Separate projects from trends", text: "A verified find can illustrate how AI helps researchers. To estimate its effect on discovery rates we also need comparable survey effort and coverage." },
      ],
    }),
    el("div", { class: "science-groups" },
      renderFacetGroup({
        title: "Annual records", gridClass: "facet-grid-2",
        subtitle: "Outlined bars are provisional · hover for details · click for sources and tables",
        items: series.map((s, i) => renderFacetCard({
          title: s.title, subtitle: s.subtitle, badge: s.badge, badgeTone: s.key === "treasure" ? "warn" : "live",
          footerLeft: footerFor(s, tables[i]),
          onClick: () => navigate("curve-bending", ID, { series: s.key }),
          renderPlot: width => annualPlot(s, tables[i], width, true),
        })),
      }),
      renderFacetGroup({
        title: "AI-assisted discoveries", gridClass: "facet-grid-2",
        subtitle: "Project milestones · no comparable annual baseline",
        items: [
          caseStudy("Nazca · Peru", "2024",
            "AI flagged shapes in aerial imagery. In about six months of fieldwork, researchers identified 303 previously undocumented figurative geoglyphs.",
            "Each figure counts once. Multiple figures can belong to one archaeological site. A change in search area or field effort can also change the number found.",
            meta.series_sources.nazca),
          caseStudy("Herculaneum · Italy", "2023–2026",
            "Machine learning helped researchers read “purple” inside an unopened scroll in 2023. In 2024, papyrologists confirmed that four passages met the Vesuvius Challenge’s readability threshold.",
            "In June 2026 the team reported reading the surviving core of a different scroll, PHerc. 1667. Only the lower parts of about 22 columns survived.",
            meta.series_sources.herculaneum),
        ],
      })),
    renderLineageDrawer(meta, ID));
}
