import test from 'node:test';
import assert from 'node:assert/strict';

const { textParts, tagHtml, linkLabel, extraTags, timeAgo, countLabel, photoLayout } = await import('../src/app/features/network/post-text.ts');

test('plain text splits into text, links and hashtags, in order and with nothing lost', () => {
  const text = 'Moot details: https://example.org/moot/2027. Join us #MootCourt, and #न्याय too.\nSecond line';
  const parts = textParts(text);
  assert.equal(parts.map((p) => p.value).join(''), text);
  assert.deepEqual(parts.filter((p) => p.kind !== 'text'), [
    { kind: 'url', value: 'https://example.org/moot/2027' },
    { kind: 'tag', value: '#MootCourt' },
    { kind: 'tag', value: '#न्याय' },
  ]);
});

test('what is not a hashtag stays text: a number sign inside a word, an address fragment, an entity', () => {
  for (const text of ['Section 5#2 applies', 'see https://example.org/page#part for more', 'C# and &#39; are not tags', 'No tags here.']) {
    const parts = textParts(text);
    assert.equal(parts.filter((p) => p.kind === 'tag').length, 0, text);
    assert.equal(parts.map((p) => p.value).join(''), text);
  }
});

test('a formatted post gets its hashtags wrapped, outside tags and links only', () => {
  assert.equal(tagHtml('<p>Glad to share #Enrolment today</p>'), '<p>Glad to share <span class="vs-post__tag">#Enrolment</span> today</p>');
  assert.equal(tagHtml('<p>#First <strong>#Second</strong></p>'), '<p><span class="vs-post__tag">#First</span> <strong><span class="vs-post__tag">#Second</span></strong></p>');
  const untouched = '<p>See <a href="https://example.org/#top">the page #top</a> and Tom &#39;s &amp;#x27; note</p>';
  assert.equal(tagHtml(untouched), untouched);
  assert.equal(tagHtml('<p>No tags</p>'), '<p>No tags</p>');
  // A bare address typed into a formatted post opens; one that is already a link is left alone.
  assert.equal(tagHtml('<p>Read https://example.org/a?b=1&amp;c=2. Thanks</p>'),
    '<p>Read <a href="https://example.org/a?b=1&amp;c=2" target="_blank" rel="noopener noreferrer nofollow">example.org/a?b=1&amp;c=2</a>. Thanks</p>');
  const linked = '<p><a href="https://example.org/">https://example.org/</a></p>';
  assert.equal(tagHtml(linked), linked);
});

test('link text drops the scheme and shortens a long address', () => {
  assert.equal(linkLabel('https://www.example.org/moot/'), 'example.org/moot');
  const long = linkLabel('https://example.org/' + 'a'.repeat(80));
  assert.equal(long.length, 46);
  assert.ok(long.endsWith('…'));
});

test('the tag row under a post repeats nothing the text already shows', () => {
  assert.deepEqual(extraTags(['MootCourt', 'Delhi', 'delhi'], 'Join us #mootcourt'), ['Delhi']);
  assert.deepEqual(extraTags(['arbitration'], 'No tags in the text'), ['arbitration']);
  assert.deepEqual(extraTags([], 'anything'), []);
});

test('time on a card: minutes, hours, days, then the date as dd/mm/yyyy', () => {
  const now = new Date('2026-12-31T12:00:00+05:30');
  const ago = (ms) => timeAgo(new Date(now.getTime() - ms).toISOString(), now);
  assert.equal(ago(20_000), 'Just now');
  assert.equal(ago(5 * 60_000), '5 min');
  assert.equal(ago(3 * 3_600_000), '3 h');
  assert.equal(ago(2 * 86_400_000), '2 d');
  assert.match(ago(10 * 86_400_000), /^\d{2}\/\d{2}\/2026$/);
  assert.equal(timeAgo('not a date', now), '');
  assert.equal(timeAgo(new Date(now.getTime() + 60_000).toISOString(), now), 'Just now');   // a clock a little ahead
});

test('counts and photo layouts', () => {
  assert.equal(countLabel(1, 'comment', 'comments'), '1 comment');
  assert.equal(countLabel(3, 'comment', 'comments'), '3 comments');
  assert.deepEqual([1, 2, 3, 4].map(photoLayout), ['one', 'two', 'three', 'four']);
});
