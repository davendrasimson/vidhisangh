// VidhiSangh Daily reading view (20 Dec 2026): one section out of a bare-act text file.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const { extractSection } = await import('../src/app/features/daily/daily-section.ts');
const bnss = readFileSync(new URL('../public/bare-acts/text/bnss.txt', import.meta.url), 'utf8');
const bns = readFileSync(new URL('../public/bare-acts/text/bns.txt', import.meta.url), 'utf8');

test('BNSS 365: margin note as title, page header dropped, clauses re-flowed, stops at 366', () => {
  const s = extractSection(bnss, '365');
  assert.ok(s);
  assert.equal(s.number, '365');
  assert.match(s.title, /^Conviction or commitment on evidence partly recorded by one Magistrate and partly by another$/);
  assert.match(s.paragraphs[0], /^\(1\) Whenever any Judge or Magistrate/);
  assert.ok(s.paragraphs.some((p) => p.startsWith('Provided that if the succeeding Judge')));
  const all = s.paragraphs.join(' ');
  assert.doesNotMatch(all, /GAZETTE|366\. \(1\)|open Court/);
  assert.doesNotMatch(all, /\n/);
});

test('BNS 103 (murder) is found; unknown and empty sections are null', () => {
  const s = extractSection(bns, '103');
  assert.ok(s && s.paragraphs.length >= 1);
  assert.equal(s.title, 'Punishment for murder');
  assert.match(s.paragraphs.join(' '), /murder/i);
  assert.equal(extractSection(bns, '99999'), null);
  assert.equal(extractSection(bns, ''), null);
});

test('a reference like "103(1)" or "Section 103" finds the section', () => {
  assert.equal(extractSection(bns, '103(1)')?.number, '103');
  assert.equal(extractSection(bns, 'Section 103')?.number, '103');
});
