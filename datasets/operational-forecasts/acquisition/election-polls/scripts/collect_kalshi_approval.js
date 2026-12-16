// Run in a browser console on https://kalshi.com (the public API allows cross-origin requests from
// there; the build environment cannot reach it). Prints data/kalshi_rcp_approval_weekly.csv.
// Series KXAPRPOTUS (formerly APRPOTUS): weekly markets on the RealClearPolitics presidential
// approval average. Settled markets older than about two months are under /historical/.
const B = 'https://api.elections.kalshi.com/trade-api/v2';
const get = async u => { for (let i = 0; i < 6; i++) { try { const r = await fetch(u);
  if (r.status === 429) { await new Promise(z => setTimeout(z, 1500 * (i + 1))); continue; }
  if (!r.ok) return {__status: r.status}; return await r.json(); } catch (e) { await new Promise(z => setTimeout(z, 1000)); } }
  return {__status: 'fail'}; };
let mk = [];
for (const [path, src] of [['/historical/markets', 'h'], ['/markets', 'l']]) { let cur = '';
  do { const j = await get(`${B}${path}?series_ticker=KXAPRPOTUS&limit=1000${cur ? '&cursor=' + encodeURIComponent(cur) : ''}`);
    if (j.__status) break;
    for (const m of j.markets || []) mk.push({src, t: m.ticker, e: m.event_ticker, sub: m.yes_sub_title, res: m.result,
      ev: m.expiration_value, open: m.open_time, close: m.close_time});
    cur = j.cursor; } while (cur); }
const seen = new Set(); mk = mk.filter(m => !seen.has(m.t) && seen.add(m.t));
// Hourly candles: [end_ts, yes bid close, yes ask close]. Field names differ between the two endpoints.
const f = (o, k) => { if (!o) return null; const v = o[k + '_dollars'] ?? o[k]; return v == null ? null : +v; };
const cs = {};
for (const m of mk) { const s = Math.floor(new Date(m.open) / 1000) - 3600, e = Math.floor(new Date(m.close) / 1000) + 3600;
  const u = m.src === 'h' ? `${B}/historical/markets/${m.t}/candlesticks` : `${B}/series/KXAPRPOTUS/markets/${m.t}/candlesticks`;
  const j = await get(`${u}?start_ts=${s}&end_ts=${e}&period_interval=60`);
  cs[m.t] = (j.candlesticks || []).map(c => [c.end_period_ts, f(c.yes_bid, 'close'), f(c.yes_ask, 'close')]); }

const num = s => (String(s).match(/-?\d+(\.\d+)?/g) || []).map(Number);
// Bin edges from the contract subtitle ("40.4% to 40.6%", "41.9% or higher", "Above 38.5", "Below 36.8").
const bin = m => { const s = m.sub || '', n = num(s);
  if (/ to /.test(s) && n.length >= 2) return [n[0] - 0.05, n[1] + 0.05];
  if (/higher|above/i.test(s)) return [/or (higher|above)/i.test(s) ? n[0] - 0.05 : n[0] + 0.05, Infinity];
  if (/lower|below/i.test(s)) return [-Infinity, /or (lower|below)/i.test(s) ? n[0] + 0.05 : n[0] - 0.05];
  return null; };
// Settled value: the number Kalshi recorded, else the midpoint of the winning bin (exact = 0).
const real = x => { const w = x.ms.find(m => m.res === 'yes'); if (!w) return null; const b = bin(w), n = num(w.ev);
  if (w.ev && !/ to /.test(w.ev) && n.length === 1) return {v: n[0], exact: 1};
  if (b && isFinite(b[0]) && isFinite(b[1])) return {v: +((b[0] + b[1]) / 2).toFixed(2), exact: 0};
  return {v: null, exact: 0}; };
// Market-implied median h hours before close: last hourly mid-quote of every bin, normalised to sum
// to one, linear interpolation inside the median bin (open-ended bins treated as 0.3 wide).
const fc = (x, h) => { const T = new Date(x.close) / 1000 - h * 3600; const q = [];
  for (const m of x.ms) { const b = bin(m); if (!b) return {}; let c = null;
    for (const k of cs[m.t] || []) { if (k[0] <= T) c = k; else break; }
    if (!c || !Number.isFinite(c[1]) || !Number.isFinite(c[2])) return {};
    q.push({b, p: (c[1] + c[2]) / 2, sp: c[2] - c[1]}); }
  const S = q.reduce((s, z) => s + z.p, 0), sp = q.reduce((s, z) => s + z.sp, 0) / q.length;
  if (!(S >= 0.6 && S <= 1.6)) return {};
  q.sort((a, b) => a.b[0] - b.b[0]); let cum = 0, med = null;
  for (const z of q) { const p = z.p / S;
    if (p > 0 && cum + p >= 0.5 - 1e-9 && med == null) { const lo = isFinite(z.b[0]) ? z.b[0] : z.b[1] - 0.3,
      hi = isFinite(z.b[1]) ? z.b[1] : z.b[0] + 0.3; med = lo + (hi - lo) * Math.max(0, 0.5 - cum) / p; }
    cum += p; }
  return med == null ? {} : {med, sp}; };

const ev = {}; for (const m of mk) (ev[m.e] ??= []).push(m);
const E = Object.entries(ev).map(([e, ms]) => ({e, ms, close: ms[0].close, open: ms[0].open})).sort((a, b) => a.close < b.close ? -1 : 1);
// Weekly events only: open 4.5-8.5 days, at least six bins, settled.
const W = E.filter(x => { const d = (new Date(x.close) - new Date(x.open)) / 864e5;
  return d >= 4.5 && d <= 8.5 && x.ms.length >= 6 && x.ms.some(m => m.res === 'yes'); });
const rows = []; let prev = null;
for (const x of W) { const r = real(x);
  const g = h => { const o = fc(x, h); return o.med != null && o.sp <= 0.15 ? o.med.toFixed(2) : ''; };  // mean bid-ask spread <= 15 cents
  const gap = prev ? (new Date(x.close) - new Date(prev.close)) / 864e5 : null;
  const pv = prev && gap >= 6 && gap <= 8 && prev.r && prev.r.v != null ? prev.r.v : '';  // previous week's settled value
  rows.push([x.e.replace(/^(KX)?APRPOTUS-/, ''), x.close.slice(0, 10), r && r.v != null ? r.v : '', r ? r.exact : '', pv,
             g(24), g(72), g(144), x.ms.length].join(','));
  prev = {close: x.close, r}; }
console.log('event,close_date,realized,exact,prev_realized,median_h24,median_h72,median_h144,n_bins\n' + rows.join('\n'));
