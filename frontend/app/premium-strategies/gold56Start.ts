// When the gold studies' paper books start on the desk (premium-paper-service settings.G56_START_T): flat until that minute, a
// few minutes after their deploy, then forward on Delta XAUTUSD; nothing before it is back-filled. Keep the two in step.
export const G56_START = "2026-12-24T16:30:00Z";
/** The books with no Factory (SF) strategy in them trade gold's own week; the others trade weekends too (catalog.G56_ALL_WEEK). */
export const g56AllWeek = (id: string): boolean => id.includes("-SF") || (id.startsWith("GLD-MIX-") && id !== "GLD-MIX-02");
