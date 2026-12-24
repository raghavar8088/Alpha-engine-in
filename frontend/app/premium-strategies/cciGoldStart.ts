// When the SF0451 versions' paper books start on the desk (premium-paper-service settings.CCI_START_T and CCI2_START_T): flat
// until that minute, a few minutes after their deploy, then forward on Delta XAUTUSD, weekends too; nothing before it is
// back-filled. Keep them in step.
export const CCI_START = "2026-12-21T20:00:00Z";
export const CCI2_START = "2026-12-24T12:40:00Z";       // the eight added on 24 Dec 2026
/** The eight added on 24 Dec 2026 (catalog.CCI2_IDS). */
export const CCI2_IDS = new Set(["CCI-R208", "CCI-R263", "CCI-R056", "CCI-R286", "CCI-R383", "CCI-R356", "CCI-R093", "CCI-R307"]);
/** When one version's paper account started. */
export const cciStart = (id: string): string => (CCI2_IDS.has(id) ? CCI2_START : CCI_START);
