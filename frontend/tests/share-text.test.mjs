// "Share to VidhiSangh" (20 Dec 2026): what another app shares becomes the text of a new post.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const { sharedText } = await import('../src/app/core/platform/share-text.ts');

test('subject, text and link each on their own line', () => {
  assert.equal(sharedText('Bail order', 'Read this', 'https://example.org/a'), 'Bail order\nRead this\nhttps://example.org/a');
});

test('a link already inside the text is not repeated', () => {
  assert.equal(sharedText(null, 'See https://example.org/a', 'https://example.org/a'), 'See https://example.org/a');
  assert.equal(sharedText('Same', 'Same', ''), 'Same');
});

test('nothing shared gives an empty post', () => {
  assert.equal(sharedText(undefined, '  ', null), '');
});

test('Android lists the app for shared text and photos, and the web app has a share target', () => {
  const manifest = readFileSync(new URL('../android/app/src/main/AndroidManifest.xml', import.meta.url), 'utf8');
  assert.match(manifest, /android\.intent\.action\.SEND"/);
  assert.match(manifest, /android\.intent\.action\.SEND_MULTIPLE"/);
  assert.match(manifest, /mimeType="image\/\*"/);
  assert.match(manifest, /mimeType="text\/plain"/);
  const main = readFileSync(new URL('../android/app/src/main/java/com/vidhisangh/app/MainActivity.java', import.meta.url), 'utf8');
  assert.match(main, /registerPlugin\(ShareInboxPlugin\.class\)/);
  const web = JSON.parse(readFileSync(new URL('../public/manifest.webmanifest', import.meta.url), 'utf8'));
  assert.equal(web.share_target.action, '/app/dashboard');
  assert.deepEqual(web.share_target.params, { title: 'share_title', text: 'share_text', url: 'share_url' });
});
