import { describe, expect, it } from "vitest";

import {
  MISSING,
  changeDirection,
  formatChange,
  formatCompact,
  formatDate,
  formatInteger,
} from "./format";
import { describeFreshness } from "./freshness";

describe("missing values", () => {
  it.each([null, undefined, Number.NaN])("renders %s as a dash, never zero", (v) => {
    expect(formatCompact(v)).toBe(MISSING);
    expect(formatInteger(v)).toBe(MISSING);
    expect(formatChange(v)).toBe(MISSING);
    expect(changeDirection(v)).toBe("missing");
  });
});

describe("formatCompact / formatInteger", () => {
  it("formats counts", () => {
    expect(formatCompact(950)).toBe("950");
    expect(formatCompact(1_234_567)).toBe("1.2M");
    expect(formatInteger(1_234_567)).toBe("1,234,567");
    expect(formatInteger(0)).toBe("0");
  });
});

describe("formatChange", () => {
  it("adds sign and arrow", () => {
    expect(formatChange(0.125)).toBe("▲ +12.5%");
    expect(formatChange(-0.5)).toBe("▼ −50.0%");
    expect(formatChange(0)).toBe("0.0%");
    expect(formatChange(0.00001)).toBe("0.0%");
  });
  it("treats infinities as missing (no baseline)", () => {
    expect(formatChange(Number.POSITIVE_INFINITY)).toBe(MISSING);
  });
  it("classifies direction", () => {
    expect(changeDirection(0.1)).toBe("up");
    expect(changeDirection(-0.1)).toBe("down");
    expect(changeDirection(0)).toBe("flat");
  });
});

describe("formatDate", () => {
  it("formats UTC calendar days", () => {
    expect(formatDate("2026-12-24")).toBe("24 Dec 2026");
    expect(formatDate("2015-07-01")).toBe("1 Jul 2015");
  });
  it("rejects malformed input", () => {
    expect(formatDate("2026-13-45")).toBe(MISSING);
    expect(formatDate("yesterday")).toBe(MISSING);
    expect(formatDate(null)).toBe(MISSING);
  });
});

describe("describeFreshness", () => {
  it("states plainly when nothing is published", () => {
    expect(describeFreshness({ kind: "unpublished" })).toMatch(/No dataset has been published/);
    expect(describeFreshness({ kind: "error", message: "HTTP 500" })).toMatch(/HTTP 500/);
  });
});
