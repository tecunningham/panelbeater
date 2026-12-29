"""Smoke-test detail pages against a running local site. Requires Playwright."""
import csv
import shutil
import sys
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
CB = "curve-bending/"


def table(name):
    with (ROOT / "datasets" / (name + ".csv")).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def routes():
    yield from (
        "benchmarks/eci", "benchmarks/indices", "benchmarks/perplexity", "benchmarks/time-horizon?metric=overlay",
        "benchmarks/costs", "benchmarks/scaling", "benchmarks/scaling?bench=arc_agi",
        "labs/anthropic?zoom=eci", "labs/anthropic?zoom=domains",
        "financials/revenue", "financials/capex", "financials/capex?view=topline",
        "financials/valuations", "financials/inference-costs",
        "econ-forecasts/timeline", "econ-forecasts/breakdowns", "persuasion/meta-analysis",
        "persuasion/time-series", "persuasion/models", "persuasion/aggregations", "persuasion/persistence",
        "r-and-d/ideas", *("r-and-d/ideas?fig=" + f for f in ("gain", "time", "spend", "accounting", "dollars", "stock", "lambda")),
        "r-and-d/investment?view=overlay", "r-and-d/experience?view=overlay",
        CB + "historical-discoveries?series=treasure", CB + "historical-discoveries?series=papyri",
        CB + "cyber?series=curl", CB + "optimization?series=nanogpt", CB + "math-problems?series=erdos",
    )
    for name in ("rnd-goldmine/summary", "ai-rd-scaling/ai_summary"):
        for row in table(name):
            tab = {"bloom": "investment", "wright": "experience"}.get(row["panel"], "ai")
            yield f"r-and-d/{tab}?series=" + quote(row["series"])
    for row in table("lab-rd-panel/panels"):
        yield CB + "lab-rd?panel=" + row["panel"] + "&x=eci"
    for metric in sorted({r["metric_id"] for r in table("metr-time-horizon/horizons")}):
        yield "benchmarks/time-horizon?metric=" + metric
    for row in table("benchmark-run-costs/benchmarks"):
        yield "benchmarks/costs?bench=" + row["benchmark_id"]
    for row in table("inference-scaling/results"):
        tab = "swarm" if row["x_kind"] in ("agents", "time") else "scaling"
        yield f"benchmarks/{tab}?result=" + row["result_id"]
    for row in table("math-bounds-tao/series_meta"):
        yield CB + "math-bounds?constant=" + row["constant_id"]
    for row in table("curve-bending-series/series_meta"):
        yield CB + row["category"] + "?series=" + row["slug"]
    for row in table("cyber-severity/series"):
        slug = "curl" if row["slug"] == "cyber-curl" else row["slug"]
        yield CB + "cyber?sev=split&series=" + slug
    for tab, name in (("discoveries", "scientific-discoveries/series_meta"),
                      ("forecast-error", "forecast-error-panel/series"),
                      ("prediction-error", "prediction-error-panel/series")):
        for row in table(name):
            yield CB + tab + "?series=" + row["slug"]


def check_links(graph, checked):
    graph.locator(".prov-flow").wait_for()
    assert "Dataset inputs" not in graph.inner_text(), "unexpected fallback to full dataset"
    more = graph.locator(".prov-head button")
    if more.count():
        more.click()
    for url in graph.locator("a").evaluate_all("(links) => links.map(a => a.href)"):
        if url in checked:
            continue
        checked.add(url)
        path = urlsplit(url)
        if "/datasets/" in path.path and (path.hostname in ("localhost", "127.0.0.1")
                                         or path.path.startswith("/tecunningham/panelbeater/")):
            local = ROOT / "datasets" / unquote(path.path.split("/datasets/", 1)[1])
            assert local.exists(), url


def run(base):
    checked = set()
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(8000)
        for i, route in enumerate(routes(), 1):
            print(i, route, flush=True)
            old = page.query_selector(".provenance")
            page.goto(base + "#" + route, wait_until="domcontentloaded", timeout=45000)
            if old:
                old.wait_for_element_state("hidden")
            page.wait_for_selector(".prov-flow")
            assert not errors, errors
            assert "Plot error" not in page.locator("body").inner_text()
            for graph in page.locator(".provenance").all():
                check_links(graph, checked)
            for picker in page.locator(".prov-picker select").all():
                graph = picker.locator("xpath=../..").locator(".provenance")
                for ix in range(1, picker.locator("option").count()):
                    picker.select_option(index=ix)
                    check_links(graph, checked)
    print(f"Passed {i} detail routes with {len(checked)} distinct links")


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3000/")
