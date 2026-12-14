import { el, renderSourceQuotes } from "../components.js";
import { datasetFileUrl, datasetGithubUrl, getManifest } from "../data.js";
import { buildHash } from "../router.js";

export async function renderDatasetsCatalog(container) {
  const manifest = await getManifest();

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
          manifest.datasets.map((ds) =>
            el(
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
                (ds.description && ds.description.length) || (ds.source_quotes && ds.source_quotes.length)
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
                ds.dashboards.map((d) =>
                  el("a", { href: buildHash(d), class: "badge", style: { marginRight: "4px", marginBottom: "4px" } }, d)
                )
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
                  el("a", { href: ds.source_url, target: "_blank", rel: "noopener" }, ds.source_name),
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
            )
          )
        )
      )
    )
  );
}
