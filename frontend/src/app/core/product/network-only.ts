import type { Route } from '@angular/router';

/**
 * Networking only (owner, 30 Dec 2026, after member feedback): VidhiSangh is the fraternity's network, on
 * LinkedIn's pattern. Home (the feed), My network, Groups, Messages, profile. No matters, documents,
 * calendar, billing, research, bare acts, Daily, news page, course or marketplace inside the app.
 *
 * Nothing is deleted: the screens and the API stay in the code, and members' data stays in the database
 * (on 30 Dec 2026 no member had made a matter, client, document or hearing of their own). Setting this to
 * `false` brings every screen back.
 */
export const NETWORK_ONLY = true;

/** First segment of the `/app/...` routes that are retired while the product is the network only. */
const RETIRED = new Set([
  'matters', 'documents', 'calendar', 'crm', 'clients', 'billing', 'payments',   // practice
  'research', 'knowledge', 'news', 'daily', 'course', 'marketplace', 'analytics', // knowledge and content
  'admin',                                                                        // organisation and integrations
]);
/** Whole paths retired under a segment that otherwise stays. */
const RETIRED_PATHS = new Set(['settings/counsel-rates', 'settings/billing-branding']);

export function isRetired(path: string | undefined): boolean {
  if (!NETWORK_ONLY || !path) return false;
  return RETIRED.has(path.split('/')[0]) || RETIRED_PATHS.has(path);
}

/** The app's child routes with every retired screen sent to Home (old links and bookmarks land on the feed). */
export function networkOnly(children: Route[]): Route[] {
  return children.map((r) => (isRetired(r.path) ? { path: r.path, redirectTo: '/app/dashboard' } : r));
}
