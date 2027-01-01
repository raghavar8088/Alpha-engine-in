// What the five momentum rules did in their test on January 2017 to December 2026 (real NIFTY 500 members of every month, ₹10,00,000, 0.25% costs a side, dividends in, before tax), written down
// before the paper accounts bought their first share. These numbers never change: they are what the accounts are held against.

/** The normal range of each account: after so many sessions, one start in ten was below the second number, half were below the third, nine in ten below the fourth (% of the money then). */
export const MOM5_BAND: Record<string, [sessions: number, low: number, middle: number, high: number][]> = {
  "M500-01": [[0, 0, 0, 0], [1, -1.2, 0.2, 1.2], [2, -1.7, 0.3, 1.9], [3, -2.2, 0.5, 2.4], [5, -2.8, 0.7, 3.2], [7, -3.2, 0.9, 3.9], [10, -3.5, 1.1, 4.8], [15, -4, 1.6, 6.3], [21, -4.5, 2.1, 7.9], [31, -5.9, 3.1, 10.3], [42, -6.8, 4.2, 13.2], [63, -8.1, 5.6, 18.6], [84, -9.2, 5.7, 23.8], [105, -9.2, 6.6, 29.1], [126, -9.6, 7.5, 34.8], [147, -9, 8.9, 41.2], [168, -9.4, 10.5, 49], [189, -9.5, 10.2, 56], [210, -8.5, 12.2, 60.7], [231, -9.1, 12.4, 66], [252, -8.5, 13.4, 73.6], [294, -8.5, 16.2, 81.9], [336, -7.8, 22.2, 88.1], [378, -5.1, 27.4, 92.2], [420, -4.7, 32.6, 103.1], [462, -4, 38.6, 110.3], [504, 0, 46.8, 117]],
  "M500-02": [[0, 0, 0, 0], [1, -2, 0.2, 2.1], [2, -2.9, 0.2, 3.3], [3, -3.7, 0.4, 4], [5, -4.6, 0.6, 5.4], [7, -5.5, 0.7, 6.5], [10, -6.5, 1, 8.2], [15, -7.9, 1.5, 10.3], [21, -9.1, 2.4, 12.7], [31, -10.9, 3.2, 16.5], [42, -13.2, 4.1, 20], [63, -16.6, 5.9, 28.3], [84, -18.9, 6.1, 36.2], [105, -18.7, 6.8, 44.2], [126, -20.2, 9.1, 51.3], [147, -23.3, 10.6, 58.6], [168, -25.2, 12.1, 67.8], [189, -26.3, 12.6, 74.8], [210, -27.8, 15.5, 83.2], [231, -30.2, 16.9, 96.3], [252, -30.3, 16.7, 98.3], [294, -34.2, 16.4, 108.2], [336, -36.8, 19, 121.9], [378, -37.8, 21.3, 138.7], [420, -38.5, 28.6, 143.7], [462, -39.8, 40.7, 152.5], [504, -38.5, 52.8, 153.3]],
  "M500-03": [[0, 0, 0, 0], [1, -1.8, 0.2, 2], [2, -2.7, 0.3, 3], [3, -3.4, 0.5, 3.7], [5, -4.2, 0.7, 5.2], [7, -5.1, 0.8, 6.1], [10, -5.7, 1.1, 7.5], [15, -6.7, 1.6, 9.8], [21, -7.8, 2.2, 12.5], [31, -9.3, 2.9, 16.2], [42, -10.9, 4, 19.6], [63, -14.8, 5.1, 27.1], [84, -16.2, 6.1, 35.1], [105, -17.1, 7.6, 44.2], [126, -19, 9.2, 53.5], [147, -18.9, 9.2, 61.7], [168, -20.2, 9.2, 71.1], [189, -22.4, 10.4, 80.7], [210, -23.7, 12.4, 90.8], [231, -24.8, 13.6, 98.5], [252, -25.7, 14.2, 107.6], [294, -27.2, 14.1, 121.6], [336, -25.8, 15.6, 128.7], [378, -23.4, 17.9, 135.3], [420, -24.4, 22.6, 141.6], [462, -23.5, 32.5, 154.8], [504, -20, 47.8, 167.9]],
  "M500-04": [[0, 0, 0, 0], [1, -1.7, 0.2, 1.9], [2, -2.5, 0.3, 2.7], [3, -3.1, 0.4, 3.5], [5, -3.7, 0.6, 4.8], [7, -4.4, 0.8, 5.8], [10, -5, 1.1, 7.1], [15, -5.8, 1.5, 9.2], [21, -7.3, 2.3, 11.8], [31, -9, 3.2, 16.6], [42, -10.8, 4.6, 20.3], [63, -13.6, 5.7, 28.4], [84, -18.6, 6.2, 38.3], [105, -19.3, 6.5, 48.3], [126, -19.6, 7.7, 56.9], [147, -21.1, 7.6, 63.9], [168, -23.2, 8.1, 74.4], [189, -24.6, 10.1, 85], [210, -25.7, 10.1, 97.5], [231, -26.4, 13.1, 107.8], [252, -27.7, 14.5, 121.1], [294, -28.9, 13.7, 138.9], [336, -29.6, 15.1, 146.1], [378, -27.7, 19.7, 148.2], [420, -28, 27, 147], [462, -29.1, 37.6, 155.6], [504, -25.3, 55.2, 176.6]],
  "M500-05": [[0, 0, 0, 0], [1, -1.6, 0.1, 1.6], [2, -2.3, 0.2, 2.5], [3, -2.9, 0.3, 3.2], [5, -3.4, 0.5, 4.3], [7, -4.1, 0.8, 5.2], [10, -4.7, 1, 6.2], [15, -5.7, 1.6, 7.8], [21, -6.8, 2.1, 9.9], [31, -8.4, 3.1, 13.2], [42, -9.1, 3.8, 16.7], [63, -9.6, 5.4, 22.6], [84, -12.9, 6.9, 29], [105, -14.2, 7.6, 34.6], [126, -13.2, 8.1, 41], [147, -12.1, 9.3, 50.8], [168, -11.9, 9.6, 56.5], [189, -13.3, 10.3, 63.9], [210, -13.2, 12.9, 69.6], [231, -13.3, 15.5, 76.2], [252, -12.8, 16.4, 80.5], [294, -14.6, 18.7, 94.8], [336, -14, 23.3, 92.2], [378, -13.8, 34.1, 108.1], [420, -11.7, 42.5, 114], [462, -11, 53, 121.5], [504, -8, 61.3, 128.8]],
};

/** The test in one line an account: % a year, the deepest fall in %, % a year in 2022 to 2026. */
export const MOM5_TEST: Record<string, { year: number; fall: number; late: number }> = {
  "M500-01": { year: 20.5, fall: -33.8, late: 14.5 },
  "M500-02": { year: 17.7, fall: -64.2, late: 14.5 },
  "M500-03": { year: 19.7, fall: -52.7, late: 7.8 },
  "M500-04": { year: 21.3, fall: -53.1, late: 10.1 },
  "M500-05": { year: 20.0, fall: -38.5, late: 19.0 },
};
/** NIFTY 500 with dividends in the same years. */
export const MOM5_INDEX = { year: 14.2, fall: -38.1, late: 10.6 };

/** The facts beside each rule. */
export const MOM5_FACTS: Record<string, [value: string, words: string][]> = {
  "M500-01": [
    ["+20.5% a year", "in the test on 2017 to 2026, after costs; NIFTY 500 with dividends +14.2%"],
    ["₹64.7 lakh", "is what ₹10 lakh became in the ten years; NIFTY 500 with dividends ₹37.7 lakh"],
    ["−33.8%", "the deepest fall, February 2020 to March 2020"],
    ["3 of 10 years", "ended with a loss, the worst, 2018, with −14.5%"],
    ["+14.5% a year", "in the last five years, 2022 to 2026; NIFTY 500 with dividends +10.6%"],
    ["81 of 120 months", "ended with a profit, the worst month was −21.5%"],
  ],
  "M500-02": [
    ["+17.7% a year", "in the test on 2017 to 2026, after costs; NIFTY 500 with dividends +14.2%"],
    ["₹50.9 lakh", "is what ₹10 lakh became in the ten years; NIFTY 500 with dividends ₹37.7 lakh"],
    ["−64.2%", "the deepest fall, August 2018 to March 2020"],
    ["3 of 10 years", "ended with a loss, the worst, 2018, with −34.1%"],
    ["+14.5% a year", "in the last five years, 2022 to 2026; NIFTY 500 with dividends +10.6%"],
    ["69 of 120 months", "ended with a profit, the worst month was −30.4%"],
  ],
  "M500-03": [
    ["+19.7% a year", "in the test on 2017 to 2026, after costs; NIFTY 500 with dividends +14.2%"],
    ["₹60.6 lakh", "is what ₹10 lakh became in the ten years; NIFTY 500 with dividends ₹37.7 lakh"],
    ["−52.7%", "the deepest fall, August 2018 to March 2020"],
    ["3 of 10 years", "ended with a loss, the worst, 2025, with −28.1%"],
    ["+7.8% a year", "in the last five years, 2022 to 2026; NIFTY 500 with dividends +10.6%"],
    ["79 of 120 months", "ended with a profit, the worst month was −26.4%"],
  ],
  "M500-04": [
    ["+21.3% a year", "in the test on 2017 to 2026, after costs; NIFTY 500 with dividends +14.2%"],
    ["₹69.2 lakh", "is what ₹10 lakh became in the ten years; NIFTY 500 with dividends ₹37.7 lakh"],
    ["−53.1%", "the deepest fall, August 2018 to March 2020"],
    ["3 of 10 years", "ended with a loss, the worst, 2025, with −30.0%"],
    ["+10.1% a year", "in the last five years, 2022 to 2026; NIFTY 500 with dividends +10.6%"],
    ["79 of 120 months", "ended with a profit, the worst month was −25.8%"],
  ],
  "M500-05": [
    ["+20.0% a year", "in the test on 2017 to 2026, after costs; NIFTY 500 with dividends +14.2%"],
    ["₹61.7 lakh", "is what ₹10 lakh became in the ten years; NIFTY 500 with dividends ₹37.7 lakh"],
    ["−38.5%", "the deepest fall, January 2018 to March 2020"],
    ["2 of 10 years", "ended with a loss, the worst, 2018, with −22.2%"],
    ["+19.0% a year", "in the last five years, 2022 to 2026; NIFTY 500 with dividends +10.6%"],
    ["77 of 120 months", "ended with a profit, the worst month was −23.3%"],
  ],
};
