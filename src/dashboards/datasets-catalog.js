import { renderSourceLinks, sourceList, el, renderSourceQuotes } from "../components.js";
import { datasetFileUrl, datasetGithubUrl, getManifest } from "../data.js";
import { buildHash } from "../router.js";

const DATASET_CATALOG_ROLES = {
  "forecast-skill": {
    note: "Upstream input → forecast-error-panel",
    tab: ["curve-bending", "forecast-error"],
  },
  "operational-forecasts": {
    note: "Upstream input → forecast-error-panel",
    tab: ["curve-bending", "forecast-error"],
  },
  "lab-rd-metrics": {
    note: "Direct on #labs · also feeds lab-rd-panel",
    tab: ["curve-bending", "lab-rd"],
  },
  "forecastbench-error": {
    note: "Archived benchmark (not plotted on a tab)",
    archived: true,
  },
};

export async function renderDatasetsCatalog(container) {
  const manifest = await getManifest();
  if (!container.isConnected) return;

  container.appendChild(
    el(
      "div",
      { class: "page-header" },
      el(
        "div",
        {},
        el("h1", {}, "Datasets & Provenance Catalog"),
        el(
          "p",
          { class: "page-desc" },
          `${manifest.dataset_count} vendored datasets under /datasets/<id>/ validated by scripts/validate.py. Each dataset includes multi-paragraph documentation, verbatim primary-source quotes, archived originals, and downloadable CSVs.`
        )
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
          el(
            "tr",
            {},
            el("th", {}, "Dataset ID"),
            el("th", {}, "Title, Description & Primary Quotes"),
            el("th", {}, "Coverage / As of"),
            el("th", {}, "Used in"),
            el("th", {}, "Files & Lineage")
          )
        ),
        el(
          "tbody",
          {},
          manifest.datasets.map((ds) => {
            const role = DATASET_CATALOG_ROLES[ds.id];
            return el(
              "tr",
              {},
              el(
                "td",
                { style: { fontFamily: "var(--font-mono)", whiteSpace: "nowrap" } },
                el("a", { href: datasetGithubUrl(ds.id), target: "_blank", rel: "noopener" }, ds.id)
              ),
              el(
                "td",
                {},
                el("div", { style: { fontWeight: 600 } }, ds.title),
                el("div", { style: { color: "var(--muted)", fontSize: "12.5px", marginTop: "2px" } }, ds.metric),
                (ds.description && ds.description.length) ||
                  (ds.limitations && ds.limitations.length) ||
                  (ds.source_quotes && ds.source_quotes.length)
                  ? el(
                      "details",
                      { class: "catalog-notes" },
                      el(
                        "summary",
                        {},
                        `Notes & primary quotes (${(ds.description || []).length} paragraphs · ${(ds.source_quotes || []).length} quote${(ds.source_quotes || []).length === 1 ? "" : "s"})`
                      ),
                      ds.description && ds.description.length
                        ? el(
                            "div",
                            { class: "lineage-desc" },
                            ds.description.map((p) => el("p", {}, p))
                          )
                        : null,
                      ds.limitations && ds.limitations.length
                        ? el(
                            "div",
                            { class: "lineage-desc", style: { marginTop: "6px" } },
                            el("p", { style: { fontWeight: 600, marginBottom: "2px" } }, "Limitations & caveats:"),
                            el(
                              "ul",
                              { style: { margin: "2px 0 0 18px", padding: 0 } },
                              ds.limitations.map((lim) => el("li", { style: { marginBottom: "3px" } }, lim))
                            )
                          )
                        : null,
                      ds.source_quotes && ds.source_quotes.length
                        ? renderSourceQuotes(ds.source_quotes, ds.id)
                        : null
                    )
                  : null
              ),
              el(
                "td",
                { style: { whiteSpace: "nowrap" } },
                el("div", { style: { fontFamily: "var(--font-mono)", fontSize: "12px" } }, ds.as_of),
                el("div", { style: { color: "var(--muted)", fontSize: "12px" } }, ds.cadence)
              ),
              el(
                "td",
                {},
                role && role.archived
                  ? el("span", { class: "badge", style: { opacity: 0.72, marginBottom: "4px" } }, "archive")
                  : [
                      ...ds.dashboards.map((d) =>
                        el(
                          "a",
                          {
                            href: role && role.tab && role.tab[0] === d ? buildHash(role.tab[0], role.tab[1]) : buildHash(d),
                            class: "badge",
                            style: { marginRight: "4px", marginBottom: "4px" },
                          },
                          role && role.tab && role.tab[0] === d ? `${d}/${role.tab[1]}` : d
                        )
                      ),
                      role && role.tab && !ds.dashboards.includes(role.tab[0])
                        ? el(
                            "a",
                            {
                              href: buildHash(role.tab[0], role.tab[1]),
                              class: "badge",
                              style: { marginRight: "4px", marginBottom: "4px" },
                            },
                            `${role.tab[0]}/${role.tab[1]}`
                          )
                        : null,
                    ],
                role && role.note
                  ? el("div", { style: { color: "var(--muted)", fontSize: "11.5px", marginTop: "2px", lineHeight: 1.35 } }, role.note)
                  : null
              ),
              el(
                "td",
                {},
                el(
                  "div",
                  {},
                  ds.files.map((f, i) =>
                    el(
                      "span",
                      {},
                      i > 0 ? " · " : "",
                      el("a", { href: datasetFileUrl(ds.id, f.path), download: `${ds.id}-${f.path}` }, f.path),
                      f.rows != null ? ` (${f.rows})` : ""
                    )
                  )
                ),
                el(
                  "div",
                  { style: { fontSize: "12px", color: "var(--muted)", marginTop: "3px" } },
                  "Upstream: ",
                  renderSourceLinks(sourceList(ds)),
                  " · ",
                  el("a", { href: datasetGithubUrl(ds.id, "meta.json"), target: "_blank", rel: "noopener" }, "meta.json"),
                  ds.pipeline && ds.pipeline.build_script
                    ? [
                        " · ",
                        el("a", { href: datasetGithubUrl(ds.id, ds.pipeline.build_script), target: "_blank", rel: "noopener" }, ds.pipeline.build_script),
                      ]
                    : null,
                  ds.pipeline && ds.pipeline.archived_sources && ds.pipeline.archived_sources.length
                    ? [
                        " · ",
                        el(
                          "a",
                          { href: datasetGithubUrl(ds.id, ds.pipeline.sources_manifest), target: "_blank", rel: "noopener" },
                          `${ds.pipeline.archived_sources.length} archived`
                        ),
                      ]
                    : null,
                  ds.pipeline && ds.pipeline.audit_artifacts && ds.pipeline.audit_artifacts.length
                    ? ds.pipeline.audit_artifacts.map((art) => [
                        " · ",
                        el("a", { href: datasetFileUrl(ds.id, art), target: "_blank", rel: "noopener" }, art.split("/").pop()),
                      ])
                    : null
                )
              )
            );
          })
        )
      )
    )
  );
}
