// The practice tools (matters, documents, billing, admin): faults found in the test of 2 January 2027
// that the source can be held to. The behaviour itself is covered by backend/tests/test_practice_tools.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (path) => readFileSync(new URL(`../src/app/${path}`, import.meta.url), 'utf8');

test('the eCourts lookup is off, and every screen that offered it asks the switch', () => {
  assert.match(read('core/product/network-only.ts'), /export const ECOURTS_LOOKUP = false;/);
  for (const screen of ['features/dashboard/dashboard.component', 'features/matters/matters.component', 'features/matters/matter-detail.component', 'features/documents/documents.component']) {
    assert.match(read(`${screen}.ts`), /protected readonly ecourts = ECOURTS_LOOKUP;/, screen);
  }
  // No call to action for the lookup outside an `@if (ecourts)`.
  const desk = read('features/dashboard/dashboard.component.html');
  const offers = desk.split('\n').filter((line) => line.includes("open: 'ecourts'"));
  assert.equal(offers.length, 3);
  assert.equal((desk.match(/@if \(ecourts\)/g) ?? []).length, 3);
  assert.match(read('features/matters/matters.component.html'), /@if \(ecourts\) \{\s*<button mat-stroked-button \(click\)="showImport\.set\(true\)/);
  assert.match(read('features/matters/matter-detail.component.html'), /@if \(m\.cnr_number && ecourts\)/);
});

test('a signature drawn with the mouse is not wiped by the label it sits in', () => {
  assert.match(read('shared/signature-pad/signature-pad.component.ts'), /<canvas #canvas \(click\)="\$event\.preventDefault\(\)"/);
});

test('a new API key is sent with the date it stops working', () => {
  assert.match(read('core/services/admin.service.ts'), /createApiKey\(payload: \{ name: string; scopes: string\[\]; expires_at: string \}\)/);
  assert.match(read('features/admin/api-keys.component.ts'), /expires_at: new Date\(Date\.now\(\) \+ this\.validDays \* 86_400_000\)\.toISOString\(\)/);
  const days = [...read('features/admin/api-keys.component.html').matchAll(/\[ngValue\]="(\d+)"/g)].map((m) => Number(m[1]));
  assert.ok(days.length >= 2 && days.every((d) => d > 0 && d < 365), 'the server refuses a key that lasts more than 365 days');
});

test('a file over the limit, and a draft that stops saving, say why', () => {
  const docs = read('features/documents/documents.component.ts');
  assert.equal((docs.match(/catch \(e\) \{ this\.tooLarge\(e\); \}/g) ?? []).length, 2);
  assert.match(docs, /error instanceof UploadTooLargeError\) this\.notify\.error\(error\.message\)/);
  assert.match(read('features/documents/draft-editor.component.ts'), /Your latest changes are not saved/);
});

test('deleting a document or a matter asks first', () => {
  assert.match(read('features/documents/documents.component.ts'), /window\.confirm\(`Delete “\$\{doc\.name\}” and all its versions\?/);
  assert.match(read('features/matters/matter-detail.component.ts'), /window\.confirm\(/);
});

test('the date field says when it cannot read what was typed', () => {
  const field = read('shared/date-input/vs-date-input.component.ts');
  assert.match(field, /Not a date we can read/);
  assert.match(field, /role="alert"/);
});

test('an invoice prints without the app around it', () => {
  const styles = readFileSync(new URL('../src/styles.scss', import.meta.url), 'utf8');
  const print = styles.slice(styles.lastIndexOf('@media print'));
  for (const hidden of ['.vs-sidenav', '.cdk-overlay-container', '.no-print']) assert.ok(print.includes(hidden), hidden);
});

// ── The open items of that test, corrected the same day ─────────────────────────────────────────────

test('an amount below zero has the minus before the rupee sign', async () => {
  const { rupees } = await import('../src/app/core/money.ts');
  assert.equal(rupees(150000.5), '₹1,50,000.50');
  assert.equal(rupees(-5900), '−₹5,900.00');
  assert.equal(rupees('-0.001'), '₹0.00');
  assert.equal(rupees(null), '₹0.00');
  for (const screen of ['features/billing/invoice-detail.component.ts', 'features/billing/public-invoice.component.ts']) {
    assert.match(read(screen), /protected readonly money = rupees;/, screen);
  }
});

test('every practice route asks the permission its menu item asks', () => {
  const routes = read('app.routes.ts');
  const guard = (path) => (routes.match(new RegExp(`path: '${path.replace(/[/:]/g, '\\$&')}',\\n\\s*canActivate: \\[([^\\]]+)\\]`)) ?? [])[1];
  const expected = {
    'matters': "permissionGuard('matter:read')", 'matters/board': "permissionGuard('matter:read')", 'matters/:id': "permissionGuard('matter:read')",
    'documents': "permissionGuard('document:read')", 'calendar': "anyPermissionGuard('hearing:read', 'calendar:read')",
    'crm': "permissionGuard('lead:read')", 'clients': "permissionGuard('client:read')", 'clients/:id': "permissionGuard('client:read')",
    'billing': "anyPermissionGuard('invoice:read', 'timeentry:read')", 'billing/:id': "permissionGuard('invoice:read')",
    'payments': "permissionGuard('invoice:read')", 'analytics': "permissionGuard('analytics:view')",
    'admin/users': "permissionGuard('user:read')", 'admin/audit': "permissionGuard('audit:read')", 'admin/api-keys': "permissionGuard('apikey:manage')",
  };
  for (const [path, want] of Object.entries(expected)) assert.equal(guard(path), want, path);
});

test('revoking a client’s access or an API key asks first', () => {
  assert.match(read('features/portal/matter-portal.component.ts'), /window\.confirm\(`Revoke \$\{a\.client_name/);
  assert.match(read('features/admin/api-keys.component.ts'), /window\.confirm\(`Revoke the key “\$\{k\.name\}”/);
});

test('the invoice form and the client quick-add say what is wrong instead of saving it', () => {
  const billing = read('features/billing/billing.component.ts');
  assert.match(billing, /Add at least one line: a description and a rate\./);
  assert.match(billing, /Complete the line/);
  assert.match(billing, /“Repeat until” is a date after today/);
  assert.match(read('shared/client-picker/vs-client-picker.component.ts'), /Enter the 10-digit mobile number, or leave it empty\./);
});

test('a list that is cut by a cap says so', () => {
  assert.match(read('features/matters/matter-board.component.html'), /b\.total >= 500/);
  assert.match(read('features/billing/billing.component.html'), /timeEntries\(\)\.length >= 1000/);
});
