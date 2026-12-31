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

test('a liked group post from an API that only knows Like is the card\'s plain like', () => {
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

test('the reaction, its kinds, the saved mark and the repost count are the feed\'s', () => {
  const card = asCard({ ...post, liked: true, my_reaction: 'celebrate', reaction_types: ['celebrate', 'like'], bookmarked: true, share_count: 3 });
  assert.equal(card.my_reaction, 'celebrate');
  assert.deepEqual(card.reaction_types, ['celebrate', 'like']);
  assert.equal(card.bookmarked, true);
  assert.equal(card.share_count, 3);
  // Reactions by others only: nothing pressed, their kinds shown.
  const others = asCard({ ...post, liked: false, my_reaction: null, reaction_types: ['support'] });
  assert.equal(others.my_reaction, null);
  assert.deepEqual(others.reaction_types, ['support']);
});

test('a repost inside the group carries the original it quotes', () => {
  const card = asCard({
    ...post, content: 'Please note.', shared_from_id: 'p0', shared_author_name: 'Adv. Meera', shared_author_avatar_url: null,
    shared_content: 'Court 4 will not sit on Monday.', shared_created_at: '2026-12-30T09:00:00Z', shared_images: [{ id: 'i9', width: 400, height: 300 }],
  });
  assert.equal(card.shared_from_id, 'p0');
  assert.equal(card.shared_author_name, 'Adv. Meera');
  assert.equal(card.shared_content, 'Court 4 will not sit on Monday.');
  assert.equal(card.shared_created_at, '2026-12-30T09:00:00Z');
  assert.deepEqual(card.shared_images, [{ id: 'i9', width: 400, height: 300 }]);
});

test('a plain group post quotes nothing, and what no group post has is empty', () => {
  const card = asCard(post);
  assert.equal(card.share_count, 0);
  assert.equal(card.bookmarked, false);
  assert.equal(card.shared_from_id, null);
  assert.deepEqual(card.shared_images, []);
  assert.equal(card.link_url, null);
  assert.deepEqual(card.mentions, []);
  assert.deepEqual(card.hashtags, []);
});
