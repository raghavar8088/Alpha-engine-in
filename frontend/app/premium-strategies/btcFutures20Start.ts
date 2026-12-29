// When places 11 to 20 of the Top 20 BTC Futures start on the paper desk (premium-paper-service/btc_fut20/start.py): all ten at this one minute, a few
// minutes after their deploy, then forward on Delta BTCUSD; nothing before it is back-filled. Keep the two in step.
export const BTF_START = "2026-12-29T15:45:00+00:00";
/** Those ten accounts' source on the desk: BTF-11 to BTF-20. Places 1 to 10 are BTC Top Grades accounts (BTG-01 to BTG-10), with a start of their own. */
export const BTF = "btc_futures_top20";
/** All twenty as one board (Segments' lockStudy; goldWinnersIds.ts says which accounts are on it). */
export const BTF20 = "btc_futures_top20_all";
/** An account's place in its search table, 1 to 20: BTG-01 is #1, BTF-20 is #20, BT25-07 is #7. */
export const btfPlace = (id: string) => Number(id.split("-")[1]);
