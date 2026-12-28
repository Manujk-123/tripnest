import { describe, expect, it } from "vitest";
import { messageFromDetail } from "./api";
import { addDays, formatINR, nightsBetween, parseISODate, place, plural, toISODate } from "./format";

describe("dates", () => {
  it("adds days across a month and year boundary", () => {
    expect(addDays("2026-12-30", 3)).toBe("2027-01-02");
    expect(addDays("2027-02-27", 2)).toBe("2027-03-01");
  });
  it("counts nights", () => {
    expect(nightsBetween("2027-01-01", "2027-01-04")).toBe(3);
    expect(nightsBetween("2027-01-04", "2027-01-04")).toBe(0);
    expect(nightsBetween("2027-03-27", "2027-03-30")).toBe(3); // spans a DST change in some zones
  });
  it("round-trips local dates without shifting a day", () => {
    expect(toISODate(parseISODate("2027-01-01"))).toBe("2027-01-01");
  });
});

describe("formatting", () => {
  it("formats rupees with Indian grouping", () => {
    expect(formatINR(1234567).replace(/\s/g, "")).toBe("₹12,34,567");
  });
  it("does not repeat city and state", () => {
    expect(place("Goa", "Goa")).toBe("Goa");
    expect(place("Jaipur", "Rajasthan")).toBe("Jaipur, Rajasthan");
  });
  it("pluralises", () => {
    expect(plural(1, "night")).toBe("1 night");
    expect(plural(3, "night")).toBe("3 nights");
  });
});

describe("messageFromDetail", () => {
  it("passes our string errors through", () => {
    expect(messageFromDetail("Sorry, sold out.", "x")).toBe("Sorry, sold out.");
  });
  it("turns FastAPI validation lists into one readable line", () => {
    const d = [{ loc: ["body", "guest_email"], msg: "String should match pattern" }];
    expect(messageFromDetail(d, "x")).toBe("guest email: String should match pattern");
  });
  it("uses the fallback for anything else", () => {
    expect(messageFromDetail(undefined, "fallback")).toBe("fallback");
  });
});
