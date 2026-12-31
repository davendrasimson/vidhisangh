import type { GroupPost } from '@core/models/groups.models';
import type { FeedItem } from '@core/models/network.models';

/** A group post in the shape the post card reads: its reaction, saved mark and repost as on the feed (31 Dec
 *  2026); what a group post cannot have (a link card, mentions, hashtags below) is empty, so the card shows
 *  none of it. From an API that only knows Like, a like is the card's plain 👍. Without the author fields
 *  nothing is offered: no profile link, no Connect. */
export function asCard(post: GroupPost): FeedItem {
  return {
    id: post.id,
    author_id: post.author_id,
    author_name: post.author_name,
    author_headline: post.author_headline ?? null,
    author_avatar_url: post.author_avatar_url,
    post_type: 'text',
    title: null,
    content: post.content,
    content_html: post.content_html ?? null,
    images: post.images ?? [],
    visibility: 'public',
    hashtags: [],
    like_count: post.like_count,
    comment_count: post.comment_count,
    share_count: post.share_count ?? 0,
    created_at: post.created_at,
    link_url: null,
    link_title: null,
    link_description: null,
    link_image: null,
    link_site_name: null,
    my_reaction: post.my_reaction ?? (post.liked ? 'like' : null),
    bookmarked: post.bookmarked ?? false,
    shared_from_id: post.shared_from_id ?? null,
    shared_author_name: post.shared_author_name ?? null,
    shared_author_avatar_url: post.shared_author_avatar_url ?? null,
    shared_content: post.shared_content ?? null,
    shared_created_at: post.shared_created_at ?? null,
    shared_images: post.shared_images ?? [],
    mentions: [],
    author_verified: post.author_verified ?? false,
    author_profile: post.author_profile ?? false,
    author_relation: post.author_relation ?? null,
    reaction_types: post.reaction_types?.length ? post.reaction_types : post.like_count ? ['like'] : [],
  };
}
