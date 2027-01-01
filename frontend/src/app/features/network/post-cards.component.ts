import { ChangeDetectionStrategy, Component, inject, input, model, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { DatePipe, NgTemplateOutlet } from '@angular/common';
import { RouterLink } from '@angular/router';
import { Observable, firstValueFrom } from 'rxjs';
import { MatIconModule } from '@angular/material/icon';
import { MatButtonModule } from '@angular/material/button';
import { MatMenuModule } from '@angular/material/menu';
import { AuthService } from '@core/auth/auth.service';
import { publicOrigin } from '@core/platform/platform';
import { NetworkService } from '@core/services/network.service';
import { NotificationService } from '@core/services/notification.service';
import { PhotoViewerService } from '@shared/photo-viewer/photo-viewer.service';
import { TellAFriendService } from '@core/services/tell-a-friend.service';
import { TextPart, countLabel, extraTags, linkLabel, photoLayout, tagHtml, textParts, timeAgo } from './post-text';
import { Comment, FeedItem, PostReportCategory, ReactionType } from '@core/models/network.models';
import { POST_VIEWS } from '@core/product/network-only';

/** backend app/modules/network/official.py OFFICIAL_AUTHOR_ID */
export const OFFICIAL_AUTHOR_ID = '5e1d0f00-7a1d-4e5a-9c0b-000000000001';

/** What the card reads of a comment (a group's comments have the same fields). */
export type PostComment = Pick<Comment, 'id' | 'author_id' | 'author_name' | 'author_avatar_url' | 'body' | 'created_at'>;

/** Where a card's actions go: the network's own posts unless a page passes its own (a group does). */
export interface PostActions {
  react(post: FeedItem, kind: ReactionType): Observable<unknown>;
  unreact(post: FeedItem): Observable<unknown>;
  comments(post: FeedItem): Observable<PostComment[]>;
  addComment(post: FeedItem, body: string): Observable<PostComment>;
  deleteComment(comment: PostComment): Observable<unknown>;
  deletePost(post: FeedItem): Observable<unknown>;
  report(post: FeedItem, category: PostReportCategory, reason: string): Observable<{ ticket_number: string }>;
  /** Repost, with the member's own words above it when they wrote some; answers with the new post. */
  repost(post: FeedItem, thoughts: string): Observable<FeedItem>;
  /** Save (`on`) or take out of the saved ones. */
  bookmark(post: FeedItem, on: boolean): Observable<unknown>;
  /** The phone's share sheet for this post; the network's own wording when absent. */
  sendOut?(post: FeedItem): Promise<void>;
}

/** Posts that belong to a group: a repost stays inside the group, and its managers can delete. */
export interface PostGroup {
  name: string;
  /** The viewer is the group's owner or an admin. */
  moderator: boolean;
}

/**
 * The post card, for every place posts are shown (31 Dec 2026): Home · For you, a member's page and a
 * group's feed. The page owns the list (which posts, more on scroll); the card owns what happens on a post.
 */
@Component({
  selector: 'app-post-cards',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, DatePipe, NgTemplateOutlet, RouterLink, MatIconModule, MatButtonModule, MatMenuModule],
  host: { '(document:pointerdown)': 'closePickerOutside($event)' },
  templateUrl: './post-cards.component.html',
  styleUrl: './post-cards.component.scss',
})
export class PostCardsComponent {
  protected readonly postViews = POST_VIEWS;
  private readonly net = inject(NetworkService);
  private readonly notify = inject(NotificationService);
  protected readonly auth = inject(AuthService);
  private readonly tellAFriend = inject(TellAFriendService);
  private readonly photoViewer = inject(PhotoViewerService);

  /** The posts on show. The card changes them in place: a reaction, a count, a post deleted or blocked away. */
  readonly posts = model.required<FeedItem[]>();
  /** Members the viewer has just asked to connect with; shared with the page (the feed's rail shows it too). */
  readonly asked = model<Set<string>>(new Set());
  /** Other than the network's own posts: where the actions go. */
  readonly actions = input<PostActions | null>(null);
  readonly group = input<PostGroup | null>(null);
  /** Connect on the card. Off on a member's own page, where the page's header already offers it. */
  readonly connectOffered = input(true);

  /** A repost was made: the page decides whether it shows at the top. */
  readonly reposted = output<FeedItem>();
  /** A post was taken out of the saved ones. */
  readonly unsaved = output<FeedItem>();
  /** A post was deleted (the card has already removed it). */
  readonly removed = output<FeedItem>();
  /** The viewer blocked this member (their posts are already gone from the list). */
  readonly blocked = output<string>();

  private readonly network: PostActions = {
    react: (post, kind) => this.net.react(post.id, kind),
    unreact: (post) => this.net.unreact(post.id),
    comments: (post) => this.net.comments(post.id),
    addComment: (post, body) => this.net.addComment(post.id, body),
    deleteComment: (comment) => this.net.deleteComment(comment.id),
    deletePost: (post) => this.net.deletePost(post.id),
    report: (post, category, reason) => this.net.reportPost(post.id, category, reason),
    repost: (post, thoughts) => this.net.share(post.id, thoughts),
    bookmark: (post, on) => (on ? this.net.bookmark(post.id) : this.net.unbookmark(post.id)),
  };
  private act(): PostActions { return this.actions() ?? this.network; }

  protected readonly expanded = signal<Set<string>>(new Set());

  /** A long post shows its first lines with "See more" until opened. */
  protected clamped(post: FeedItem): boolean {
    return !this.expanded().has(post.id) && (post.content?.length ?? 0) > 420;
  }

  protected expand(post: FeedItem): void {
    this.expanded.update((s) => new Set(s).add(post.id));
  }

  /** The original inside a repost shows its first lines; the member opens the rest. */
  protected quoteClamped(post: FeedItem): boolean {
    return !this.expanded().has(`q:${post.id}`) && (post.shared_content?.length ?? 0) > 280;
  }

  protected expandQuote(post: FeedItem): void {
    this.expanded.update((s) => new Set(s).add(`q:${post.id}`));
  }

  // Per-post UI state.
  protected readonly openComments = signal<Record<string, PostComment[] | undefined>>({});
  protected readonly commentDraft = signal<Record<string, string>>({});
  protected readonly reactionPickerPost = signal<string | null>(null);
  protected readonly reportingPost = signal<string | null>(null);
  protected readonly submittingReport = signal(false);
  protected reportCategory: PostReportCategory = 'spam';
  protected reportReason = '';
  protected readonly reportedPosts = signal<Set<string>>(new Set());
  protected readonly reactions: ReadonlyArray<{ type: ReactionType; emoji: string; label: string }> = [
    { type: 'like', emoji: '👍', label: 'Like' },
    { type: 'insightful', emoji: '💡', label: 'Insightful' },
    { type: 'celebrate', emoji: '🎉', label: 'Celebrate' },
    { type: 'support', emoji: '🙏', label: 'Support' },
    { type: 'curious', emoji: '🤔', label: 'Curious' },
  ];

  protected myInitials(): string {
    const mine = this.initials(this.auth.user()?.full_name ?? '');
    return mine === '?' ? 'U' : mine;
  }

  // ── What the card shows ────────────────────────────────────────
  /** Where the author's name and photo lead: the member's own profile, a colleague's page, or nowhere
   *  (the official account; a member whose chosen audience leaves the viewer out). */
  protected profileLink(post: FeedItem): unknown[] | null {
    if (post.author_id === this.auth.user()?.id) return ['/app/profile'];
    return post.author_profile ? ['/app/people', post.author_id] : null;
  }

  protected personLink(userId: string): unknown[] {
    return userId === this.auth.user()?.id ? ['/app/profile'] : ['/app/people', userId];
  }

  /** How the member stands to the author; a request sent from a card shows at once on all their posts. */
  protected relation(post: FeedItem): string | null {
    if (post.author_id === this.auth.user()?.id) return null;
    if (this.asked().has(post.author_id) && post.author_relation === 'none') return 'pending_out';
    return post.author_relation ?? null;
  }

  protected readonly connecting = signal<string | null>(null);
  protected async connect(post: FeedItem): Promise<void> {
    if (this.connecting()) return;
    this.connecting.set(post.author_id);
    try {
      await firstValueFrom(this.net.connect(post.author_id));
      this.asked.update((s) => new Set(s).add(post.author_id));
      this.notify.success(`Request sent to ${post.author_name}.`);
    } catch { /* handled */ } finally { this.connecting.set(null); }
  }

  /** The author deletes their post; in a group its managers can too. */
  protected canDelete(post: FeedItem): boolean {
    return post.author_id === this.auth.user()?.id || !!this.group()?.moderator;
  }

  protected canDeleteComment(comment: PostComment): boolean {
    return comment.author_id === this.auth.user()?.id || !!this.group()?.moderator;
  }

  protected ago(iso: string): string { return timeAgo(iso); }
  protected label(url: string): string { return linkLabel(url); }
  protected count(n: number, one: string, many: string): string { return countLabel(n, one, many); }
  protected layout(count: number): string { return photoLayout(count); }
  private readonly partsOf = new Map<string, TextPart[]>();
  protected parts(text: string): TextPart[] {
    let parts = this.partsOf.get(text);
    if (!parts) {
      if (this.partsOf.size > 400) this.partsOf.clear();
      this.partsOf.set(text, (parts = textParts(text)));
    }
    return parts;
  }
  private readonly tagsOf = new Map<string, string[]>();
  protected tagsBelow(post: FeedItem): string[] {
    let tags = this.tagsOf.get(post.id);
    if (!tags) this.tagsOf.set(post.id, (tags = extraTags(post.hashtags, post.content ?? '')));
    return tags;
  }
  /** A formatted post's body with its hashtags coloured (the HTML is the server's cleaned copy). */
  private readonly htmlOf = new Map<string, string>();
  protected body(html: string): string {
    let out = this.htmlOf.get(html);
    if (out === undefined) {
      if (this.htmlOf.size > 200) this.htmlOf.clear();
      this.htmlOf.set(html, (out = tagHtml(html)));
    }
    return out;
  }
  /** The reaction icons beside the count: the kinds on the post, or a plain like until the server says. */
  protected kinds(post: FeedItem): ReactionType[] {
    return post.reaction_types?.length ? post.reaction_types : ['like'];
  }

  protected async copyText(post: FeedItem): Promise<void> {
    try {
      await navigator.clipboard.writeText(post.content || post.link_url || '');
      this.notify.success('Post text copied.');
    } catch {
      this.notify.error('Could not copy the text.');
    }
  }

  protected async toggleBookmark(post: FeedItem): Promise<void> {
    const saved = post.bookmarked;
    this.patch(post.id, { bookmarked: !saved });
    try {
      await firstValueFrom(this.act().bookmark(post, !saved));
      if (saved) this.unsaved.emit(post);
    } catch {
      this.patch(post.id, { bookmarked: saved });
    }
  }

  /** Posts by the official VidhiSangh account (legal news; the welcome posts in a group). */
  protected isOfficial(post: { author_id: string }): boolean {
    return post.author_id === OFFICIAL_AUTHOR_ID;
  }

  /** Share to any app through the phone's share sheet (20 Dec 2026; WhatsApp-only before): the post's public
   *  link when it has one (legal news); otherwise an excerpt and an invitation to join, since posts
   *  themselves need sign-in. A group words its own. */
  protected sendOut(post: FeedItem): Promise<void> {
    const own = this.act().sendOut;
    if (own) return own(post);
    const excerpt = (post.content || '').replace(/\s+/g, ' ').trim();
    const short = excerpt.length > 220 ? `${excerpt.slice(0, 220).replace(/\s+\S*$/, '')}…` : excerpt;
    if (post.link_url && /^https:\/\//.test(post.link_url)) {
      return this.tellAFriend.shareLink(post.link_title || 'VidhiSangh', post.link_title || short, post.link_url);
    }
    return this.tellAFriend.shareLink(`${post.author_name} on VidhiSangh`, `${post.author_name} on VidhiSangh: "${short}" Join India's legal network:`,
      `${publicOrigin()}/auth/register?utm_source=post_share`);
  }

  protected initials(name: string): string {
    return name.split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase() || '?';
  }

  /** Hide a preview image that fails to load (missing/slow OG image). */
  protected onPreviewImgError(ev: Event): void {
    (ev.target as HTMLElement).style.display = 'none';
  }

  protected imageUrl(id: string): string { return this.net.postImageUrl(id); }

  /** Full-screen viewer for a post's (or a repost's original) photos. */
  protected openPhotos(post: FeedItem, start: number): void {
    this.photoViewer.open((post.images ?? []).map((i) => this.imageUrl(i.id)), start);
  }
  protected openShared(post: FeedItem, start: number): void {
    this.photoViewer.open((post.shared_images ?? []).map((i) => this.imageUrl(i.id)), start);
  }

  protected async deletePost(post: FeedItem): Promise<void> {
    if (!window.confirm(this.group() ? 'Delete this post? It is removed from the group.' : 'Delete this post? It is removed from every feed.')) return;
    try {
      await firstValueFrom(this.act().deletePost(post));
      this.posts.update((list) => list.filter((p) => p.id !== post.id));
      // A repost taken down is no longer counted on the original.
      const origin = post.shared_from_id ? this.postById(post.shared_from_id) : undefined;
      if (origin) this.patch(origin.id, { share_count: Math.max(0, origin.share_count - 1) });
      this.removed.emit(post);
      this.notify.success('Post deleted.');
    } catch { /* handled */ }
  }

  protected reactionFor(type: ReactionType | null): { emoji: string; label: string } {
    return this.reactions.find((item) => item.type === type) ?? { emoji: '👍', label: 'Like' };
  }

  // Like is one tap (it took two: open the picker, then choose). Holding the button on a phone, or resting
  // the mouse on it, offers the other reactions (a group's posts too, since 31 Dec 2026).
  private holdTimer?: ReturnType<typeof setTimeout>;
  private hoverTimer?: ReturnType<typeof setTimeout>;
  private held = false;

  protected tapReact(post: FeedItem): void {
    if (this.held) { this.held = false; return; }   // the hold already opened the picker
    clearTimeout(this.hoverTimer);
    void this.selectReaction(post, post.my_reaction ?? 'like');
  }

  protected pressReact(post: FeedItem, ev: PointerEvent): void {
    this.held = false;
    if (ev.pointerType === 'mouse') return;
    clearTimeout(this.holdTimer);
    this.holdTimer = setTimeout(() => {
      this.held = true;
      this.reactionPickerPost.set(post.id);
      try { navigator.vibrate?.(10); } catch { /* not allowed here */ }
    }, 380);
  }

  protected releaseReact(): void {
    clearTimeout(this.holdTimer);
  }

  protected hoverReact(post: FeedItem, ev: PointerEvent): void {
    if (ev.pointerType !== 'mouse') return;
    clearTimeout(this.hoverTimer);
    this.hoverTimer = setTimeout(() => this.reactionPickerPost.set(post.id), 450);
  }

  protected leaveReact(ev: PointerEvent): void {
    if (ev.pointerType !== 'mouse') return;
    clearTimeout(this.hoverTimer);
    this.hoverTimer = setTimeout(() => this.reactionPickerPost.set(null), 300);
  }

  /** A tap anywhere else closes the reaction picker. */
  protected closePickerOutside(ev: Event): void {
    if (this.reactionPickerPost() === null) return;
    if ((ev.target as HTMLElement | null)?.closest?.('.vs-reaction-control')) return;
    this.reactionPickerPost.set(null);
  }

  protected async selectReaction(post: FeedItem, reaction: ReactionType): Promise<void> {
    const previous = post.my_reaction;
    const remove = previous === reaction;
    this.reactionPickerPost.set(null);
    clearTimeout(this.hoverTimer);
    // Optimistic update, the icons beside the count included.
    const count = Math.max(0, post.like_count + (remove ? -1 : previous ? 0 : 1));
    const kinds = post.reaction_types ?? [];
    const reaction_types = count === 0 ? [] : remove || kinds.includes(reaction) ? kinds : [...kinds, reaction].slice(0, 3);
    this.patch(post.id, { my_reaction: remove ? null : reaction, like_count: count, reaction_types });
    try {
      await firstValueFrom(remove ? this.act().unreact(post) : this.act().react(post, reaction));
    } catch {
      this.patch(post.id, { my_reaction: post.my_reaction, like_count: post.like_count, reaction_types: kinds });
    }
  }

  protected openReport(post: FeedItem): void {
    this.reportingPost.set(post.id);
    this.reportCategory = 'spam';
    this.reportReason = '';
    // The menu is at the top of the card and the form opens under it: bring the form into view on a long post.
    setTimeout(() => document.getElementById(`report-${post.id}`)?.scrollIntoView({ block: 'center', behavior: 'smooth' }), 60);
  }

  /** Block the author of a post (App Store guideline 1.2); their posts leave the list at once. */
  protected async blockAuthor(post: FeedItem): Promise<void> {
    if (!confirm(`Block ${post.author_name}? Their posts, comments and messages disappear for you, and they cannot contact you. Unblock later under Settings → Privacy.`)) return;
    try {
      await firstValueFrom(this.net.block(post.author_id));
      this.posts.update((list) => list.filter((p) => p.author_id !== post.author_id));
      this.reportingPost.set(null);
      this.blocked.emit(post.author_id);
      this.notify.success(`${post.author_name} is blocked.`);
    } catch {
      this.notify.error('Could not block this member. Please try again.');
    }
  }

  protected cancelReport(): void {
    this.reportingPost.set(null);
    this.reportReason = '';
  }

  protected async submitReport(post: FeedItem): Promise<void> {
    const reason = this.reportReason.trim();
    if (reason.length < 10 || this.submittingReport()) return;
    this.submittingReport.set(true);
    try {
      const result = await firstValueFrom(this.act().report(post, this.reportCategory, reason));
      this.reportedPosts.update((current) => new Set(current).add(post.id));
      this.reportingPost.set(null);
      this.notify.success(`Report ${result.ticket_number} sent to the Grievance Cell.`);
    } catch {
      /* handled */
    } finally {
      this.submittingReport.set(false);
    }
  }

  protected readonly repostingPost = signal<string | null>(null);
  protected readonly reposting = signal(false);
  protected repostText = '';
  protected startRepost(post: FeedItem): void {
    this.repostText = '';
    this.repostingPost.set(post.id);
  }

  /** Repost to the member's feed, with a few words of their own when they wrote some. A group's post is
   *  reposted inside the group: what is said there stays with its members. */
  protected async share(post: FeedItem, thoughts = ''): Promise<void> {
    if (this.reposting()) return;
    this.reposting.set(true);
    try {
      const repost = await firstValueFrom(this.act().repost(post, thoughts.trim()));
      this.repostingPost.set(null);
      // Reflect the incremented share count on the source card.
      const sourceId = post.shared_from_id ?? post.id;
      this.patch(sourceId, { share_count: (this.postById(sourceId)?.share_count ?? 0) + 1 });
      this.reposted.emit(repost);
      this.notify.success(this.group() ? `Reposted in ${this.group()!.name}.` : 'Reposted to your feed.');
    } catch {
      /* handled */
    } finally {
      this.reposting.set(false);
    }
  }

  private postById(id: string): FeedItem | undefined {
    return this.posts().find((p) => p.id === id);
  }

  protected readonly commentsLoading = signal<Set<string>>(new Set());
  protected readonly commenting = signal<string | null>(null);

  /** Open or close a post's comments. From the Comment button (`write`) they stay open and the box takes the cursor. */
  protected async toggleComments(post: FeedItem, write = false): Promise<void> {
    const open = this.openComments();
    if (open[post.id] !== undefined) {
      if (write) this.focusComment(post.id);
      else this.openComments.set({ ...open, [post.id]: undefined });
      return;
    }
    if (this.commentsLoading().has(post.id)) return;
    this.commentsLoading.update((s) => new Set(s).add(post.id));
    if (write) this.focusComment(post.id);
    try {
      const comments = await firstValueFrom(this.act().comments(post));
      this.openComments.set({ ...this.openComments(), [post.id]: comments });
    } catch {
      /* handled */
    } finally {
      this.commentsLoading.update((s) => { const next = new Set(s); next.delete(post.id); return next; });
    }
  }

  private focusComment(postId: string): void {
    setTimeout(() => document.getElementById(`comment-${postId}`)?.focus({ preventScroll: false }), 60);
  }

  protected async deleteComment(post: FeedItem, comment: PostComment): Promise<void> {
    if (!window.confirm('Delete this comment?')) return;
    try {
      await firstValueFrom(this.act().deleteComment(comment));
      const left = (this.openComments()[post.id] ?? []).filter((c) => c.id !== comment.id);
      this.openComments.set({ ...this.openComments(), [post.id]: left });
      this.patch(post.id, { comment_count: Math.max(0, (this.postById(post.id)?.comment_count ?? 1) - 1) });
    } catch { /* handled */ }
  }

  protected setCommentDraft(postId: string, value: string): void {
    this.commentDraft.set({ ...this.commentDraft(), [postId]: value });
  }

  protected async submitComment(post: FeedItem): Promise<void> {
    const body = (this.commentDraft()[post.id] ?? '').trim();
    if (!body || this.commenting()) return;
    this.commenting.set(post.id);
    try {
      const comment = await firstValueFrom(this.act().addComment(post, body));
      const current = this.openComments()[post.id] ?? [];
      this.openComments.set({ ...this.openComments(), [post.id]: [...current, comment] });
      this.setCommentDraft(post.id, '');
      this.patch(post.id, { comment_count: (this.postById(post.id)?.comment_count ?? post.comment_count) + 1 });
    } catch {
      /* handled */
    } finally {
      this.commenting.set(null);
    }
  }

  private patch(postId: string, changes: Partial<FeedItem>): void {
    this.posts.update((list) =>
      list.map((p) => (p.id === postId ? { ...p, ...changes } : p)),
    );
  }
}
