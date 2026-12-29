// When the fifty gold option buyers start on the paper desk (premium-paper-service gold_options50/start.py): flat until gold's trading day of 29 Dec 2026
// opens, then forward on Delta's recorded XAUT option quotes; nothing before it is back-filled. Keep the two in step.
export const GOB_START = "2026-12-28T23:00:00Z";
/** The accounts' source on the desk (catalog.GOB). */
export const GOB = "gold_option_top50";

/** The twenty best of round 50 on a board of their own (29 Dec 2026, the owner's ask and name): the accounts GOB-01 to GOB-20 again, in the order of their
 *  score. No new accounts, so nothing counts twice: this key names a board and is never an account's source. */
export const GOB20 = "gold_option_top20_r50";
export const GOB20_NAME = "Top Graded Strategies: Gold Options Scalping, Round 50";
export const GOB20_IDS = new Set(Array.from({ length: 20 }, (_, i) => `GOB-${String(i + 1).padStart(2, "0")}`));
