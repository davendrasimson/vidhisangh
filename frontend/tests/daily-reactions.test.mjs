// Reactions on VidhiSangh Daily items (20 Dec 2026): one per member, tap again to remove, pick another to change.
import { test } from 'node:test';
import assert from 'node:assert/strict';

const { nextSummary, topReactions, shortExcerpt, publicItemPath } = await import('../src/app/features/daily/daily-reactions.ts');
const none = { counts: {}, total: 0, mine: null };

test('first reaction adds one', () => {
  assert.deepEqual(nextSummary(none, 'like'), { counts: { like: 1 }, total: 1, mine: 'like' });
});

test('the same reaction again removes it', () => {
  assert.deepEqual(nextSummary({ counts: { like: 3 }, total: 3, mine: 'like' }, 'like'), { counts: { like: 2 }, total: 2, mine: null });
  assert.deepEqual(nextSummary({ counts: { like: 1 }, total: 1, mine: 'like' }, 'like'), none);
});

test('another reaction replaces mine: the total stays', () => {
  assert.deepEqual(nextSummary({ counts: { like: 2, curious: 1 }, total: 3, mine: 'like' }, 'curious'),
    { counts: { like: 1, curious: 2 }, total: 3, mine: 'curious' });
});

test('the counts passed in are not changed (rollback keeps the old object)', () => {
  const before = { counts: { like: 1 }, total: 1, mine: 'like' };
  nextSummary(before, 'support');
  assert.deepEqual(before, { counts: { like: 1 }, total: 1, mine: 'like' });
});

test('top reactions: most used first, at most three', () => {
  assert.deepEqual(topReactions({ counts: { like: 1, insightful: 5, celebrate: 2, curious: 3 }, total: 11, mine: null }), ['💡', '🤔', '🎉']);
});

test('share excerpt', () => {
  assert.equal(shortExcerpt('one two three four', 9), 'one two…');
  assert.equal(shortExcerpt(null), '');
});

test('shared links go to the public pages, readable without an account', () => {
  const acts = ['bns', 'bnss'];
  assert.equal(publicItemPath('section:bnss:365', acts), '/acts/bnss/section-365/');
  assert.equal(publicItemPath('section:bns:103(1)', acts), '/acts/bns/section-103/');
  assert.equal(publicItemPath('section:bns:Schedule', acts), '/acts/bns/');
  assert.equal(publicItemPath('section:gst:9', acts), '/acts/');
  assert.equal(publicItemPath('judgment:8D155A45-EC9E-47E3-B532-1266E5571828', acts), '/judgments/8d155a45-ec9e-47e3-b532-1266e5571828/');
  assert.equal(publicItemPath('otd:8d155a45-ec9e-47e3-b532-1266e5571828', acts), '/judgments/8d155a45-ec9e-47e3-b532-1266e5571828/');
  assert.equal(publicItemPath('otd:1973-04-24', acts), '/');
  assert.equal(publicItemPath('quiz:q017', acts, '/acts/bns/section-2/'), '/acts/bns/section-2/');
  assert.equal(publicItemPath('quiz:q017', acts, 'https://evil.example/'), '/');
});
