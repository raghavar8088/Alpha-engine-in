// When the gold month's top 20 at 10x start on the paper desk (premium-paper-service settings.GOLD20_START_T): flat until this minute, about 45
// minutes after their deploy, then forward on Delta XAUTUSD; nothing before it is back-filled. Keep the two in step.
export const GOLD20_START = "2026-12-25T07:00:00Z";
/** The Strategy Factory ones and the CCI breakout trade weekends too; the others follow gold's own week (catalog.G56_ALL_WEEK). */
export const gold20AllWeek = (id: string): boolean => id.includes("-SF") || id.includes("-CCI-");
