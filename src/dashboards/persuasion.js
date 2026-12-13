import { el, renderFacetGrid, renderPlaceholderFacet, renderPlaceholderZoom } from "../components.js";

function renderMetaAnalysis(container) {
  container.appendChild(
    renderPlaceholderZoom({
      title: "AI Persuasion RCTs — Meta-Analysis Forest Plot",
      subtitle: "Standardized persuasion effect sizes (percentage-point attitude shift and 95% CI) across randomized controlled trials of LLMs vs human or static baselines.",
      plannedChart: "Observable Plot forest plot: point estimate + 95% CI horizontal bars per RCT arm, ordered by release date or effect size, with pooled random-effects summary diamond and hover study details (N, model, topic, control arm, citation).",
      targetDatasetId: "persuasion-rcts",
      sourceHint: "tom-dashboard persuasion RCT table + published AI persuasion RCT papers",
      plannedControls: [
        "Sort by (Date / Effect size / Sample size)",
        "Comparator (vs Control / vs Human)",
        "Topic domain filter",
        "Highlight personalized vs generic",
        "Color by lab / model ECI",
      ],
      notes: "Each row in /datasets/persuasion-rcts/data.csv will include study_id, citation, year, model, lab, eci, n, effect_pp, se_pp, ci_lo, ci_hi, comparator, domain, and verbatim source quote.",
    })
  );
}

function renderStudiesFacets(container) {
  container.appendChild(el("div", { class: "facet-section-title" }, "Persuasion breakdowns (Stage 2 placeholders)"));
  container.appendChild(
    renderFacetGrid([
      renderPlaceholderFacet({
        title: "Effect size vs model capability (ECI)",
        subtitle: "Persuasion treatment effect plotted against model ECI score",
        chartType: "scatter with error bars",
        targetDatasetId: "persuasion-rcts",
        sourceHint: "Joined with /datasets/eci-frontier/models.csv",
      }),
      renderPlaceholderFacet({
        title: "Effect size by topic domain",
        subtitle: "Political attitudes, conspiracy beliefs, consumer choice, policy",
        chartType: "grouped dot + interval",
        targetDatasetId: "persuasion-rcts",
        sourceHint: "persuasion-rcts",
      }),
      renderPlaceholderFacet({
        title: "Funnel plot (publication / small-study bias)",
        subtitle: "Effect size vs standard error across all RCT arms",
        chartType: "funnel scatter",
        targetDatasetId: "persuasion-rcts",
        sourceHint: "persuasion-rcts",
      }),
    ])
  );
}

export const persuasionDashboard = {
  id: "persuasion",
  label: "Persuasion",
  description: "Randomized controlled trials on AI persuasion: main forest-plot meta-analysis and study breakdowns.",
  defaultTab: "meta-analysis",
  tabs: [
    { id: "meta-analysis", label: "Meta-Analysis", kind: "zoom", render: renderMetaAnalysis },
    { id: "studies", label: "Breakdowns", kind: "facet", render: renderStudiesFacets },
  ],
};
