// When the gold studies' paper books start on the desk (premium-paper-service settings.G56_START_T): flat until that minute, a
// few minutes after their deploy, then forward on Delta XAUTUSD; nothing before it is back-filled. Keep the two in step.
export const G56_START = "2026-12-24T16:30:00Z";
/** The four 4-hour originals added on 25 Dec (settings.G56B_START_T, catalog.G56B_IDS). */
export const G56B_START = "2026-12-25T07:00:00Z";
export const G56B_IDS = ["GLD-SF0484", "GLD-SF0469", "GLD-SF0023", "GLD-SF0310"];
/** The originals added on 1 Jan 2027 (settings.G56C_START_T, catalog.G56C_IDS). */
export const G56C_START = "2027-01-01T11:00:00Z";
export const G56C_IDS = ["GLD-SF0205", "GLD-SF0324"];
export const g56Start = (id: string): string => (G56B_IDS.includes(id) ? G56B_START : G56C_IDS.includes(id) ? G56C_START : G56_START);
/** The books with no Factory (SF) strategy in them trade gold's own week; the others trade weekends too (catalog.G56_ALL_WEEK). */
export const g56AllWeek = (id: string): boolean => id.includes("-SF") || (id.startsWith("GLD-MIX-") && id !== "GLD-MIX-02");
