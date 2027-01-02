// Every page of a list (core/http/all-pages.ts), and the screens that must ask through it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { firstValueFrom, of } from 'rxjs';
import { MOST_PAGES, PAGE_SIZE, allPages } from '../src/app/core/http/all-pages.ts';

const rows = (from, n) => Array.from({ length: n }, (_, i) => from + i);
const src = (path) => readFileSync(new URL(`../src/app/${path}`, import.meta.url), 'utf8');

test('a list longer than one page comes back whole, in order', async () => {
  const asked = [];
  const all = await firstValueFrom(allPages((n, size) => { asked.push([n, size]); return of(n === 1 ? rows(0, 3) : n === 2 ? rows(3, 3) : rows(6, 1)); }, 3));
  assert.deepEqual(all, [0, 1, 2, 3, 4, 5, 6]);
  assert.deepEqual(asked, [[1, 3], [2, 3], [3, 3]]);
});

test('a first page that is not full is the whole list: one request', async () => {
  let calls = 0;
  const all = await firstValueFrom(allPages(() => { calls++; return of(rows(0, 2)); }, 3));
  assert.deepEqual(all, [0, 1]);
  assert.equal(calls, 1);
});

test('an empty list is an empty array, and a list of exactly one page asks once more and ends', async () => {
  assert.deepEqual(await firstValueFrom(allPages(() => of([]))), []);
  const asked = [];
  const all = await firstValueFrom(allPages((n) => { asked.push(n); return of(n === 1 ? rows(0, 3) : []); }, 3));
  assert.deepEqual(all, [0, 1, 2]);
  assert.deepEqual(asked, [1, 2]);
});

test('it asks for the most the API gives in a page, and stops at the page limit', async () => {
  assert.equal(PAGE_SIZE, 100);   // PageParams.size is le=100 in backend/app/core/pagination.py
  let calls = 0;
  const all = await firstValueFrom(allPages((n, size) => { calls++; return of(rows(n * size, size)); }));
  assert.equal(calls, MOST_PAGES);
  assert.equal(all.length, MOST_PAGES * PAGE_SIZE);
});

test('invoices, follow-ups, receipts, documents and payments are asked for page by page', () => {
  const billing = src('core/services/billing.service.ts');
  for (const path of ['/invoices`', '/follow-ups`', '/receipts`']) {
    assert.match(billing, new RegExp(`allPages\\(\\(page, size\\) => this\\.http\\.get<[A-Za-z]+\\[\\]>\\(\`\\$\\{this\\.api\\}${path.replace('/', '\\/')}`), path);
  }
  assert.match(src('core/services/documents.service.ts'), /allPages\(\(page, size\) => this\.http\.get<DocFile\[\]>\(this\.api, \{ params: \{ \.\.\.params, page, size \} \}\)\)/);
  assert.match(src('core/services/payment.service.ts'), /allPages\(\(page, size\) => this\.http\.get<Payment\[\]>\(this\.api, \{ params: \{ page, size \} \}\)\)/);
});

test('the long lists draw a first hundred rows and offer the rest', () => {
  for (const screen of ['matters/matters', 'billing/billing', 'documents/documents', 'payments/payments']) {
    assert.match(src(`features/${screen}.component.html`), /<vs-show-more \[total\]="[a-zA-Z]+\(\)\.length" \[\(shown\)\]="shown" \/>/, screen);
    assert.match(src(`features/${screen}.component.ts`), /shown = signal\(SHOW_STEP\)/, screen);
  }
  assert.match(src('features/admin/audit-log.component.html'), /Show older entries/);
});
