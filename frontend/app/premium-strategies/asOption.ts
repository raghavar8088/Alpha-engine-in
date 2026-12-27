// The index strategies on the real option (27 Dec 2026, the owner: "change the 267 index strategies to option data").
// For each trade an index strategy takes, the paper desk keeps two records: its index record (other desks read it, so it
// stays as it is) and the option trade the same signal gives, under the market's name plus "_IXO" (premium-paper-service
// ix_options.py). The pages show the option one under the strategy's own market name. The markets switched over are in the
// desk's status ("as_option"); with none, every list passes through unchanged.
const SUFFIX = "_IXO";
let shown: ReadonlySet<string> = new Set();

/** Called with each summary the page reads, before any list of trades is asked for. */
export function setAsOption(status: unknown) {
  const l = (status as { as_option?: unknown } | null | undefined)?.as_option;
  shown = new Set(Array.isArray(l) ? l.map(String) : []);
}

/** An account's trades as the page shows them: one record a trade, on the instrument the strategy is shown on. */
export function asShown<T extends { mkt?: string | null }>(rows: T[]): T[] {
  if (!rows.some((t) => shown.has(String(t.mkt)) || String(t.mkt).endsWith(SUFFIX))) return rows;
  return rows.flatMap((t) => {
    const m = String(t.mkt ?? "");
    if (!m.endsWith(SUFFIX)) return shown.has(m) ? [] : [t];
    const own = m.slice(0, -SUFFIX.length);
    return shown.has(own) ? [{ ...t, mkt: own }] : [];
  });
}
