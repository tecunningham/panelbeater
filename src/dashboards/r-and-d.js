import { el, renderFacetGrid, renderPlaceholderFacet, renderPlaceholderZoom } from "../components.js";
import { navigate } from "../router.js";

function renderOverview(container) {
  container.appendChild(el("div", { class: "facet-section-title" }, "Cumulative R&D vs cumulative progress across domains (Stage 2 placeholders)"));
  container.appendChild(
    renderFacetGrid([
      renderPlaceholderFacet({
        title: "Semiconductors (Moore's Law)",
        subtitle: "Effective researchers vs transistor density (Bloom et al. 2020)",
        chartType: "time-series / log-log scatter toggle",
        targetDatasetId: "rnd-bloom-semiconductors",
        sourceHint: "2026-11-08-goldmine-discovery.qmd",
        onClick: () => navigate("r-and-d", "explorer", { domain: "semiconductors" }),
      }),
      renderPlaceholderFacet({
        title: "Agricultural yields (corn, soybeans, wheat)",
        subtitle: "Cumulative R&D expenditure vs crop yield progress (Bloom et al.)",
        chartType: "time-series / log-log scatter toggle",
        targetDatasetId: "rnd-bloom-agriculture",
        sourceHint: "2026-11-08-goldmine-discovery.qmd",
        onClick: () => navigate("r-and-d", "explorer", { domain: "agriculture" }),
      }),
      renderPlaceholderFacet({
        title: "Medical & mortality progress",
        subtitle: "R&D effort vs years of life saved / cancer & heart disease mortality",
        chartType: "time-series / log-log scatter toggle",
        targetDatasetId: "rnd-bloom-medical",
        sourceHint: "2026-11-08-goldmine-discovery.qmd",
        onClick: () => navigate("r-and-d", "explorer", { domain: "medical" }),
      }),
      renderPlaceholderFacet({
        title: "AI algorithmic efficiency & compute",
        subtitle: "Cumulative R&D inputs vs algorithmic multiplier / capability progress",
        chartType: "time-series / log-log scatter toggle",
        targetDatasetId: "rnd-ai-progress",
        sourceHint: "2026-11-08-goldmine-discovery.qmd / Epoch AI",
        onClick: () => navigate("r-and-d", "explorer", { domain: "ai" }),
      }),
      renderPlaceholderFacet({
        title: "Firm-level R&D productivity (Compustat)",
        subtitle: "Cross-firm R&D stock vs TFP / revenue growth (Bloom et al.)",
        chartType: "time-series / log-log scatter toggle",
        targetDatasetId: "rnd-bloom-compustat",
        sourceHint: "2026-11-08-goldmine-discovery.qmd",
        onClick: () => navigate("r-and-d", "explorer", { domain: "compustat" }),
      }),
    ])
  );
}

function renderExplorer(container) {
  container.appendChild(
    renderPlaceholderZoom({
      title: "Cumulative R&D Effort vs Cumulative Progress",
      subtitle: "Compare cumulative research inputs against cumulative technological progress across historical and AI domains — switch between time-series and X-vs-Y scatter views.",
      plannedChart: "Interactive Observable Plot view with mode switch: (1) dual time-series (R&D input & progress over time); (2) cumulative R&D (X) vs cumulative progress (Y) on log-log axes with fitted fishing-out elasticity β.",
      targetDatasetId: "rnd-goldmine-panel",
      sourceHint: "2026-11-08-goldmine-discovery.qmd + Bloom, Jones, Van Reenen, Webb (2020)",
      plannedControls: [
        "View mode (Time-series / Cumulative R&D vs Progress)",
        "Domain selector (multi-select)",
        "Scale (Log / Linear)",
        "Normalize to index = 100 at start year",
        "Overlay fitted elasticity slope",
      ],
      backAction: { label: "Overview", onClick: () => navigate("r-and-d", "overview") },
      notes: "Ready to populate once 2026-11-08-goldmine-discovery.qmd and its backing CSVs are added to /datasets/.",
    })
  );
}

export const rndDashboard = {
  id: "r-and-d",
  label: "R&D",
  description: "Cumulative R&D effort vs cumulative technological progress (Bloom et al. and AI series).",
  defaultTab: "overview",
  tabs: [
    { id: "overview", label: "Overview", kind: "facet", render: renderOverview },
    { id: "explorer", label: "R&D vs Progress", kind: "zoom", render: renderExplorer },
  ],
};
