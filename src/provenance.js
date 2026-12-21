import { resolveInputs } from "./series-sources.js";
import { el } from "./dom.js";
import { datasetFileUrl, datasetGithubUrl, getSourceArchive, loadCsv } from "./data.js";

const link = (href, label) => el("a", { href, title: href, target: "_blank", rel: "noopener" }, label);
const code = (id, path) => link(datasetGithubUrl(id, path), path);
const dateOf = row => row.retrieved_at || row.fetched_at || "";
const matchFile = (file, pattern) => pattern.endsWith("/") ? file.startsWith(pattern) : file === pattern;

// Manifests also contain pinned tables from sibling datasets (../../id/file.csv).
function archivePath(id, filename) {
  const sibling = filename.match(/^\.\.\/\.\.\/([^/]+)\/(.+)$/);
  return sibling ? [sibling[1], sibling[2]] : [id, "sources/" + filename];
}

function verifyButton(url, hash) {
  if (!hash || !window.crypto?.subtle) return null;
  const button = el("button", { type: "button", class: "prov-check", title: "Compare this local file with the archived SHA-256" }, "Check local file");
  button.onclick = async () => {
    button.disabled = true;
    button.textContent = "Checking…";
    try {
      const res = await fetch(url, { cache: "no-cache" });
      if (!res.ok) throw new Error(res.status);
      const bytes = await crypto.subtle.digest("SHA-256", await res.arrayBuffer());
      const actual = Array.from(new Uint8Array(bytes), n => n.toString(16).padStart(2, "0")).join("");
      button.textContent = actual === hash ? "Local hash matches" : "Local hash mismatch";
      button.classList.toggle("fe-fail", actual !== hash);
    } catch {
      button.textContent = "Check failed · retry";
    } finally {
      button.disabled = false;
    }
  };
  return button;
}

function sourceRow(id, row, original) {
  if (row.unavailable) {
    return el("li", { class: "prov-path" },
      el("div", { class: "prov-urls" }, el("strong", {}, "Source URL"), link(row.unavailable, row.unavailable),
        el("span", { class: "prov-note" }, "Pull date and status unreported")),
      el("div", { class: "prov-archive" }, el("strong", {}, "No local copy archived")));
  }
  const [localId, path] = archivePath(id, row.filename);
  const urls = row.citations?.length ? row.citations : row.extract_script && row.originals?.length
    ? row.originals.map(r => r.url) : [original || row.original_url || row.url];
  const archive = datasetFileUrl(localId, path);
  const date = dateOf(row);
  const status = row.pull_status || "Archived · pull status unreported";
  const local = row.filename.startsWith("../../") || !row.url;
  const stamp = local ? "Archive date" : "Last recorded pull";
  return el("li", { class: "prov-path" },
    el("div", { class: "prov-urls" },
      el("strong", {}, "Source URL"),
      urls.map(url => /^https?:\/\//.test(url) ? link(url, url) : el("span", {}, url || "No URL recorded")),
      el("span", { class: "prov-note", title: date }, `${stamp} · ${date.slice(0, 10) || "Unknown"} · ${status}`)),
    el("div", { class: "prov-archive" },
      el("strong", {}, row.extract_script ? "Local extract" : "Local archive"),
      row.extract_script && code(localId, row.extract_script),
      link(datasetGithubUrl(localId, path), `${localId}/${path}`),
      el("span", { class: "prov-note" }, link(archive, "Open file"), verifyButton(archive, row.sha256))));
}

function step(label, contents) {
  return el("div", { class: "prov-step" }, el("strong", {}, label), contents);
}

/** A path per archived source, merging at the common processing steps. */
export function renderProvenance({ datasetId, primaryFile, meta, file, sources, provenance }) {
  const config = provenance || {};
  if (config.choices?.length) {
    const select = el("select", { class: "ctrl-select", "aria-label": "Trace a series" },
      config.choices.map(({label}, i) => el("option", { value: i }, label)));
    const target = el("div");
    const update = () => target.replaceChildren(renderProvenance({
      datasetId, primaryFile, meta, sources, file, provenance: config.choices[select.selectedIndex],
    }));
    select.onchange = update;
    update();
    return el("div", {}, el("label", { class: "prov-picker" }, "Trace a series ", select), target);
  }
  const id = config.dataset || datasetId;
  const manifest = link(datasetGithubUrl(id, "sources/sources.json"), "Source manifest ↗");
  const box = el("section", { class: "provenance", "aria-label": "Data provenance" });
  const head = el("div", { class: "prov-head" }, el("strong", {}, "Data provenance"), manifest);
  box.append(head);
  const archive = config.unavailable ? Promise.resolve([{ unavailable: config.unavailable }]) : getSourceArchive(id);
  archive.then(async entries => {
    const rows = entries.filter(r => !/(^|\/)LICENSE(\.md)?$/i.test(r.filename));
    const { files: patterns, citations } = await resolveInputs(id, config, rows, loadCsv);
    if (!patterns.length && file?.startsWith("sources/")) patterns.push(file.slice(8));
    // A dossier without file-level links stays explicitly dataset-wide.
    // Prioritise credited URLs without hiding other possible dependencies.
    const credited = new Set(sources.map(s => s.url).filter(Boolean));
    rows.sort((a, b) => Number(credited.has(b.url)) - Number(credited.has(a.url)) ||
      dateOf(b).localeCompare(dateOf(a)));
    const matched = rows.filter(r => patterns.some(p => matchFile(r.filename, p)));
    const complete = patterns.length && patterns.every(p => matched.some(r => matchFile(r.filename, p)));
    const scope = complete ? matched : rows;
    if (!scope.length) {
      box.append(el("p", {}, "No archived inputs recorded."));
      return;
    }
    const seriesSpecific = config.all || complete;
    const newest = scope.filter(r => r.url && !r.filename.startsWith("../../")).map(dateOf).sort().at(-1);
    const summary = config.unavailable ? el("span", {}, "Source only") : el("span", {}, seriesSpecific ? "Series inputs" : "Dataset inputs",
      ` · ${scope.length} file${scope.length > 1 ? "s" : ""}`,
      newest && ` · latest recorded pull ${newest.slice(0, 10)}`);
    head.firstChild.after(summary);
    const paths = el("ul", { class: "prov-paths" });
    const addRows = rows => paths.append(...rows.map(r => {
      const transcription = r.filename === "upstream/other/transcriptions.csv";
      return sourceRow(id, transcription ? { ...r, citations } : r, r.filename?.startsWith("../../") ? config.original : null);
    }));
    addRows(scope.slice(0, 2));
    if (scope.length > 2) {
      const more = el("button", { type: "button", class: "prov-check" }, `Show all ${scope.length} files`);
      more.onclick = () => {
        const expanded = paths.querySelectorAll("li").length > 2;
        if (expanded) {
          Array.from(paths.children).slice(2).forEach(child => child.remove());
        } else {
          addRows(scope.slice(2));
        }
        more.textContent = expanded ? `Show all ${scope.length} files` : "Show fewer";
      };
      head.append(more);
    }
    const scripts = config.scripts || [];
    const prep = config.prepare || [];
    const dependencies = (config.dependencies || []).flatMap(([parent, ...paths]) =>
      paths.map(p => link(datasetGithubUrl(parent, p), parent + "/" + p)));
    const files = config.outputs || [primaryFile];
    const flow = el("div", { class: "prov-flow" }, paths,
      config.intermediate && step("Prepare", [...prep.map(p => code(id, p)), link(datasetGithubUrl(id, "build.py"), id + "/build.py"), config.intermediate.map(p => code(id, p))]),
      step("Process", [...dependencies, ...scripts.map(p => code(datasetId, p)), link(datasetGithubUrl(datasetId, meta.pipeline.build_script), config.intermediate ? datasetId + "/" + meta.pipeline.build_script : meta.pipeline.build_script)]),
      step("Chart data", files.map(p => link(datasetFileUrl(datasetId, p), p))));
    box.append(flow);
    if (config.note) box.append(el("div", { class: "prov-note" }, config.note));
    if (!seriesSpecific && rows.length > 1) {
      box.append(el("div", { class: "prov-note" }, "This archive covers the whole dataset. Individual inputs may feed other charts."));
    }
  }).catch(() => box.append(el("p", {}, "Could not load the archive list. See the source manifest for retrieval records.")));
  return box;
}
