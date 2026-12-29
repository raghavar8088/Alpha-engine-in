import { BTG, BTG_NORMAL, BTG_TEN } from "./btcTopGradesStart";
import { GOB20, GOB20_IDS } from "./goldOptionTop50Start";
import { BTF, BTF20 } from "./btcFutures20Start";

// Gold Winners (25 Dec 2026, the owner: "create sub tab mention it as the Gold Winners, add these strategies for the paper trading"): the 30 gold
// futures versions that won every backtest trade of the last six months, three months or month. 22 are the study's own accounts on the desk
// (catalog.GOLDWIN); the other 8 were paper trading already among the 68 gold futures accounts and stay on that board too. So this one board
// goes by the list below, not by an account's source.
export const GOLD_WINNERS = "gold_winners_10x";
/** The 8 that also stay on the Gold futures strategies board. */
export const GOLD_WINNERS_SHARED = new Set([
  "GF04-V238-10X", "GF04-V061-10X", "GF02-V138-10X", "GF04-V420-10X", "GF04-V377-10X", "GF09-V037-10X", "GF09-V287-10X", "GF09-V040-10X",
]);
export const GOLD_WINNER_IDS = new Set([
  "GF02-V495-10X", "GF05-V226-10X", "GF04-V254-10X", "GF08-V194-10X", "GF04-V098-10X", "GF04-V321-10X", "GF04-V354-10X", "GF01-V318-10X",
  "GF05-V363-10X", "GF05-V337-10X", "GF06-V138-10X", "GF06-V241-10X", "GF01-V303-10X", "GF04-V414-10X", "GF04-V212-10X", "GF03-V141-10X",
  "GF09-V092-10X", "GF09-V038-10X", "GF09-V207-10X", "GF09-V238-10X", "GF09-V385-10X", "GF09-V243-10X",
  ...GOLD_WINNERS_SHARED,
]);
/** Whether a strategy is on a study's board. BTC Top Grades has a board for each of its two sets; the Top 20 BTC Futures board has its ten without
 *  leverage and the ten accounts of its own; the twenty best gold option buyers of round 50 are the first twenty of the fifty again, by their list. */
export const onStudyBoard = (study: string, id: string, source: string | undefined) =>
  (study === GOLD_WINNERS ? GOLD_WINNER_IDS.has(id)
    : study === GOB20 ? GOB20_IDS.has(id)
    : study === BTG_NORMAL || study === BTG_TEN ? source === BTG && id.endsWith("-10X") === (study === BTG_TEN)
    : study === BTF20 ? source === BTF || (source === BTG && !id.endsWith("-10X"))
      : (source ?? "other") === study);
