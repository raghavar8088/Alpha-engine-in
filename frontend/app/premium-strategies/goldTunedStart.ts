// When the 400 tuned gold versions' paper books start on the desk (premium-paper-service settings.TUNED_START_T): flat until that
// minute, a few minutes after their deploy, then forward on Delta XAUTUSD; nothing before it is back-filled. Keep the two in step.
export const GT_START = "2026-12-24T17:35:00Z";
/** The same for the 50 accounts at 10x (settings.TUNED10_START_T). */
export const GT10_START = "2026-12-24T18:35:00Z";
/** The Factory (SF) versions trade weekends too; the others keep gold's own week (catalog.G56_ALL_WEEK). */
export const gtAllWeek = (id: string): boolean => id.startsWith("GLD-SF");
