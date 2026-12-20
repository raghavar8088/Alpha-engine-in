// When the history test's top 10 paper books start on the desk (premium-paper-service settings.HV_START_T): flat until
// this minute, forward from it; nothing before it is back-filled. Kept apart from histTop10Data.ts so tradingDays.ts and
// the boards read it without loading the backtest tables.
export const HV_START = "2026-12-20T18:20:00Z";
