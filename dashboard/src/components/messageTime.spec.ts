import { describe, expect, it } from "vitest";
import { fullDateTime, relativeTime } from "./messageTime";

// Local wall-clock times, so the expectations hold in any time zone.
const at = (year: number, month: number, day: number, h = 12, m = 0, s = 0) => new Date(year, month - 1, day, h, m, s).getTime() / 1000;
const NOW = at(2026, 12, 10, 12, 0, 0);

describe("relativeTime", () => {
  it.each([
    [NOW - 20, "just now"],
    [NOW - 5 * 60, "5 min ago"],
    [NOW - 3 * 3600, "3 h ago"],
    [NOW - 2 * 86400, "2 d ago"],
    [at(2026, 11, 20), "20 Nov"],
    [at(2025, 12, 31), "31 Dec 2025"],
    [NOW + 30, "just now"],
    [0, ""],
  ])("says %s as %s", (said, label) => {
    expect(relativeTime(said, NOW)).toBe(label);
  });
});

describe("fullDateTime", () => {
  it("gives the weekday, date and time to the second", () => {
    expect(fullDateTime(at(2026, 12, 10, 11, 28, 44))).toBe("Thu, 10 Dec 2026, 11:28:44");
  });
});
