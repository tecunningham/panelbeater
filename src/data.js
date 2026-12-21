/**
 * Cached dataset & provenance metadata loader.
 * All data lives directly under ./datasets/<id>/ for zero-copy GitHub Pages serving.
 */

import * as d3 from "d3";
import { REPO_BRANCH, REPO_GITHUB_URL } from "./theme.js";

const cache = new Map();

async function fetchCached(url, parser) {
  if (!cache.has(url)) {
    const p = fetch(url).then(async (res) => {
      if (!res.ok) {
        throw new Error(`Failed to load ${url} (HTTP ${res.status})`);
      }
      const text = await res.text();
      return parser(text);
    });
    cache.set(url, p);
  }
  return cache.get(url);
}

export function datasetFileUrl(id, filename = "data.csv") {
  return `datasets/${encodeURIComponent(id)}/${filename}`;
}

export function datasetGithubUrl(id, filename = "") {
  const base = `${REPO_GITHUB_URL}/tree/${REPO_BRANCH}/datasets/${encodeURIComponent(id)}`;
  if (!filename || filename.endsWith("/")) return filename ? base + "/" + filename : base;
  return `${REPO_GITHUB_URL}/blob/${REPO_BRANCH}/datasets/${encodeURIComponent(id)}/${filename}`;
}

export async function getManifest() {
  return fetchCached("datasets/manifest.json", (t) => JSON.parse(t));
}

export async function getMeta(id) {
  return fetchCached(`datasets/${encodeURIComponent(id)}/meta.json`, (t) => JSON.parse(t));
}

export async function loadCsv(id, filename = "data.csv", rowMapper = null) {
  const url = datasetFileUrl(id, filename);
  const raw = await fetchCached(url, (t) => d3.csvParse(t));
  return rowMapper ? raw.map(rowMapper) : raw;
}

/**
 * Load optional per-dataset annotations.json (see datasets/SCHEMA.md).
 * Returns [] if the dataset has no annotations.json file.
 */
export async function loadAnnotations(id) {
  const url = datasetFileUrl(id, "annotations.json");
  if (!cache.has(url)) {
    const p = fetch(url)
      .then(async (res) => {
        if (!res.ok) return [];
        const parsed = JSON.parse(await res.text());
        return Array.isArray(parsed?.annotations) ? parsed.annotations : [];
      })
      .catch(() => []);
    cache.set(url, p);
  }
  return cache.get(url);
}

/** The full manifest preserves retrieval timestamps, original URLs and local checksums. */
export async function getSourceArchive(id) {
  const manifest = await fetchCached(datasetFileUrl(id, "sources/sources.json"), JSON.parse);
  return manifest.sources;
}
