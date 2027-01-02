// What the factor columns of Premium Strategies (app/premium-strategies/factors.tsx) need of a backtest's single trades: x.bin and v_x.bin beside each
// backtest's files, one row a strategy: [weeks in profit, weeks, sum of the squared results, its five biggest winners]. Worked out with the page's own readers.
// Run it again whenever one of those backtests is made anew (from the folder frontend; Node 24 or newer):
//   node scripts/make-factor-files.mjs <in_options|crypto|gold|in_equity> <o|v>      the strategies, or their versions
//   node scripts/make-factor-files.mjs nb                                            the versions and originals of the new NIFTY videos
// It stops without writing when a row's trades do not add up to the figures of its board. A trade still open on the last day counts, as on the board.
import { registerHooks } from "node:module"; import { existsSync, readFileSync, writeFileSync } from "node:fs"; import { gzipSync } from "node:zlib"; import { fileURLToPath } from "node:url";
registerHooks({ resolve(s, c, n) { if (s.startsWith(".") && c.parentURL && !/\.[a-z]+$/.test(s)) for (const e of [".ts", ".tsx"]) { const u = new URL(s + e, c.parentURL); if (existsSync(fileURLToPath(u))) return n(u.href, c); } return n(s, c); } });
const P = fileURLToPath(new URL("../", import.meta.url)), A = new URL("../app/premium-strategies/", import.meta.url).href, [tab, set] = process.argv.slice(2);
globalThis.fetch = async (u) => { try { return new Response(readFileSync(`${P}public${String(u).split("?")[0]}`)); } catch { return new Response("", { status: 404 }); } };
const M = await import(`${A}factorMath.ts`);
let rows, load, file;
if (tab === "nb") { const N = await import(`${A}nnvVersionsData.ts`), t = await N.loadTest(), o = await N.loadOriginals(); file = "public/nb-ver/x.bin";
  rows = [...t.rows.map((r) => [r, false]), ...o.rows.map((r) => [r, true])]; load = ([r, orig]) => N.loadTestTrades(r, orig); }
else { const { KITS } = await import(`${A}btKits.ts`), k = KITS[tab], B = await import(`${A}btData.ts`), V = await import(`${A}verData.ts`); file = `public${k.dir}/${set === "v" ? "v_" : ""}x.bin`;
  rows = (set === "v" ? (await V.loadVersions(k)).rows : (await B.loadBacktest(k)).rows).map((r) => [r]); load = ([r]) => (set === "v" ? V.loadVerTrades(r, k) : B.loadBtTrades(r, k)); }
const t0 = Date.now(), out = []; let bad = 0, n = 0, worst = 0; const say = [];
for (const it of rows) {
  const r = it[0]; if (!r.trades) { out.push([]); continue; }
  const c = M.countTrades((await load(it)).map((t) => ({ ...t, open: false })), null), w = M.weeksOf(c.days); n += c.n;
  const off = Math.max(Math.abs(c.realised - r.pnl), Math.abs(c.won - r.won), Math.abs(c.lost - r.lost)); worst = Math.max(worst, off);
  if (c.n !== r.trades || off > Math.max(1, r.trades / 2)) { bad++; if (say.length < 5) say.push(`${r.key} trades ${c.n}/${r.trades} pnl ${c.realised}/${r.pnl} won ${c.won}/${r.won} lost ${c.lost}/${r.lost}`); }
  if (r.days.length) { const d = M.weeksOf(r.days); if (d[0] !== w[0] || d[1] !== w[1]) { bad++; if (say.length < 5) say.push(`${r.key} weeks ${w}/${d}`); } }
  out.push([...w, c.x.sq, ...c.x.top]);
}
if (bad) { console.log(`NOT written: ${bad} rows do not add up\n  ${say.join("\n  ")}`); process.exit(1); }
const z = gzipSync(Buffer.from(JSON.stringify(out)), { level: 9 }); writeFileSync(P + file, z);
console.log(tab, set ?? "", rows.length, "rows", n, "trades; largest difference", Math.round(worst), "rupees;", file, Math.round(z.length / 1024), "KB,", ((Date.now() - t0) / 1000).toFixed(1), "s");
