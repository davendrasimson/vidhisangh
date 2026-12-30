// The public /terms and /privacy pages: the same text as docs/, the same version the backend asks
// members to accept, and nothing left from the retired practice-management product.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const { TERMS_MD, PRIVACY_NOTICE_MD, LEGAL_VERSION, renderMarkdown, legalToc } =
  await import('../src/app/features/legal/legal-text.ts');
const { canPostpone, postponedToday, todayIso } = await import('../src/app/layout/shell/terms-notice-period.ts');

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const doc = (name) => read(`../../docs/${name}`).replace(/\r\n/g, '\n').trim();
const versionOf = (md) => /^\*\*Version (\d{4}-\d{2}-\d{2}) /m.exec(md)?.[1];

test('the pages show exactly what docs/ says (run scripts/sync-legal-text.mjs after an edit)', () => {
  assert.equal(TERMS_MD.trim(), doc('TERMS.md'));
  assert.equal(PRIVACY_NOTICE_MD.trim(), doc('PRIVACY_NOTICE.md'));
});

test('the version in the text is the version the backend asks members to accept', () => {
  const terms = versionOf(TERMS_MD);
  const notice = versionOf(PRIVACY_NOTICE_MD);
  assert.equal(LEGAL_VERSION, terms);
  for (const file of ['../../backend/app/core/config.py', '../../backend/app/modules/privacy/config.py']) {
    const py = read(file);
    assert.equal(/CURRENT_TERMS_VERSION"?:?[^"\n]*"(\d{4}-\d{2}-\d{2})"/.exec(py)?.[1], terms, `${file}: terms version`);
    assert.equal(/CURRENT_PRIVACY_NOTICE_VERSION"?:?[^"\n]*"(\d{4}-\d{2}-\d{2})"/.exec(py)?.[1], notice, `${file}: notice version`);
  }
});

test('existing members get 30 days: the date in the Terms is the date the backend enforces', () => {
  const effective = /TERMS_EFFECTIVE_DATE: str = "(\d{4}-\d{2}-\d{2})"/.exec(read('../../backend/app/core/config.py'))?.[1];
  assert.ok(effective, 'TERMS_EFFECTIVE_DATE in config.py');
  const days = (Date.parse(effective) - Date.parse(versionOf(TERMS_MD))) / 86_400_000;
  assert.equal(days, 30);
  const [y, m, d] = effective.split('-').map(Number);
  const written = `${d} ${new Date(Date.UTC(y, m - 1, d)).toLocaleString('en-GB', { month: 'long', timeZone: 'UTC' })} ${y}`;
  assert.ok(TERMS_MD.includes(written), `the Terms name ${written}`);
});

test('network first, practice tools free, no case data: what the documents say', () => {
  for (const [name, md] of [['Terms', TERMS_MD], ['Privacy Notice', PRIVACY_NOTICE_MD]]) {
    for (const gone of [/Razorpay/, /Paid plans are billed/, /practice-management and professional-network platform/, /subscription/i,
      /practice tools had been retired[^;]*;(?! that was a mistake)/]) {
      assert.doesNotMatch(md, gone, `${name}: ${gone}`);
    }
    assert.match(md, /What changed in this version/);
    assert.match(md, /practice tools stay/);
    assert.match(md, /judgment pages and advocates' pages built from court records have been withdrawn/);
  }
  assert.match(TERMS_MD, /professional network of India's legal fraternity/);
  assert.match(TERMS_MD, /The Service, including the practice tools, is free/);
  assert.match(TERMS_MD, /## Schedule A: Data Processing Terms/);
  assert.match(TERMS_MD, /We no longer publish judgments, case search or pages for advocates/);
  assert.match(PRIVACY_NOTICE_MD, /## 9\. What we do as a Data Processor for law firms/);
  assert.match(PRIVACY_NOTICE_MD, /## 10\. If you are not a member/);
});

test('both documents render: numbered sections in order, every link resolves', () => {
  for (const [md, sections] of [[TERMS_MD, 17], [PRIVACY_NOTICE_MD, 14]]) {
    const toc = legalToc(md).filter((t) => /^\d/.test(t.text));
    assert.equal(toc.length, sections);
    toc.forEach((t, i) => assert.ok(t.text.startsWith(`${i + 1}. `), t.text));
    const html = renderMarkdown(md);
    assert.doesNotMatch(html, /href="#"/, 'a link the renderer refused');
    assert.doesNotMatch(html, /\\`|\*\*/, 'stray markdown');
  }
  const terms = renderMarkdown(TERMS_MD);
  const refs = [...terms.matchAll(/Sections? (\d+)(?:, (\d+))?(?: or (\d+))?/g)].flatMap((m) => m.slice(1).filter(Boolean));
  assert.ok(refs.length >= 4, 'the Terms cross-refer to their own sections');
  for (const ref of refs) assert.ok(Number(ref) >= 1 && Number(ref) <= 17, `Section ${ref} exists`);
  const refsInNotice = [...PRIVACY_NOTICE_MD.matchAll(/section (\d+)/g)].map((m) => Number(m[1]));
  for (const ref of refsInNotice) assert.ok(ref >= 1 && ref <= 14, `notice section ${ref} exists`);
});

test('the acceptance prompt can be put off only before the effective date, and only for the day', () => {
  assert.equal(canPostpone('2027-01-29', '2026-12-30'), true);
  assert.equal(canPostpone('2027-01-29', '2027-01-28'), true);
  assert.equal(canPostpone('2027-01-29', '2027-01-29'), false);
  assert.equal(canPostpone('2027-01-29', '2027-02-01'), false);
  assert.equal(canPostpone(undefined, '2026-12-30'), false);
  assert.equal(canPostpone('soon', '2026-12-30'), false);
  assert.equal(postponedToday('2026-12-30|2026-12-31', '2026-12-30', '2026-12-31'), true);
  assert.equal(postponedToday('2026-12-30|2026-12-31', '2026-12-30', '2027-01-01'), false, 'asks again the next day');
  assert.equal(postponedToday('2026-09-27|2026-12-31', '2026-12-30', '2026-12-31'), false, 'a newer version asks again');
  assert.equal(postponedToday(null, '2026-12-30', '2026-12-31'), false);
  assert.equal(todayIso(new Date(2027, 0, 5, 23, 30)), '2027-01-05');
});
