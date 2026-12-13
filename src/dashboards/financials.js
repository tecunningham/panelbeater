import { el, renderFacetGrid, renderPlaceholderFacet, renderPlaceholderZoom } from "../components.js";
import { navigate } from "../router.js";

function renderOverview(container) {
  container.appendChild(el("div", { class: "facet-section-title" }, "Key AI financial indicators (Stage 2 placeholders)"));
  container.appendChild(
    renderFacetGrid([
      renderPlaceholderFacet({
        title: "Frontier lab annualized revenue (ARR)",
        subtitle: "Reported / estimated ARR by lab over time (USD billions)",
        chartType: "multi-lab log time-series",
        targetDatasetId: "financials-lab-arr",
        sourceHint: "tom-dashboard / public disclosures",
        onClick: () => navigate("financials", "revenue"),
      }),
      renderPlaceholderFacet({
        title: "Hyperscaler AI capex",
        subtitle: "Quarterly capital expenditure (MSFT, GOOGL, AMZN, META, ORCL)",
        chartType: "stacked / multi-line time-series",
        targetDatasetId: "financials-hyperscaler-capex",
        sourceHint: "SEC 10-Q/10-K / tom-dashboard",
        onClick: () => navigate("financials", "capex"),
      }),
      renderPlaceholderFacet({
        title: "Lab valuations & funding rounds",
        subtitle: "Post-money valuations and cumulative capital raised per lab",
        chartType: "step / scatter log time-series",
        targetDatasetId: "financials-valuations",
        sourceHint: "tom-dashboard",
        onClick: () => navigate("financials", "valuations"),
      }),
      renderPlaceholderFacet({
        title: "API inference price frontier ($/M tokens)",
        subtitle: "Price for fixed ECI-equivalent capability over time",
        chartType: "log time-series",
        targetDatasetId: "financials-inference-prices",
        sourceHint: "eci-benchmark-logodds (cost_index) / Epoch",
        onClick: () => navigate("financials", "inference-costs"),
      }),
    ])
  );
}

function makeZoomPlaceholder(spec) {
  return (container) => {
    container.appendChild(
      renderPlaceholderZoom({
        ...spec,
        backAction: { label: "Overview", onClick: () => navigate("financials", "overview") },
      })
    );
  };
}

export const financialsDashboard = {
  id: "financials",
  label: "Financials",
  description: "AI lab revenue, hyperscaler capex, private valuations, and inference cost trajectories.",
  defaultTab: "overview",
  tabs: [
    { id: "overview", label: "Overview", kind: "facet", render: renderOverview },
    {
      id: "revenue",
      label: "Lab Revenue",
      kind: "zoom",
      render: makeZoomPlaceholder({
        title: "Frontier Lab Annualized Revenue (ARR)",
        subtitle: "Reported and attributed annualized revenue trajectories by lab (fixed lab hex colors).",
        plannedChart: "Multi-lab log/linear time-series with source annotation per data point.",
        targetDatasetId: "financials-lab-arr",
        sourceHint: "tom-dashboard / Epoch / earnings & press reports",
        plannedControls: ["Log / linear axis", "Lab filter pills", "Show reported vs estimated"],
      }),
    },
    {
      id: "capex",
      label: "Capex",
      kind: "zoom",
      render: makeZoomPlaceholder({
        title: "Hyperscaler Capital Expenditure",
        subtitle: "Quarterly and trailing-12-month capital expenditure across major cloud / AI infrastructure providers.",
        plannedChart: "Stacked area or multi-line quarterly series (nominal USD and % of revenue).",
        targetDatasetId: "financials-hyperscaler-capex",
        sourceHint: "SEC filings / tom-dashboard",
        plannedControls: ["Quarterly / TTM", "USD vs % of revenue", "Company selector"],
      }),
    },
    {
      id: "valuations",
      label: "Valuations",
      kind: "zoom",
      render: makeZoomPlaceholder({
        title: "AI Lab Valuations & Funding Rounds",
        subtitle: "Post-money valuations and revenue multiples across private frontier AI labs.",
        plannedChart: "Log-scale valuation timeline with round-size encoding and valuation/ARR multiple toggle.",
        targetDatasetId: "financials-valuations",
        sourceHint: "tom-dashboard",
        plannedControls: ["Valuation vs Val/ARR multiple", "Lab filter pills"],
      }),
    },
    {
      id: "inference-costs",
      label: "Inference Costs",
      kind: "zoom",
      render: makeZoomPlaceholder({
        title: "Inference Price Frontier at Fixed Capability",
        subtitle: "API cost per million tokens and benchmark run cost holding ECI fixed.",
        plannedChart: "Log-scale cost-per-run / $/M tokens decline curves by ECI tier.",
        targetDatasetId: "financials-inference-prices",
        sourceHint: "tecunningham/eci-benchmark-logodds/data/cost_index.json & cost_time.json",
        plannedControls: ["Capability tier (ECI threshold)", "Input / output / blended price", "Lab filter pills"],
      }),
    },
  ],
};
