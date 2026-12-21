// File names are relative to sources/ in the indicated dataset. A trailing
// slash denotes an input collection. Keep these selectors aligned with build.py.
export function curveInputs(slug) {
  const cyber = {
    "cyber-nvd-disclosed": "nvd", "cyber-kev-exploited": "kev", "cyber-oss-fuzz": "oss-fuzz",
    "cyber-microsoft": "msrc", "cyber-firefox": "mozilla", "cyber-openssl": "openssl",
  };
  const records = {
    "math-frontiermath-open": ["frontiermath/", "annotations/frontiermath_solve_dates.csv"],
    "math-alphaevolve-records": ["alphaevolve/", "annotations/alphaevolve_record_steps.csv"],
    "math-optimization-constants": ["optimization/"],
    "algorithms-miplib": ["miplib/"], "algorithms-cvrplib": ["cvrplib/"],
    "algorithms-enwik9": ["enwik9/", "annotations/enwik9_pending.csv"],
    "algorithms-stockfish": ["stockfish/"], "output-arxiv": ["arxiv/"],
    "output-crossref": ["crossref/"], "output-github-pushes": ["github/"],
  };
  const group = cyber[slug] ? "cyber" : records[slug] ? "records" : "ledgers";
  const inputs = cyber[slug] ? [cyber[slug] + "/"] : records[slug] || [slug + ".csv"];
  const files = inputs.map(p => "upstream/" + group + "/" + p);
  if (["math-millennium", "math-smale", "math-hilbert", "algorithms-enwik9"].includes(slug)) files.push("unconfirmed_supplements.json");
  return {
    files,
    evidence: group === "ledgers" ? files[0] : null,
    scripts: ["derive/" + group + ".py"],
    outputs: ["points.csv", "reconciliation.csv"],
  };
}

export function horizonInputs(metric) {
  const file = {
    metr_th11_p50: "benchmark_results_1_1.yaml", metr_th11_p80: "benchmark_results_1_1.yaml",
    metr_pooled_p50: "q4_2026/pooled_th11_th2_p50.json",
    metr_th2_verif_p50: "q4_2026/separate_suites_p50.json", mirrorcode_p50: "q4_2026/separate_suites_p50.json",
    metr_high_cost_p50: "q4_2026/lifecycle_cost_split_p50.json", openai_delegated_p50: "q4_2026/lifecycle_cost_split_p50.json",
    aisi_cyber_p80: "aisi_cyber_horizon_2026_05.png",
    lyptus_cyber_p50: "lyptus/", lyptus_cyber_p80: "lyptus/", pi_physical_p50: "physical_intelligence/",
    tesla_fsd: "cross_domain/tesla_fsd.csv",
  }[metric];
  return { files: [file || "cross_domain/all_data.csv"] };
}

export function benchmarkInputs(id) {
  return { files: [id + "_external.csv", "benchmark_metadata.csv", "model_metadata.csv", "eci_scores.csv"] };
}

export function swarmInputs(id) {
  const inputs = {
    epoch: ["epoch_frontiermath_erdos_runs.csv", "epoch_inference_scaling_research_math.html"],
    anthropic: ["anthropic_scaling_agents.html"], metr: ["metr_swarm_team_size.json"],
    openai: ["openai_gpt-5-6.html"], paradigm3: ["paradigm3_runs.csv", "paradigm3_swarms.html"],
    park: ["transcribed_points.csv", "arxiv_2609.21032.pdf"], aa: ["artificial_analysis_leaderboard_models.csv"],
  };
  return { files: inputs[id.split("-")[0]] };
}

export function researchInputs(series) {
  const bloom = {
    "Moore's law": "IntelGraph", "New molecular entities": "NMEGraph", "US TFP": "AggregateBLSIPP",
    "Corn yields": "SeedYields", "Cotton yields": "SeedYields", "Soybeans yields": "SeedYields", "Wheat yields": "SeedYields",
  };
  const pcdb = {
    DRAM: "DRAM", "Ford Model-T": "Ford_Model-T", "Hard disk drives": "Hard_Disk_Drive",
    "Laser diodes": "Laser_Diode", "Low-density polyethylene": "Low_Density_Polyethylene",
    "Primary aluminum": "Primary_Aluminum", "Solar PV": "Photovoltaics", Transistors: "Transistor",
    "Wind turbines (Denmark)": "Wind_Turbine_(Denmark)",
  };
  if (bloom[series]) return { files: ["bloom/" + bloom[series] + ".m", "bloom/WageEducation.m"] };
  if (pcdb[series]) return { files: ["pcdb/" + pcdb[series] + ".json"] };
  return { files: {
    "Heart disease mortality": ["bloom/HeartDisease.m"], "Cancer mortality": ["bloom/Cancer.m"],
    "AI / GPU hardware": ["modern/epoch_ml_hardware.csv", "modern/sec_gpu_firms_rd.json", "bloom/WageEducation.m"],
    "DNA sequencing": ["modern/owid_nhgri_genome_cost.csv", "modern/pubmed_dna_sequencing_counts.json"],
    "Stockfish chess engine": ["modern/stockfish_commits_by_year.json", "modern/stockfish_ncm_elo.json"],
    "Global onshore wind (2000–2025)": ["modern/owid_lcoe.csv", "modern/owid_wind_capacity.csv"],
    "Lithium-ion battery cells": ["modern/owid_liion_battery_wright.csv"],
    "Solar PV modules (1975–2025)": ["modern/owid_solar_pv_wright.csv"],
  }[series] };
}

export const aeci = { dataset: "capability-indices", files: ["anthropic_pacing.html"], intermediate: ["data.csv"] };
const metr = { dataset: "metr-time-horizon", files: ["benchmark_results_1_1.yaml"], intermediate: ["data.csv"] };

export function aiResearchInputs(series) {
  // Two independent quantities enter a regression. Let readers follow each axis.
  const both = (x, y) => ({ choices: [{label: "Input · " + series.split(" vs ")[0], ...x}, {label: "Output · " + series.split(" vs ")[1], ...y}] });
  if (series.includes("algorithmic efficiency")) return { files: ["epoch_rrd_bayesian.ipynb"] };
  if (series.startsWith("AI GPUs")) return { files: ["epoch_ai_chip_sales_timelines.csv", "epoch_llm_inference_lowest_price.csv"] };
  if (series.startsWith("AI / GPU")) return { dataset: "rnd-goldmine", ...researchInputs("AI / GPU hardware"), intermediate: ["bloom_panel.csv"] };
  if (series.endsWith("METR horizon")) return both({files: [series.startsWith("OpenAI") ? "epoch_rrd_openai_rd_spend_flops.csv" : "epoch_notable_ai_models.csv"]}, metr);
  const input = {
    "Anthropic R&D spend vs AECI": {dataset: "lab-rd-metrics", files: ["rd-run-rate.json"], intermediate: ["rd_spend.csv"]},
    "Anthropic tech staff vs AECI": {files: ["ai_disclosures.json"]},
    "Google tokens processed vs AECI": {files: ["ai_disclosures.json"]},
    "NVIDIA DC revenue vs AECI": {files: ["owid_nvidia_quarterly_revenue_segment.csv"]},
    "Frontier lab revenue vs AECI": {dataset: "ai-financials", files: ["revenue.json"], intermediate: ["revenue.csv"]},
  }[series];
  return both(input, aeci);
}

export function labInputs(slug) {
  if (slug.startsWith("anthropic-uplift")) return {dataset: "lab-rd-metrics", files: ["uplift.json"], intermediate: ["uplift.csv"]};
  if (slug === "openai-horizon") return {dataset: "metr-time-horizon", ...horizonInputs("openai_delegated_p50"), intermediate: ["horizons.csv"]};
  if (slug.endsWith("-loss")) return {dataset: "perplexity-metrics", ...(slug === "openai-loss"
    ? {files: ["perplexity.json"], intermediate: ["data.csv"]}
    : {files: ["anthropic_pacing.html"], intermediate: ["anthropic_loss.csv"]})};
  if (slug.startsWith("gdm-")) return {files: ["gemini_4_argon.json", "gemini_4_argon_p77.png"]};
  if (slug.startsWith("openai-")) return {files: [/^openai-(concurrency|agent-workdays)/.test(slug) ? "openai_agent_use.json" : "openai_jagged_frontier.json"]};
  return {files: [slug === "anthropic-commits" ? "anthropic_employment.json"
    : slug.startsWith("anthropic-agent-hours") ? "anthropic_agent_hours.json" : "anthropic_rsi.json"]};
}

// Forecast-skill reconciles derived values against a separate, per-series
// ledger. Only the partly or wholly copied series use ledger observations.
export function skillInputs(slug) {
  const group = slug.startsWith("wx-") ? "weather" : slug.startsWith("macro-") ? "econ"
    : slug.startsWith("act-") ? "demography" : "other";
  const ledger = ["skill/" + slug + ".csv", "skill/" + slug + ".json"];
  const intermediate = ["points.csv", "series_meta.csv"];
  const dataset = "forecast-skill";
  if (/^(act-ssa-|sport-(nfl|spi)-)/.test(slug)) return { dataset, files: ledger, prepare: ["skill_series.py"], intermediate };
  let paths;
  if (slug.startsWith("wx-ecmwf")) paths = ["ecmwf_wmolcdnv_z500_ccaf_nhem_an_T" + 24 * Number(slug.split("-d").at(-1)) + ".json"];
  else if (slug.startsWith("wx-nhc")) paths = slug.includes("track")
    ? ["nhc_1970-present_OFCL_ATL_annual_trk_errors_noTDs.pdf", "nhc_atl_track_transcription.csv"]
    : ["nhc_1990-present_OFCL_ATL_annual_int_errors.pdf", "nhc_atl_intensity_transcription.csv"];
  else if (slug.startsWith("macro-imf")) paths = ["weo/"];
  else if (slug.startsWith("macro-spf")) {
    const stem = slug.includes("rgdp") ? "RGDP_3" : slug.includes("cpi") ? "CPI_1" : "UNEMP_1";
    paths = ["spf/Data_SPF_Error_Statistics_" + stem + "_AIC.xls"];
  } else if (slug.startsWith("act-wpp")) paths = ["wpp/"];
  else if (slug.includes("onsuk")) paths = ["ons/"];
  else if (slug.startsWith("act-europop")) paths = ["dbnomics/", "eurostat/"];
  else if (slug.startsWith("sport-football")) paths = ["football-data/big5_season_files_reduced.csv.gz"];
  else if (slug.startsWith("elec-polling-error")) paths = ["polls/jw/LONG_MI_NATURE_20180111_final_week.tsv.gz"];
  else paths = {
    "elec-generic-ballot": ["polls/raw_polls_reduced.csv.gz", "polls/greenpapers_G26_house_vote_by_party.html", "polls/wikipedia_2026_us_house_elections.wiki"],
    "elec-sengov-polling-avg": ["polls/raw_polls_reduced.csv.gz", "polls/pew_first_look_polling_2026.html"],
    "elec-us-pres-gallup": ["polls/ucsb_election_year_presidential_preferences.html"],
    "elec-us-pres-rcp": ["polls/wikipedia_opinion_polling_for_us_presidential_elections.wiki"],
    "epi-covid-relwis": ["epi/"], "sport-nba-brier": ["fte/"], "med-physionet2012-auc-all": ["pwc/"],
  }[slug] || ["transcriptions.csv"];
  const files = paths.map(p => "upstream/" + group + "/" + p);
  if (["sport-nba-brier", "med-sepsis-seymour-nonicu"].includes(slug)) files.push(...ledger);
  return { dataset, files, prepare: ["derive/" + group + ".py"], intermediate,
    transcription: paths.includes("transcriptions.csv") ? slug : null };
}

export function forecastInputs(s) {
  const {slug, source} = s;
  if (source === "forecast-skill") {
    const base = skillInputs(slug.slice(3));
    if (slug.startsWith("fs-wx-nhc-")) return { choices: [
      {label: "Annual series", ...base},
      {label: "Provisional 2026 observations", files: ["nhc_2026_provisional.csv"], scripts: ["nhc_provisional.py"]},
    ] };
    return base;
  }
  if (source === "operational-forecasts") {
    const [path, script] = slug.startsWith("grid-") ? ["eia930/hourly/", "eia930/extract.py"]
      : slug.startsWith("wind-") ? ["uk-wind/data/monthly_errors.csv", "uk-wind/scripts/build.py"]
      : ["solar-flares/data/daily_combined.csv", "solar-flares/scripts/build_outputs.py"];
    return {files: ["../../operational-forecasts/data.csv"], original: s.upstream_url,
      dependencies: [["operational-forecasts", "acquisition/" + path, "acquisition/" + script, "build.py"]],
      note: "The archive date records the local table snapshot. The publisher’s retrieval date is unreported here."};
  }
  const specific = {
    "acquisition/ecmwf-wmo": slug.startsWith("wmo-") ? "data/wmo_centres_z500_acc_d5_monthly_summary.csv" : "data/ecmwf_z500_acc_monthly_summary.csv",
    "acquisition/election-polls": slug === "polls-germany" ? "data/german_polls_election_summary.csv" : "data/kalshi_rcp_approval_weekly.csv",
  }[source] || "";
  const script = {
    "acquisition/earnings": "build_earnings_derived.py", "acquisition/econ-surprises": "build_econ_surprises.py",
    "acquisition/election-polls": slug === "polls-germany" ? "collect_german_polls.js" : "collect_kalshi_approval.js",
    "acquisition/other/eia-steo": "build.py", "acquisition/other/usda-wasde": "build.py",
    "acquisition/other/flusight": "state_relative.py",
  }[source] || (source.startsWith("acquisition/other/") && "process.py");
  return {files: ["../../operational-forecasts/" + source + "/" + specific], original: s.upstream_url,
    dependencies: script ? [["operational-forecasts", source + "/scripts/" + script]] : [],
    note: "The date refers to the archived summary used in this chart."};
}

// Resolve references kept inside ledgers only when that detail page opens.
// Never turn the existence of a citation into a claim that a paper was saved.
export async function resolveInputs(id, config, archive, loadCsv) {
  const files = [...(config.files || [])];
  const names = new Set(archive.map(r => r.filename));
  if (config.costIndex) {
    const benchmarks = await loadCsv(id, "benchmarks.csv");
    files.push(...new Set(benchmarks.filter(b => b.cost_column)
      .flatMap(b => benchmarkInputs(b.benchmark_id).files)));
  }
  if (config.evidence) {
    const ledger = await loadCsv(id, "sources/" + config.evidence);
    for (const {evidence} of ledger) {
      for (const item of evidence.split(/ \|\| (?=docs\/)/)) {
        const doc = "upstream/ledgers/" + item.split("::")[0].trim();
        if (names.has(doc)) files.push(doc);
        if (names.has(doc + ".txt")) files.push(doc + ".txt");
      }
    }
  }
  if (config.transcription) {
    const log = await loadCsv(id, "sources/upstream/other/transcriptions.csv");
    const cited = log.filter(r => r.slug === config.transcription);
    for (const {document} of cited) {
      const doc = "upstream/other/papers/" + document;
      for (const name of [doc, doc.replace(/\.pdf$/, ".pages.txt")]) {
        if (names.has(name)) files.push(name);
      }
    }
    return {files: [...new Set(files)], citations: [...new Set(cited.map(r => r.url).filter(Boolean))]};
  }
  return {files: [...new Set(files)]};
}
