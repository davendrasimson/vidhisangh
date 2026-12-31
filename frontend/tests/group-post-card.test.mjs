// A group post in the shape the post card reads (features/groups/group-post-card.ts).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { asCard } from '../src/app/features/groups/group-post-card.ts';

const post = {
  id: 'p1', group_id: 'g1', author_id: 'u1', author_name: 'Adv. Asha', author_avatar_url: null,
  content: 'Cause list is out. #Listing', content_html: null, images: [{ id: 'i1', width: 800, height: 600 }],
  like_count: 2, comment_count: 1, created_at: '2026-12-31T10:00:00Z', liked: true,
  author_headline: 'Advocate, High Court', author_verified: true, author_profile: true, author_relation: 'none',
};

test('a liked group post is the card\'s plain like', () => {
  const card = asCard(post);
  assert.equal(card.my_reaction, 'like');
  assert.deepEqual(card.reaction_types, ['like']);
  assert.equal(card.like_count, 2);
  assert.equal(card.comment_count, 1);
});

test('nobody has liked it: no reaction icons, nothing pressed', () => {
  const card = asCard({ ...post, like_count: 0, liked: false });
  assert.equal(card.my_reaction, null);
  assert.deepEqual(card.reaction_types, []);
});

test('the author fields the card shows are carried over', () => {
  const card = asCard(post);
  assert.equal(card.author_headline, 'Advocate, High Court');
  assert.equal(card.author_verified, true);
  assert.equal(card.author_profile, true);
  assert.equal(card.author_relation, 'none');
  assert.deepEqual(card.images, post.images);
});

test('a post just created has no author fields: no profile link, nothing to connect to', () => {
  const { author_headline, author_verified, author_profile, author_relation, ...bare } = post;
  const card = asCard(bare);
  assert.equal(card.author_headline, null);
  assert.equal(card.author_verified, false);
  assert.equal(card.author_profile, false);
  assert.equal(card.author_relation, null);
});

test('what a group post cannot have is empty, so the card shows none of it', () => {
  const card = asCard(post);
  assert.equal(card.share_count, 0);
  assert.equal(card.bookmarked, false);
  assert.equal(card.shared_from_id, null);
  assert.equal(card.link_url, null);
  assert.deepEqual(card.mentions, []);
  assert.deepEqual(card.hashtags, []);
});
