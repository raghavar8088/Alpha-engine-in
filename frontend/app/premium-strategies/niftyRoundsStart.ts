// When the forty accounts of rounds 1,000 and 1,900 start on the paper desk (premium-paper-service settings.NR_START_T and nifty_rounds_job/rounds.sh): flat
// until that NSE open, then forward on the recorded NIFTY option chain; nothing before it is back-filled. Keep the three in step.
export const R1000 = "nifty_round1000";
export const R1900 = "nifty_round1900";
export const ROUNDS_START = "2026-12-31T03:45:00Z";
/** The round a study of these two lists belongs to, or null for any other study. */
export const roundOf = (study: string | null | undefined): 1000 | 1900 | null => (study === R1000 ? 1000 : study === R1900 ? 1900 : null);
