import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { HELP_TOPICS, libraryTopics, screenTopics, topicForUrl } from '../src/app/features/help/help-content.ts';

const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), 'utf8');

// The real rule for what is retired (core/product/network-only.ts), the one HelpService passes to the help
// content. Its only import is Angular's `Route` type, which Node cannot drop by itself, so the file is loaded
// from a copy without that line.
const { NETWORK_ONLY, POST_VIEWS, isRetired } = await (async () => {
  const src = read('src/app/core/product/network-only.ts').replace(/^import (?:type )?\{[^}]*\} from '@angular\/[^']+';\n/gm, '');
  assert.doesNotMatch(src, /^import /m, 'network-only.ts gained an import this test cannot load');
  const dir = mkdtempSync(join(tmpdir(), 'vs-network-only-'));
  try {
    writeFileSync(join(dir, 'network-only.ts'), src);
    return await import(pathToFileURL(join(dir, 'network-only.ts')).href);
  } finally { rmSync(dir, { recursive: true, force: true }); }
})();
const pages = screenTopics(isRetired);     // page help and tips
const library = libraryTopics(isRetired);  // the help centre, its search and the feature tour

test('every routable workspace and public page has a specific help article; a retired screen shows none', () => {
  const routes = read('src/app/app.routes.ts');
  const split = routes.indexOf("path: 'app'");
  assert.ok(split > 0);
  let live = 0, retired = 0;
  for (const match of routes.matchAll(/path: '([^']+)'/g)) {
    const path = match[1];
    if (['auth', 'app', '**'].includes(path)) continue;
    const inApp = match.index > split;
    const url = (inApp ? '/app/' : '/') + path.replace(/:[^/]+/g, 'example');
    if (url.endsWith('/help')) continue;
    // The article stays in the file either way, so the screen has its help again when it comes back.
    assert.notEqual(topicForUrl(url).id, 'help', `Missing article: ${url}`);
    if (inApp && isRetired(path)) {
      retired++;
      assert.equal(topicForUrl(url, pages).id, 'help', `Help for a retired screen is shown: ${url}`);
    } else {
      live++;
      assert.notEqual(topicForUrl(url, pages).id, 'help', `Missing article: ${url}`);
    }
  }
  assert.ok(live >= 20, 'the routes were not read');
  if (NETWORK_ONLY) assert.ok(retired >= 12, 'the retired routes were not read');
  const auth = read('src/app/features/auth/auth.routes.ts');
  for (const match of auth.matchAll(/path: '([^']+)'/g)) {
    assert.notEqual(topicForUrl('/auth/' + match[1].replace(/:[^/]+/g, 'example'), pages).id, 'help');
  }
});

test('nested routes, view selectors and trailing slashes resolve correctly', () => {
  for (const [url, id] of [
    ['/app/matters/42/portal', 'matter-portal'], ['/app/matters/42', 'matter-detail'],
    ['/app/documents/drafts/42', 'draft-editor'], ['/app/research/case/123', 'case'],
    ['/app/research/123', 'judgment'], ['/app/knowledge/reader?act=ipc', 'act-reader'],
    ['/app/knowledge?view=acts&q=contract', 'bare-acts'], ['/app/knowledge?view=firm', 'knowledge'],
    ['/app/billing?section=timesheets', 'timesheets'], ['/app/billing/123', 'invoice-detail'],
    ['/app/documents/?secret=private#section', 'documents'], ['/help?topic=matters', 'help'],
    ['/app/matters-other', 'help'],
    ['/app/dashboard', 'dashboard'], ['/app/dashboard?tab=network', 'dashboard'], ['/app/dashboard?compose=new', 'posting'],
    ['/app/network?compose=hello', 'network'], ['/app/people', 'people'], ['/app/people/42', 'person'],
    ['/app/groups/42', 'group'], ['/app/settings/privacy/', 'settings-privacy'],
  ]) assert.equal(topicForUrl(url).id, id, url);
});

test('public tokens and record IDs never become help content', () => {
  for (const url of ['/esign/SECRET_TOKEN?email=private@example.com', '/portal/SECRET_TOKEN', '/app/matters/SECRET_TOKEN']) {
    assert.ok(!JSON.stringify(topicForUrl(url)).includes('SECRET_TOKEN'));
    assert.ok(!JSON.stringify(topicForUrl(url)).includes('private@example.com'));
  }
});

test('articles are complete and unique, with prominent features and actionable hidden features', () => {
  assert.equal(new Set(HELP_TOPICS.map(t => t.id)).size, HELP_TOPICS.length);
  for (const topic of HELP_TOPICS) {
    assert.ok(topic.title && topic.summary && topic.tip && topic.steps.length, topic.id);
  }
  for (const id of ['matters', 'documents', 'calendar', 'crm', 'clients', 'billing', 'timesheets', 'payments', 'research', 'bare-acts', 'knowledge', 'network', 'people', 'groups', 'messages', 'news', 'marketplace', 'analytics', 'profile', 'settings']) {
    assert.equal(HELP_TOPICS.find(t => t.id === id)?.featured, true, id);
  }
  assert.match(topicForUrl('/app/matters').steps.join(' '), /Configure additional matter fields/);
  assert.match(topicForUrl('/app/documents').steps.join(' '), /Prepare for e-signature/);
});

test('network first: no retired screen in page help, the help centre, its search or the tour; the practice tools stay', () => {
  // Everything shown comes through HelpService's two lists; nothing reads the full list directly.
  const service = read('src/app/features/help/help.service.ts');
  assert.match(service, /pageTopics: readonly HelpTopic\[\] = screenTopics\(isRetired\)/);
  assert.match(service, /topics: readonly HelpTopic\[\] = libraryTopics\(isRetired\)/);
  assert.match(service, /topicForUrl\(this\.url\(\), this\.pageTopics\)/);
  for (const f of ['help.service.ts', 'help-center.component.ts', 'help-dialog.component.ts', 'help-controls.component.ts']) {
    assert.doesNotMatch(read(`src/app/features/help/${f}`), /HELP_TOPICS/, f);
  }
  assert.ok(library.every(t => pages.includes(t)));
  if (!NETWORK_ONLY) { assert.equal(library.length, HELP_TOPICS.length); return; }

  // Gone: research, case pages, the Bare Acts reader, the knowledge library, news, Daily, the course, the
  // marketplace and the Subscription screen (everything is free).
  for (const id of ['research', 'cite-check', 'judgment', 'case', 'knowledge', 'bare-acts', 'act-reader', 'news', 'daily',
    'daily-read', 'course', 'course-day', 'marketplace', 'admin-subscription']) {
    assert.ok(HELP_TOPICS.some(t => t.id === id), `${id} was deleted; it is only hidden`);
    assert.ok(!pages.some(t => t.id === id), id);
  }
  for (const url of ['/app/research', '/app/research/123', '/app/knowledge?view=acts', '/app/daily/read', '/app/course/day/3',
    '/app/marketplace', '/app/admin/subscription']) {
    assert.equal(topicForUrl(url, pages).id, 'help', url);
  }
  // My desk, matters and the practice tools stay (owner, 30 Dec 2026), with the pages their links open.
  for (const id of ['matters', 'matter-board', 'matter-detail', 'matter-portal', 'documents', 'draft-editor', 'calendar', 'crm',
    'lead-detail', 'clients', 'client-detail', 'billing', 'timesheets', 'invoice-detail', 'payments', 'analytics',
    'settings-counsel-rates', 'settings-billing-branding', 'admin-feature-flags', 'admin-users', 'admin-audit', 'admin-system',
    'admin-webhooks', 'admin-api-keys', 'sign', 'kyc', 'portal', 'pay', 'verify-invoice']) {
    assert.ok(library.some(t => t.id === id), id);
  }
  for (const [url, id] of [['/app/matters', 'matters'], ['/app/matters/42', 'matter-detail'], ['/app/billing?section=timesheets', 'timesheets'],
    ['/app/admin/users', 'admin-users'], ['/esign/t', 'sign'], ['/kyc/t', 'kyc'], ['/pay/t', 'pay']]) {
    assert.equal(topicForUrl(url, pages).id, id, url);
  }
  // The help centre and the tour lead with the network; the practice tools follow.
  assert.deepEqual(library.filter(t => t.featured).map(t => t.id),
    ['dashboard', 'posting', 'network', 'people', 'groups', 'messages', 'profile', 'matters', 'documents', 'calendar', 'crm',
      'clients', 'billing', 'timesheets', 'payments', 'analytics', 'settings']);
  for (const id of ['person', 'group', 'settings-appearance', 'settings-notifications', 'settings-security', 'settings-privacy',
    'connect-accept', 'join-group', 'unsubscribe', 'privacy-notice', 'terms', 'trust', 'about', 'auth-login', 'help']) {
    assert.ok(library.some(t => t.id === id), id);
  }
  // No topic that is shown sends the member to something that is gone.
  const gone = /\b(research|bare acts?|VidhiSangh Daily|Daily brief|knowledge library|legal news|marketplace|subscription|judgments?|headnotes?|cite[- ]check)\b/i;
  for (const t of library) assert.doesNotMatch([t.title, t.summary, t.tip, ...t.steps].join(' '), gone, t.id);
  const centre = read('src/app/features/help/help-center.component.ts');
  assert.doesNotMatch(centre.slice(centre.indexOf('template: `'), centre.indexOf('styles: [')), gone);
});

test('Home and Posting describe the screens as they are', () => {
  const home = HELP_TOPICS.find(t => t.id === 'dashboard');
  const text = [home.summary, ...home.steps].join(' ');
  // The tabs of Home (features/home/home.component.ts).
  const tabs = [...read('src/app/features/home/home.component.ts').matchAll(/key: '[a-z-]+', label: '([^']+)'/g)].map(m => m[1]);
  assert.deepEqual(tabs, ['For you', 'Network', 'My desk']);
  for (const label of tabs) assert.ok(text.includes(label), label);
  // The phone's tab bar (layout/shell/shell.component.ts).
  assert.match(text, /Home, My network, Post, Groups and Messages/);
  assert.match(read('src/app/layout/shell/shell.component.ts'), /label: 'Post', icon: 'add_box', route: '\/app\/dashboard', queryParams: \{ compose: 'new' \}/);
  // Every post idea offered above the feed is named in Posting (features/network/feed.component.ts POST_IDEAS).
  const feed = read('src/app/features/network/feed.component.ts');
  const ideas = [...feed.slice(feed.indexOf('export const POST_IDEAS')).matchAll(/label: '([^']+)'/g)].map(m => m[1]);
  assert.ok(ideas.length >= 5);
  const posting = HELP_TOPICS.find(t => t.id === 'posting');
  for (const label of ideas) assert.ok(posting.steps.join(' ').includes(label), label);
  assert.match(posting.steps.join(' '), /up to four photos/);
  assert.match(posting.steps.join(' '), /every member who is signed in can see it/);
  assert.equal(topicForUrl('/app/dashboard?compose=new', pages).id, 'posting');
});

// Owner, 1 Jan 2027: "Remove this grey box giving selection of all post, my post etc, show all post".
test('the choice of which posts to show is put away: no page offers it or Save, and the help describes neither', () => {
  assert.equal(POST_VIEWS, false);
  const home = read('src/app/features/network/feed.component.html');
  const group = read('src/app/features/groups/group-detail.component.html');
  const card = read('src/app/features/network/post-cards.component.html');
  // Each "Showing:" line and the Save item sit inside a block that POST_VIEWS opens.
  for (const [name, html] of [['home', home], ['group', group]]) {
    const at = html.indexOf('class="vs-feedline"');
    assert.ok(at > 0, name);
    assert.match(html.slice(Math.max(0, at - 120), at), /@if \(postViews\b[^\n]*\{\s*<div $/, `${name}: the Showing line is not behind POST_VIEWS`);
    assert.equal(html.split('class="vs-feedline"').length, 2, name);
  }
  const save = card.indexOf('toggleBookmark(post)');
  assert.match(card.slice(Math.max(0, save - 90), save), /@if \(postViews\) \{\s*<button mat-menu-item \(click\)="$/);
  for (const f of ['features/network/feed.component.ts', 'features/groups/group-detail.component.ts', 'features/network/post-cards.component.ts']) {
    assert.match(read(`src/app/${f}`), /protected readonly postViews = POST_VIEWS;/, f);
  }
  const words = JSON.stringify(HELP_TOPICS) + read('src/app/features/auth/daily-tip.component.ts');
  assert.doesNotMatch(words, /Saved posts|Showing line|Saved tab|Save keeps/);
});

