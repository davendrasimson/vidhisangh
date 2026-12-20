import type { DailyReaction, ReactionSummary } from '@core/models/brief.models';

/** The feed's five reactions, in the same order and with the same emoji (feed.component.ts). */
export const DAILY_REACTIONS: ReadonlyArray<{ type: DailyReaction; emoji: string; label: string }> = [
  { type: 'like', emoji: '👍', label: 'Like' },
  { type: 'insightful', emoji: '💡', label: 'Insightful' },
  { type: 'celebrate', emoji: '🎉', label: 'Celebrate' },
  { type: 'support', emoji: '🙏', label: 'Support' },
  { type: 'curious', emoji: '🤔', label: 'Curious' },
];

export const EMPTY_SUMMARY: ReactionSummary = { counts: {}, total: 0, mine: null };

/**
 * What the counts become when the member picks `picked`: the same reaction again removes it,
 * another one replaces theirs (one per member). Used for the instant update before the server answers.
 */
export function nextSummary(current: ReactionSummary, picked: DailyReaction): ReactionSummary {
  const counts = { ...current.counts };
  let total = current.total;
  if (current.mine) {
    const left = (counts[current.mine] ?? 1) - 1;
    if (left > 0) counts[current.mine] = left; else delete counts[current.mine];
    total -= 1;
  }
  if (current.mine === picked) return { counts, total: Math.max(0, total), mine: null };
  counts[picked] = (counts[picked] ?? 0) + 1;
  return { counts, total: total + 1, mine: picked };
}

/** The most used reactions first, for the little emoji stack beside the count. */
export function topReactions(summary: ReactionSummary, max = 3): string[] {
  return DAILY_REACTIONS
    .filter((r) => (summary.counts[r.type] ?? 0) > 0)
    .sort((a, b) => (summary.counts[b.type] ?? 0) - (summary.counts[a.type] ?? 0))
    .slice(0, max)
    .map((r) => r.emoji);
}

/** A short excerpt for a share message: whole words, at most `max` characters. */
export function shortExcerpt(text: string | null | undefined, max = 200): string {
  const clean = (text ?? '').replace(/\s+/g, ' ').trim();
  return clean.length > max ? `${clean.slice(0, max).replace(/\s+\S*$/, '')}…` : clean;
}

/**
 * The public page a shared Daily item points to (owner, 20 Dec 2026: public pages, readable without an
 * account): a section's page under /acts/, a judgment's page under /judgments/. A section without its own
 * page goes to the Act's page or the Acts index; anything else (the question, a landmark with no judgment
 * in the library) to `fallback` or the home page.
 */
export function publicItemPath(item: string, publishedActs: readonly string[], fallback?: string | null): string {
  const [kind, ...rest] = item.split(':');
  if (kind === 'section' && rest.length >= 2) {
    const act = rest[0];
    const n = rest.slice(1).join(':').trim().replace(/\(.*/, '').toLowerCase();
    if (!publishedActs.includes(act)) return '/acts/';
    return /^\d+[a-z]*$/.test(n) ? `/acts/${act}/section-${n}/` : `/acts/${act}/`;
  }
  const id = rest.join(':');
  if ((kind === 'judgment' || kind === 'otd') && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)) {
    return `/judgments/${id.toLowerCase()}/`;
  }
  return fallback && fallback.startsWith('/') ? fallback : '/';
}
