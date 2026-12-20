// Reactions on VidhiSangh Daily items (20 Dec 2026): one per member, tap again to remove, pick another to change.
import { test } from 'node:test';
import assert from 'node:assert/strict';

const { nextSummary, topReactions, shortExcerpt, dailyReadUrl } = await import('../src/app/features/daily/daily-reactions.ts');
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

test('share excerpt and the deep link to the exact item', () => {
  assert.equal(shortExcerpt('one two three four', 9), 'one two…');
  assert.equal(shortExcerpt(null), '');
  assert.equal(dailyReadUrl('https://vidhisangh.com', 'section:bnss:365', '2026-12-20'),
    'https://vidhisangh.com/app/daily/read?item=section%3Abnss%3A365&day=2026-12-20');
});
