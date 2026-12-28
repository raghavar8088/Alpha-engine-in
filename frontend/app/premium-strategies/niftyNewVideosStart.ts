// When the NIFTY option buyers from the new YouTube videos start on the paper desk (premium-paper-service settings.NB_START_T): flat until this NSE
// open, then forward on the recorded NIFTY option chain; nothing before it is back-filled. Keep the two in step.
export const NNV_START = "2026-12-28T03:45:00Z";
/** NB-401 to NB-500, added on the evening of 28 Dec 2026 (settings.NB5_START_T): they begin with the next NSE open. */
export const NNV5_START = "2026-12-29T03:45:00Z";
export const nnvStart = (id: string): string => (id > "NB-400" ? NNV5_START : NNV_START);
