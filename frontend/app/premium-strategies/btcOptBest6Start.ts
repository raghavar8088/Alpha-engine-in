// When the six Bitcoin option-buying versions start on the paper desk (premium-paper-service settings.BOV_START_T): flat until this
// minute, a few minutes after their deploy, then forward on Delta's recorded BTC option quotes; nothing before it is back-filled.
// Keep the two in step.
export const BOV_START = "2026-12-24T15:00:00Z";
/** Their second accounts, Rs 50,000 at 10x (settings.BOV10_START_T; the ids end in -10X). */
export const BOV10_START = "2026-12-25T08:30:00Z";
export const bovStart = (id: string): string => (id.endsWith("-10X") ? BOV10_START : BOV_START);
