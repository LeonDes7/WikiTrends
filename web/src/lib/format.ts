/** Number and date formatting used across tables and charts.
 * `null`/`undefined` always render as an em dash: missing data is never shown as 0. */

export const MISSING = "—";

type Num = number | null | undefined;

const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
const integer = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

function isMissing(value: Num): value is null | undefined {
  return value === null || value === undefined || Number.isNaN(value);
}

/** 1234567 -> "1.2M"; 950 -> "950". */
export function formatCompact(value: Num): string {
  return isMissing(value) ? MISSING : compact.format(value);
}

/** 1234567 -> "1,234,567". */
export function formatInteger(value: Num): string {
  return isMissing(value) ? MISSING : integer.format(value);
}

/** Ratio change (0.125 = +12.5%) with an explicit sign and arrow so colour is never the only cue. */
export function formatChange(ratio: Num, digits = 1): string {
  if (isMissing(ratio) || !Number.isFinite(ratio)) return MISSING;
  const pct = ratio * 100;
  const rounded = Number(pct.toFixed(digits));
  if (rounded === 0) return `0.${"0".repeat(digits)}%`;
  const arrow = rounded > 0 ? "▲" : "▼";
  const sign = rounded > 0 ? "+" : "−";
  return `${arrow} ${sign}${Math.abs(rounded).toFixed(digits)}%`;
}

/** Direction for styling: "up" | "down" | "flat" | "missing". */
export function changeDirection(ratio: Num): "up" | "down" | "flat" | "missing" {
  if (isMissing(ratio) || !Number.isFinite(ratio)) return "missing";
  if (ratio > 0) return "up";
  if (ratio < 0) return "down";
  return "flat";
}

/** ISO date (YYYY-MM-DD) shown as UTC calendar day, e.g. "24 Dec 2026". */
export function formatDate(isoDate: string | null | undefined): string {
  if (!isoDate || !/^\d{4}-\d{2}-\d{2}$/.test(isoDate)) return MISSING;
  const date = new Date(`${isoDate}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return MISSING;
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
}
