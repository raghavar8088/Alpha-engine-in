// Writes app/premium-strategies/startsLite.ts: only the start of each strategy of four long lists (30 Dec 2026). The rank needs no more than
// that of them, and with the whole lists (2 MB of rules and words) every visit waited for them. Every build runs it (package.json prebuild); by hand:
//   node scripts/make-starts-lite.mjs          write            node scripts/make-starts-lite.mjs --check     exit 1 when it is out of date
import fs from "node:fs"; import path from "node:path"; import { createRequire } from "node:module"; import { fileURLToPath } from "node:url";
const dir = path.join(path.dirname(fileURLToPath(import.meta.url)), "../app/premium-strategies"), require = createRequire(import.meta.url), ts = require("typescript");
const load = (f) => {
  const js = ts.transpileModule(fs.readFileSync(path.join(dir, f), "utf8"), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
  const m = { exports: {} };
  new Function("module", "exports", "require", js)(m, m.exports, (x) => (x.startsWith("./") ? load(`${x.slice(2)}.ts`) : require(x)));
  return m.exports;
};
const by = (rows) => { const o = {}; for (const [id, at] of rows) (o[at ?? ""] ??= []).push(id); return Object.entries(o).map(([at, ids]) => [at, ids.join(" ")]); };
const { SL } = load("shortlistData.ts"), { GV } = load("goldV2Data.ts"), { GSC } = load("goldScalpData.ts"), { IV_BOOKS, IV_SETS } = load("indexV2Data.ts");
const pick = (xs) => by(xs.map((s) => [s.id, s.paperStart]));
const out = `// Made by scripts/make-starts-lite.mjs from shortlistData, goldV2Data, goldScalpData and indexV2Data: never edit by hand.
type Groups = [start: string, ids: string][];
const open = (g: Groups) => new Map(g.flatMap(([at, ids]) => ids.split(" ").map((id): [string, string] => [id, at])));
export const SL_START = open(${JSON.stringify(pick(SL))});
export const GV_STARTS = open(${JSON.stringify(pick(GV))});
export const GSC_STARTS = open(${JSON.stringify(pick(GSC))});
/** each book's batch (list, search, search3 or its set) and each set's start */
export const IV_BATCH_OF = open(${JSON.stringify(by(IV_BOOKS.map(([id, b]) => [id, b])))});
export const IV_SET_START: [string, string][] = ${JSON.stringify(IV_SETS.map((s) => [s.id, s.start]))};
`;
const file = path.join(dir, "startsLite.ts"), had = fs.existsSync(file) ? fs.readFileSync(file, "utf8").replace(/\r\n/g, "\n") : "";
if (process.argv.includes("--check")) { if (had !== out) { console.error("startsLite.ts is out of date"); process.exit(1); } console.log("startsLite.ts is up to date"); }
else { fs.writeFileSync(file, out); console.log(`startsLite.ts: ${(out.length / 1024).toFixed(1)} KB for ${SL.length + GV.length + GSC.length + IV_BOOKS.length} strategies`); }
