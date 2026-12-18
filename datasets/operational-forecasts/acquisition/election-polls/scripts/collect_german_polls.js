// Run in a browser console on https://www.wahlrecht.de/ergebnisse/index.htm (the build environment
// cannot reach wahlrecht.de or api.dawum.de). Prints data/german_polls_election_summary.csv.
// Polls: https://api.dawum.de/ (ODC-ODbL). Results: wahlrecht.de result tables, one page per parliament.
const EL = [['saarland',12,'2017-03-26'],['schleswig-holstein',15,'2017-05-07'],['nordrhein-westfalen',10,'2017-05-14'],
  ['bundestag',0,'2017-09-24'],['niedersachsen',9,'2017-10-15'],['bayern',2,'2018-10-14'],['hessen',7,'2018-10-28'],
  ['bremen',5,'2019-05-26'],['europa',17,'2019-05-26'],['brandenburg',4,'2019-09-01'],['sachsen',13,'2019-09-01'],
  ['thueringen',16,'2019-10-27'],['hamburg',6,'2020-02-23'],['baden-wuerttemberg',1,'2021-03-14'],
  ['rheinland-pfalz',11,'2021-03-14'],['sachsen-anhalt',14,'2021-06-06'],['bundestag',0,'2021-09-26'],
  ['berlin',3,'2021-09-26'],['mecklenburg',8,'2021-09-26'],['saarland',12,'2022-03-27'],
  ['schleswig-holstein',15,'2022-05-08'],['nordrhein-westfalen',10,'2022-05-15'],['niedersachsen',9,'2022-10-09'],
  ['berlin',3,'2023-02-12'],['bremen',5,'2023-05-14'],['bayern',2,'2023-10-08'],['hessen',7,'2023-10-08'],
  ['europa',17,'2024-06-09'],['sachsen',13,'2024-09-01'],['thueringen',16,'2024-09-01'],['brandenburg',4,'2024-09-22'],
  ['bundestag',0,'2025-02-23'],['hamburg',6,'2025-03-02'],['baden-wuerttemberg',1,'2026-03-08'],
  ['rheinland-pfalz',11,'2026-03-22'],['sachsen-anhalt',14,'2026-09-06'],['mecklenburg',8,'2026-09-20'],
  ['berlin',3,'2026-09-20']];  // [wahlrecht page, dawum Parliament_ID, election date]
// Party families scored. wahlrecht row name -> family; dawum party id -> family.
const fam = (n, page) => { n = n.replace(/\u00ad/g, '');
  if (/^\(CDU \+ CSU\)|^CDU\/CSU/.test(n)) return 'U';
  if (/^(CDU|CSU)/.test(n)) return page === 'europa' ? null : 'U';
  if (/^SPD/.test(n)) return 'SPD'; if (/FDP/.test(n)) return 'FDP'; if (/GRÜNE/.test(n)) return 'G';
  if (/LINKE/i.test(n)) return 'L'; if (/^AfD/.test(n)) return 'AfD'; if (/BSW/.test(n)) return 'BSW';
  if (/FREIE WÄHLER|^FW|Freie Wähler/.test(n)) return 'FW'; return null; };
const pf = {1:'U',101:'U',102:'U',2:'SPD',3:'FDP',4:'G',5:'L',7:'AfD',8:'FW',14:'FW',23:'BSW'};

// Results missing from wahlrecht's result table, typed from the election row of its poll page.
// Hamburg 2025: https://www.wahlrecht.de/umfragen/landtage/hamburg.htm ("Bürgerschaftswahl am 02.03.2025";
// the result table at ergebnisse/hamburg.htm still ended at 2020 on 2026-12-18).
const LATE = {'hamburg 2025-03-02': {U: 19.8, SPD: 33.5, G: 18.5, FDP: 2.3, L: 11.2, AfD: 7.5, BSW: 1.8}};

const W = {};
for (const page of new Set(EL.map(e => e[0]))) {
  const buf = await (await fetch(page + '.htm')).arrayBuffer();
  let txt = new TextDecoder('utf-8').decode(buf);
  if (/charset=iso-8859/i.test(txt)) txt = new TextDecoder('iso-8859-1').decode(buf);
  W[page] = txt;
}
const D = await (await fetch('https://api.dawum.de/')).json();
const tabs = {};
const table = page => { if (tabs[page]) return tabs[page];
  const d = new DOMParser().parseFromString(W[page], 'text/html');
  const tb = [...d.querySelectorAll('table')].sort((a, b) => b.rows.length - a.rows.length)[0];
  const rows = [...tb.rows]; const cols = []; let ci = 0;
  for (const c of rows[0].cells) { const t = c.textContent.trim(); for (let k = 0; k < c.colSpan; k++) cols[ci++] = t; }
  const years = [...new Set(cols.filter(x => /^\d{4}/.test(x)))]; const res = {}; years.forEach(y => res[y] = {});
  for (const r of rows.slice(2)) { const cells = [...r.cells];
    const f = fam(cells[0].textContent.trim().replace(/\s+/g, ' '), page); let i = 0;
    for (const c of cells) { const lab = cols[i];
      if (f && lab && /^\d{4}/.test(lab) && (i - 1) % 2 === 0) { const v = c.textContent.trim().replace(',', '.');
        if (/^\d/.test(v)) res[lab][f] = (res[lab][f] || 0) + parseFloat(v); }
      i += c.colSpan; } }
  return tabs[page] = {years, res}; };
const S = Object.values(D.Surveys); const out = [];
for (const [page, pid, date] of EL) {
  const T = table(page); let yi = T.years.findIndex(l => l.startsWith(date.slice(0, 4)));
  const late = LATE[page + ' ' + date];  // result not yet in the wahlrecht table: previous election is its last column
  if (yi < 0 && late) yi = T.years.length;
  if (yi < 0) { console.warn('no result column', page, date); continue; }
  const act = late || T.res[T.years[yi]], prev = yi > 0 ? T.res[T.years[yi - 1]] : {};
  const t = new Date(date).getTime();
  // Last poll per institute published 1-21 days before the election.
  const cand = S.filter(s => +s.Parliament_ID === pid).map(s => ({s, lag: (t - new Date(s.Date).getTime()) / 864e5}))
    .filter(x => x.lag > 0 && x.lag <= 21).sort((a, b) => a.lag - b.lag);
  const seen = new Set(); const polls = cand.filter(x => !seen.has(x.s.Institute_ID) && seen.add(x.s.Institute_ID));
  let n = 0, se = 0, sb = 0, lagsum = 0;
  for (const {s, lag} of polls) { const p = {};
    for (const [k, v] of Object.entries(s.Results)) { const f = pf[k]; if (f) p[f] = (p[f] || 0) + v; }
    lagsum += lag;
    for (const f in p) { if (act[f] == null) continue; n++;
      se += Math.abs(p[f] - act[f]); sb += Math.abs((prev[f] || 0) - act[f]); } }
  out.push([date, page, (T.years[yi - 1] || '').replace(/\D+$/, ''), polls.length, n, (se / n).toFixed(3), (sb / n).toFixed(3),
            (lagsum / polls.length).toFixed(1)].join(','));
}
console.log('date,parliament,prev_col,n_polls,n_obs,mae_poll,mae_prev,mean_lag_days\n' + out.join('\n'));
