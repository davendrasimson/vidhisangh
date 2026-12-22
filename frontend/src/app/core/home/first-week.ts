/**
 * The dashboard's first-week card (20 Dec 2026). Members who joined came back to read Daily but never
 * connected or posted: of 28 who joined with a WhatsApp code, none had posted. Three steps, each ticked
 * off by what the member has actually done; the card goes once all three are done or it is dismissed.
 */
export interface FirstWeekStep { key: 'profile' | 'connect' | 'post'; label: string; hint: string; done: boolean; route: string; params?: Record<string, string>; action: string }

export const FIRST_WEEK_CONNECTIONS = 3;
export const FIRST_WEEK_KEY = 'vs-first-week-hidden';

export function firstWeekSteps(s: { photo: boolean; courts: boolean; connections: number; posts: number }): FirstWeekStep[] {
  const left = Math.max(0, FIRST_WEEK_CONNECTIONS - s.connections);
  return [
    { key: 'profile', label: 'Add your photo and courts', hint: 'Colleagues recognise a face and look for people from their court.',
      done: s.photo && s.courts, route: '/app/profile', action: 'Edit profile' },
    { key: 'connect', label: `Connect with ${FIRST_WEEK_CONNECTIONS} colleagues`,
      hint: s.connections ? `${s.connections} of ${FIRST_WEEK_CONNECTIONS} so far; ${left} more.` : 'Their posts and judgments then fill your feed.',
      done: left === 0, route: '/app/people', action: 'Find colleagues' },
    { key: 'post', label: 'Say hello to the fraternity', hint: 'A short introduction is written for you; change it or post it as it is.',
      done: s.posts > 0, route: '/app/network', params: { compose: 'hello' }, action: 'Write it' },
  ];
}

export function readFlag(key: string): boolean {
  try { return typeof localStorage !== 'undefined' && localStorage.getItem(key) === '1'; } catch { return false; }
}

export function writeFlag(key: string): void {
  try { localStorage.setItem(key, '1'); } catch { /* private mode: the card returns next visit */ }
}

/**
 * The one-time "Help colleagues find you" step (22 Dec 2026): of 62 members who signed up in 30 days,
 * 1 had a photo and courts. Shown once per member on this device, right after sign-up (and once to
 * existing members still missing either), until saved or skipped.
 */
export const PROFILE_SETUP_KEY = (userId: string): string => `vs-profile-setup-done:${userId}`;

export function needsProfileSetup(s: { photo: boolean; courts: number; superuser: boolean; canEdit: boolean; done: boolean }): boolean {
  return !s.superuser && s.canEdit && !s.done && (!s.photo || s.courts === 0);
}

/** Adds a court typed by the member: spaces tidied, at most 120 characters, no duplicate (any case), at most 50. */
export function addCourt(courts: readonly string[], typed: string): string[] {
  const name = typed.replace(/\s+/g, ' ').trim().slice(0, 120);
  if (!name || courts.length >= 50 || courts.some((c) => c.toLowerCase() === name.toLowerCase())) return [...courts];
  return [...courts, name];
}
