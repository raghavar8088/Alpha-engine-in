// When the accounts of NIFTY Scalps Round 50 start on the paper desk (premium-paper-service settings.NS50_START_T and NS50B_START_T): the first fifty on
// 29 Dec 2026, NS50-51 to NS50-60 a day later. Flat until that NSE open, then forward on the recorded NIFTY option chain; nothing before it is
// back-filled. Keep them in step.
export const NS50 = "nifty_scalps50";
export const NS50_START = "2026-12-29T03:45:00Z";
export const NS50B_START = "2026-12-30T03:45:00Z";
export const ns50Start = (id: string): string => (id > "NS50-50" ? NS50B_START : NS50_START);
