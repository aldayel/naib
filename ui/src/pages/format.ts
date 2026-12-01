// Number and date formatting shared by the pages. Western digits are kept on purpose:
// they match the ids, dates and figures in the reports the defense refers to.

export function percent(value: number | null | undefined, digits = 1): string {
  return value === null || value === undefined ? "—" : `${(value * 100).toFixed(digits)}%`;
}

export function seconds(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  if (ms < 1000) return `${Math.round(ms)} م.ث`; // milliseconds: a fast tool is not "0.0 s"
  return `${(ms / 1000).toFixed(ms < 10_000 ? 1 : 0)} ث`;
}

/** A large count in short form: 13,329,000 -> 13.3M, 8,763 -> 8.8K. */
export function compact(value: number): string {
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(1)}M`;
  if (value >= 10_000) return `${(value / 1000).toFixed(1)}K`;
  return value.toLocaleString("en-US");
}

export function number(value: number | null | undefined, digits = 1): string {
  return value === null || value === undefined ? "—" : value.toFixed(digits);
}

export function dateTime(iso: string | null): string {
  if (!iso) return "—";
  return new Date(iso).toLocaleString("ar-SA-u-nu-latn-ca-gregory", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
