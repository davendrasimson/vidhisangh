// More posts on scroll (features/network/post-pager.ts): the list every page of posts grows by.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { PostPager, mergePage } from '../src/app/features/network/post-pager.ts';

const ids = (list) => list.map((p) => p.id).join(',');
const page = (...names) => names.map((id) => ({ id }));

test('a next page is added below, without a post that moved down meanwhile', () => {
  assert.equal(ids(mergePage(page('a', 'b', 'c'), page('c', 'd', 'e'))), 'a,b,c,d,e');
  assert.equal(ids(mergePage([], page('a', 'a', 'b'))), 'a,b');
  assert.equal(ids(mergePage(page('a'), [])), 'a');
});

test('the list grows page by page and ends on a short page', async () => {
  const asked = [];
  const pages = { 1: page('a', 'b'), 2: page('b', 'c'), 3: page('d') };
  const pager = new PostPager(async (n, size) => { asked.push([n, size]); return pages[n] ?? []; }, 2);
  await pager.load();
  assert.equal(ids(pager.posts()), 'a,b');
  assert.equal(pager.done(), false);
  await pager.more();
  assert.equal(ids(pager.posts()), 'a,b,c');
  assert.equal(pager.done(), false);
  await pager.more();
  assert.equal(ids(pager.posts()), 'a,b,c,d');
  assert.equal(pager.done(), true);
  await pager.more();   // nothing further is asked for
  assert.deepEqual(asked, [[1, 2], [2, 2], [3, 2]]);
});

test('a first page that is not full is the whole list', async () => {
  const pager = new PostPager(async () => page('a'), 20);
  await pager.load();
  assert.equal(pager.done(), true);
  assert.equal(pager.loading(), false);
});

test('one request at a time: a second ask while a page is on its way does nothing', async () => {
  let calls = 0;
  let release;
  const pager = new PostPager(async (n) => {
    calls += 1;
    if (n === 1) return page('a', 'b');
    await new Promise((r) => { release = r; });
    return page('c', 'd');
  }, 2);
  await pager.load();
  const first = pager.more();
  const second = pager.more();
  assert.equal(pager.loadingMore(), true);
  await Promise.resolve();
  release();
  await Promise.all([first, second]);
  assert.equal(calls, 2);
  assert.equal(ids(pager.posts()), 'a,b,c,d');
  assert.equal(pager.loadingMore(), false);
});

test('an answer that arrives after the member chose another view is dropped', async () => {
  let view = 'all';
  const waiting = [];
  const pager = new PostPager((n) => new Promise((resolve) => waiting.push({ view, n, resolve })), 2);
  const first = pager.load();
  view = 'saved';
  const second = pager.load(true);
  waiting.find((w) => w.view === 'saved').resolve(page('s1', 's2'));
  waiting.find((w) => w.view === 'all').resolve(page('a1', 'a2'));
  await Promise.all([first, second]);
  assert.equal(ids(pager.posts()), 's1,s2');
  assert.equal(pager.loading(), false);

  // The same for a next page asked for just before the switch.
  const more = pager.more();
  view = 'all';
  const again = pager.load(true);
  assert.equal(ids(pager.posts()), '');
  waiting.find((w) => w.view === 'all' && w.n === 1 && w !== waiting[0]).resolve(page('a1', 'a2'));
  waiting.find((w) => w.view === 'saved' && w.n === 2).resolve(page('s3', 's4'));
  await Promise.all([more, again]);
  assert.equal(ids(pager.posts()), 'a1,a2');
  assert.equal(pager.loadingMore(), false);
});

test('a failing connection ends the asking; loading from the start asks again', async () => {
  let fail = false;
  const pager = new PostPager(async (n) => {
    if (fail) throw new Error('offline');
    return n === 1 ? page('a', 'b') : page('c', 'd');
  }, 2);
  await pager.load();
  fail = true;
  await pager.more();
  assert.equal(pager.done(), true);
  assert.equal(ids(pager.posts()), 'a,b');
  await pager.load();   // the first page fails: what was shown stays
  assert.equal(ids(pager.posts()), 'a,b');
  assert.equal(pager.loading(), false);
  fail = false;
  await pager.load();
  await pager.more();
  assert.equal(ids(pager.posts()), 'a,b,c,d');
});
