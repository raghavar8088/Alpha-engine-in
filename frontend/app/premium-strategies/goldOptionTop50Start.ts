// When the fifty gold option buyers start on the paper desk (premium-paper-service gold_options50/start.py): flat until gold's trading day of 29 Dec 2026
// opens, then forward on Delta's recorded XAUT option quotes; nothing before it is back-filled. Keep the two in step.
export const GOB_START = "2026-12-28T23:00:00Z";
/** The accounts' source on the desk (catalog.GOB). */
export const GOB = "gold_option_top50";
