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
    zoomTitle: "The Oxyrhynchus Papyri",
    metric: "Numbered entries published",
    unitLabel: "entries",
    date: "Publication year",
    subtitle: "Numbered entries per year · line shows the trailing five-year mean",
    badge: "Publication proxy",
    badgeTone: "live",
    file: "sources/sources.json",
    provenanceFiles: ["oxyrhynchus/"],
    steps: "Check volumes 66–89 for continuous numbering. Sum each volume’s inclusive range by publication year from 2000. Average five complete years at a time.",
    caption: "The annual average fell from 54.8 entries in 2016–2020 to 30 in 2021–2025. Editors publish entries in batches. These include fragments, copies of known works and even drawings. A zero means no volume appeared that year. The line averages five complete years, including zeros. The outlined bar shows the provisional 2026 count.",
  },
  {
    key: "treasure",
    title: "Reported treasure cases",
    zoomTitle: "Treasure cases in England, Wales and Northern Ireland",
    metric: "Cases reported",
    unitLabel: "cases",
    date: "Year",
    subtitle: "Cases per year in England, Wales and Northern Ireland · dashed line marks Jul 2023 rule change",
    badge: "2012–2025",
    badgeTone: "live",
    file: "sources/treasure/dcms_2024_2025.ods",
    provenanceFiles: ["treasure/dcms_2024_2025.ods"],
    steps: "Parse DCMS Table 1a (2012–2025) from the official ODS workbook and verify England + Wales + Northern Ireland against overall totals. Table 4 gives the 2024 discovery-method breakdown.",
    caption: "One case can cover an entire hoard. Metal detecting accounted for 1,476 of 1,537 cases (96.0%) in 2024. The dashed vertical line marks the 30 July 2023 Treasure Act expansion in England and Wales (adding significant metal finds over 200 years old). The outlined 2025 bar (1,779) is DCMS’s provisional count.",
  },
  {
    key: "ancient_dna",
    title: "Published ancient human genomes",
    zoomTitle: "Published ancient human genomes (AADR v66.p1)",
    metric: "Ancient individuals published",
    unitLabel: "individuals",
    date: "Publication year",
    subtitle: "Unique individuals per year in AADR · line shows the trailing five-year mean",
    badge: "Publication proxy",
    badgeTone: "live",
    file: "sources/ancient-dna/ledger.csv.gz",
    provenanceFiles: ["ancient-dna/ledger.csv.gz"],
    steps: "Filter AADR v66.p1 (Harvard Dataverse, released 8 June 2026) to published ancient human individuals (Date mean in BP > 0; 5 unpublished excluded). Deduplicate by individual ID, assign first-publication year, and compute annual counts, cumulative totals, and trailing five-year means.",
    caption: "Annual published ancient human genomes in the Allen Ancient DNA Resource (AADR v66.p1) rose from 4 in 2010 to 3,836 in 2025 (17,564 cumulative through 2025; trailing five-year mean 2,475/yr). The outlined 2026 bar (60 individuals) reflects only early-2026 papers ingested before the June 2026 release.",
  },
];

function annualPlot(s, rows, width, compact) {
  const theme = getPlotTheme();
  const has2026 = rows.at(-1).year === 2026;
  const hasMean = rows.some(r => r.mean_5y);
  const ticks = s.key === "papyri"
    ? [2000, 2005, 2010, 2015, 2020, 2026]
    : s.key === "treasure"
      ? (compact ? [2012, 2015, 2018, 2021, 2025] : rows.map(r => r.year))
      : (compact ? [2010, 2015, 2020, 2026] : [2010, 2012, 2014, 2016, 2018, 2020, 2022, 2024, 2026]);
  const bars = { x1: r => r.year - 0.34, x2: r => r.year + 0.34, y1: 0, y2: "value" };
  const provisional = rows.filter(r => r.status === "provisional");
  const tip = r => [
    r.year + (r.status === "provisional" ? " · provisional" : ""),
    `${number(r.value)} ${s.unitLabel}`,
    s.key === "papyri"
      ? r.volumes.replace(" · ", "\n")
      : s.key === "treasure"
        ? `England ${number(r.england)}\nWales ${r.wales}\nNorthern Ireland ${r.northern_ireland}` +
          (r.metal_detecting ? `\nMetal detecting ${number(r.metal_detecting)} (${((Number(r.metal_detecting) / r.value) * 100).toFixed(1)}%)` : "")
        : `Cumulative ${number(r.cumulative)}`,
    r.mean_5y && `Five-year mean ${number(r.mean_5y)}`,
  ].filter(Boolean).join("\n");
  return Plot.plot({
    width, height: compact ? 185 : 385, style: plotStyle(compact),
    ariaLabel: `${s.title} · ${s.metric} by year`,
    marginLeft: compact ? 44 : 68, marginBottom: compact ? 26 : 44,
    marginRight: 16, marginTop: 18,
    x: {
      domain: [rows[0].year - 0.65, rows.at(-1).year + 0.65], ticks, tickFormat: String,
      label: compact ? null : s.date, labelAnchor: "center",
    },
    y: {
      zero: true, nice: true, grid: true, ticks: compact ? 4 : 6,
      label: compact ? null : s.metric, labelAnchor: "center",
    },
    marks: [
      has2026 && Plot.rectX([{ x1: 2025.5, x2: 2026.5 }], {
        x1: "x1", x2: "x2", fill: SERIES_COLORS.ai, fillOpacity: 0.1,
      }),
      s.key === "treasure" && Plot.ruleX([2023], {
        stroke: theme.muted, strokeDasharray: "3,3", strokeWidth: 1.2,
      }),
      s.key === "treasure" && !compact && Plot.text([{ x: 2022.85, label: "Jul 2023 Treasure Act expansion" }], {
        x: "x", frameAnchor: "top", text: "label", dy: 8, textAnchor: "end",
        fill: theme.muted, fontSize: 11,
      }),
      Plot.rect(rows.filter(r => r.status !== "provisional"), {
        ...bars, fill: theme.accent, fillOpacity: 0.68,
      }),
      Plot.rect(provisional, {
        ...bars, fill: "none", strokeWidth: 1.7,
        stroke: has2026 ? SERIES_COLORS.ai : theme.accent,
      }),
      Plot.ruleY([0], { stroke: theme.muted }),
      hasMean && Plot.lineY(rows.filter(r => r.mean_5y), {
        x: "year", y: r => Number(r.mean_5y), stroke: theme.ink, strokeWidth: 2,
      }),
      s.key === "treasure" && !compact && Plot.text(rows, {
        x: "year", y: "value", text: r => number(r.value), dy: -8, fontSize: 10,
      }),
      Plot.tip(rows, Plot.pointerX({ x: "year", y: "value", title: tip, fill: theme.bg })),
    ].filter(Boolean),
  });
}

function ledger(key, rows) {
  if (key === "papyri") {
    const headers = ["Volume", "Year", "Item numbers", "Entries", "Section labelled new"];
    const cells = r => [
      el("a", { href: datasetFileUrl(ID, "sources/oxyrhynchus/" + r.source), target: "_blank", rel: "noopener" }, r.volume),
      r.year, `${r.first}–${r.last}`, r.last - r.first + 1,
      r.new_text_section ? `${r.new_text_entries} in “${r.new_text_section}”` : "—",
    ];
    const classified = rows.filter(r => r.new_text_section);
    const newEntries = classified.reduce((sum, r) => sum + Number(r.new_text_entries), 0);
    return el("details", { class: "lineage-drawer history-ledger" },
      el("summary", {}, "Volumes and new texts",
        el("span", { class: "summary-hint" }, `${rows.length} volumes`)),
      el("p", {},
        `The editors list ${newEntries} entries in sections labelled “New” across ${classified.length} volumes. A dash means the record gives no comparable count. Volume numbers link to the source records. `,
        el("a", { href: datasetFileUrl(ID, "volumes.csv"), download: "volumes.csv" }, "Download volumes CSV")),
      el("div", { class: "data-table-wrap" },
        el("table", { class: "data-table" },
          el("thead", {}, el("tr", {}, headers.map(h => el("th", { scope: "col" }, h)))),
          el("tbody", {}, rows.map(r => el("tr", {}, cells(r).map(c => el("td", {}, c))))))));
  }
  if (key === "treasure") {
    const headers = ["Year", "England", "Wales", "Northern Ireland", "Cases", "Metal detecting", "Status"];
    const cells = r => [
      r.year, number(r.england), number(r.wales), number(r.northern_ireland), number(r.cases),
      r.metal_detecting ? `${number(r.metal_detecting)} (${((Number(r.metal_detecting) / Number(r.cases)) * 100).toFixed(1)}%)` : "—",
      r.status,
    ];
    return el("details", { class: "lineage-drawer history-ledger" },
      el("summary", {}, "Cases by country",
        el("span", { class: "summary-hint" }, `DCMS Table 1a & 4 · ${rows.length} years`)),
      el("div", { class: "data-table-wrap" },
        el("table", { class: "data-table" },
          el("thead", {}, el("tr", {}, headers.map(h => el("th", { scope: "col" }, h)))),
          el("tbody", {}, rows.map(r => el("tr", {}, cells(r).map(c => el("td", {}, c))))))));
  }
  const headers = ["Year", "Individuals", "Cumulative", "Five-year mean", "Status"];
  const cells = r => [
    r.year, number(r.individuals), number(r.cumulative),
    r.mean_5y ? number(r.mean_5y) : "—",
    r.status,
  ];
  const total = rows.at(-1)?.cumulative ?? 0;
  return el("details", { class: "lineage-drawer history-ledger" },
    el("summary", {}, "Annual published genomes",
      el("span", { class: "summary-hint" }, `AADR v66.p1 · ${number(total)} individuals`)),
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
      ...r, year: Number(r.year), value: Number(r.entries ?? r.cases ?? r.individuals),
    }))),
  ]);
  if (!container.isConnected) return;

  if (selected) {
    const s = selected;
    const rows = tables[0];
    const detail = s.key === "papyri" ? volumes : rows;
    const zoom = renderZoomFrame({
      title: s.zoomTitle,
      subtitle: s.caption, datasetId: ID, primaryFile: s.key + ".csv",
      meta: { ...meta, unit: s.metric + " per year" }, series: s.key,
      provenance: { files: s.provenanceFiles },
      lineage: { label: s.title, metric: s.metric, file: s.file, steps: s.steps },
      backAction: { label: "Historical Discoveries", onClick: () => navigate("curve-bending", ID) },
      renderPlot: width => annualPlot(s, rows, width, false),
    });
    zoom.element.classList.add("history-zoom");
    container.append(zoom.element, ledger(s.key, detail));
    return;
  }

  const footerFor = (s, rows) => {
    const span = `${rows[0].year}–${rows.at(-1).year}`;
    if (s.key === "papyri") {
      const total = rows.reduce((sum, r) => sum + r.value, 0);
      return `${span} · ${number(total)} entries in ${volumes.length} volumes`;
    }
    if (s.key === "treasure") {
      const last = rows.at(-1);
      return `${span} · ${number(last.value)} cases in ${last.year} (prov.)`;
    }
    const last = rows.at(-1);
    return `${span} · ${number(last.cumulative)} individuals (AADR v66.p1)`;
  };

  container.append(
    renderInclusionBox({
      label: "What counts as a historical discovery?",
      criteria: [
        { title: "Date the event", text: "Excavation, publication and decipherment can be decades apart. Keep the date and unit of each record explicit." },
        { title: "Look for a baseline", text: "Require 15 years before 2026 to assess changes in pace. Both the papyri and ancient DNA series meet that threshold; UK treasure cases cover 2012–2025 and include a July 2023 statutory definition expansion." },
        { title: "Separate projects from trends", text: "A verified find can illustrate how AI helps researchers. To estimate its effect on discovery rates we also need comparable survey effort and coverage." },
      ],
    }),
    el("div", { class: "science-groups" },
      renderFacetGroup({
        title: "Annual records", gridClass: "facet-grid-3",
        subtitle: "Outlined bars are provisional · hover for details · click for sources and tables",
        items: series.map((s, i) => renderFacetCard({
          title: s.title, subtitle: s.subtitle, badge: s.badge, badgeTone: s.badgeTone,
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
