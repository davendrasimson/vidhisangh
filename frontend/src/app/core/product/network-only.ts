import type { Route } from '@angular/router';

/**
 * The network first (owner, 30 Dec 2026, after member feedback): VidhiSangh is the fraternity's network, on
 * LinkedIn's pattern. Home (the feed), My network, Groups, Messages, profile.
 *
 * Retired inside the app: legal research, the Bare Acts reader and knowledge library, Daily, the news page,
 * the course and the marketplace.
 *
 * **Kept, free, as they were** (owner, the same evening: "Do not remove my desk section, matter and practice
 * tools will remain a free service to users as it is"): My desk on Home, Matters, Documents, Calendar, CRM,
 * Clients, timesheets, Billing, Payments, Analytics, and the organisation settings they need (users, counsel
 * rates, billing documents, audit log).
 *
 * Nothing is deleted: the screens and the API stay in the code. Setting `NETWORK_ONLY` to `false` brings
 * every retired screen back.
 */
export const NETWORK_ONLY = true;

/**
 * The judgment corpus, case search, AI headnotes and everything built from court records (the member's
 * "court record" card, claiming an advocate's page). Off since 30 Dec 2026 (owner: "We wouldn't be listing
 * case or search the cases. All of our 5.6 million case data parked separately."). The backend half is
 * `settings.CASE_DATA`; with it off those APIs answer 410, so nothing here may call them.
 */
export const CASE_DATA = false;

/**
 * The choice of which posts a feed shows (the "Showing: All posts / Saved posts / Posts that mention you" line
 * on Home, "All posts / Saved posts" in a group) and, with it, Save in a post's menu. Put away on 1 Jan 2027
 * (owner: "Remove this grey box giving selection of all post, my post etc, show all post, we will reinvent this
 * feature once user base grows to little bigger"). Every feed shows all its posts. Save goes with it, since a
 * saved post would have nowhere to be found; nobody had saved one. The views, the endpoints and the tables stay:
 * `true` brings the line and Save back as they were.
 */
export const POST_VIEWS = false;

/**
 * Fetching a case from eCourts by its CNR (the Matters screen, My desk, a matter's "Sync from eCourts", the
 * judicial order workspace). Off: production has no case-data provider configured (`VS_ECOURTS_PROVIDER`;
 * there is no official public eCourts API), so every lookup answered 503 with a note meant for developers,
 * and it was the first thing My desk offered a new member (found 2 Jan 2027). Matters are added by hand.
 * Set to `true` once a licensed provider is connected on the server.
 */
export const ECOURTS_LOOKUP = false;

/** My desk, matters and the practice tools are part of the product (see above). */
export const PRACTICE_TOOLS = true;

/** First segment of the `/app/...` routes that are retired: content and research, never the practice tools. */
const RETIRED = new Set(['research', 'knowledge', 'news', 'daily', 'course', 'marketplace']);
/** The practice tools: retired only if `PRACTICE_TOOLS` is ever switched off. */
const PRACTICE = new Set(['matters', 'documents', 'calendar', 'crm', 'clients', 'billing', 'payments', 'analytics', 'admin']);
const PRACTICE_PATHS = new Set(['settings/counsel-rates', 'settings/billing-branding']);
/** Single screens that are gone: the practice tools are free (owner, 30 Dec 2026), so there is no plan to choose. */
const RETIRED_PATHS = new Set(['admin/subscription']);

export function isRetired(path: string | undefined): boolean {
  if (!NETWORK_ONLY || !path) return false;
  const first = path.split('/')[0];
  if (RETIRED.has(first) || RETIRED_PATHS.has(path)) return true;
  return !PRACTICE_TOOLS && (PRACTICE.has(first) || PRACTICE_PATHS.has(path));
}

/** The app's child routes with every retired screen sent to Home (old links and bookmarks land on the feed). */
export function networkOnly(children: Route[]): Route[] {
  return children.map((r) => (isRetired(r.path) ? { path: r.path, redirectTo: '/app/dashboard' } : r));
}
