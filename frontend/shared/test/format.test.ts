import { describe, expect, it } from "vitest";
import { formatHistoryDate, formatPeriod } from "../src/format";

describe("formatHistoryDate", () => {
  it("keeps the precision it was given", () => {
    expect(formatHistoryDate("1969")).toBe("1969");
    expect(formatHistoryDate("1969-07")).toMatch(/1969/);
    expect(formatHistoryDate("1969-07-20")).toMatch(/20/);
    expect(formatHistoryDate("")).toBe("");
    expect(formatHistoryDate("unknown")).toBe("unknown");
  });
  it("periods collapse when equal or one-sided", () => {
    expect(formatPeriod("1989", "1989")).toBe("1989");
    expect(formatPeriod("", "1990")).toBe("1990");
    expect(formatPeriod("1989", "1990")).toBe("1989 – 1990");
  });
});
