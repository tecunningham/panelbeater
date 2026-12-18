// Run in a browser console on https://api.msrc.microsoft.com/cvrf/v3.0/updates (the build environment
// cannot reach that host). Prints sources/msrc-severity-by-month.csv.
// Counting rule: the same as ../curve-bending-series/sources/cyber-microsoft/fetch.py (entries whose CNA
// note says Microsoft or is absent, Chromium titles dropped, dated by earliest revision across documents).
// Severity: Threats entries of Type 3 carry Microsoft's rating per affected product; the most severe is kept.
const CUT = '2026-12-06';
const get = async p => (await fetch('/cvrf/v3.0/' + p, {headers: {Accept: 'application/json'}})).json();
const docs = (await get('updates')).value
  .filter(u => (u.DocumentTitle || '').includes('Security Updates') && (u.InitialReleaseDate || '9999').slice(0, 10) <= CUT)
  .map(u => u.ID).sort();
const cves = {};
for (const id of docs) {
  for (const e of (await get('cvrf/' + id)).Vulnerability || []) {
    const cve = e.CVE || ''; if (!cve.startsWith('CVE-')) continue;
    const n8 = (e.Notes || []).find(n => n.Type === 8); if (n8 && n8.Title !== 'Microsoft') continue;
    if (((e.Title || {}).Value || '').startsWith('Chromium:')) continue;
    const dates = (e.RevisionHistory || []).filter(r => r.Date).map(r => r.Date.slice(0, 10)).sort(); if (!dates.length) continue;
    const r = cves[cve] || (cves[cve] = {i: dates[0], s: new Set()}); if (dates[0] < r.i) r.i = dates[0];
    for (const t of e.Threats || []) if (t.Type === 3) r.s.add(((t.Description || {}).Value || '').trim());
  }
}
const ORD = ['Critical', 'Important', 'Moderate', 'Low'], m = {};
for (const r of Object.values(cves)) { if (r.i > CUT) continue;
  const k = r.i.slice(0, 7) + ',' + (ORD.find(o => r.s.has(o)) || 'Unrated'); m[k] = (m[k] || 0) + 1; }
const rank = k => k.slice(0, 8) + [...ORD, 'Unrated'].indexOf(k.slice(8));
console.log('month,severity,count\n' + Object.keys(m).sort((a, b) => rank(a) < rank(b) ? -1 : 1).map(k => k + ',' + m[k]).join('\n'));
