import { benchmarksDashboard } from "./benchmarks.js";
import { curveBendingDashboard } from "./curve-bending.js";
import { labsDashboard } from "./labs.js";
import { financialsDashboard } from "./financials.js";
import { econForecastsDashboard } from "./econ-forecasts.js";
import { persuasionDashboard } from "./persuasion.js";
import { rndDashboard } from "./r-and-d.js";
import { rsiDashboard } from "./rsi.js";

export const DASHBOARDS = [
  benchmarksDashboard,
  curveBendingDashboard,
  labsDashboard,
  financialsDashboard,
  econForecastsDashboard,
  persuasionDashboard,
  rndDashboard,
  rsiDashboard,
];

export const DEFAULT_DASHBOARD_ID = "benchmarks";

export function findDashboard(id) {
  return DASHBOARDS.find((d) => d.id === id) || null;
}
