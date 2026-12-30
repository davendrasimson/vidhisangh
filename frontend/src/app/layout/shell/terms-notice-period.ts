/**
 * The notice period for new Terms. The Terms promise 30 days' notice of a material change, so
 * until the effective date a member on an older version may put the prompt off (once a day);
 * from that date the prompt blocks. Pure functions, so the rule is tested without a browser.
 */

/** Today as yyyy-mm-dd in the member's own time zone. */
export function todayIso(now: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`;
}

/** True while `today` is before the effective date. No date, or a malformed one: no postponing. */
export function canPostpone(effectiveDate: string | null | undefined, today: string): boolean {
  return !!effectiveDate && /^\d{4}-\d{2}-\d{2}$/.test(effectiveDate) && today < effectiveDate;
}

/** `stored` is "<terms version>|<yyyy-mm-dd>" from the last "Remind me later". */
export function postponedToday(stored: string | null | undefined, version: string, today: string): boolean {
  return stored === `${version}|${today}`;
}
