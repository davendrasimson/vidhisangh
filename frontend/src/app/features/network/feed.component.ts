import { ChangeDetectionStrategy, Component, DestroyRef, OnInit, computed, effect, inject, signal, viewChild } from '@angular/core';
import { BreakpointObserver } from '@angular/cdk/layout';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { DatePipe } from '@angular/common';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { MatIconModule } from '@angular/material/icon';
import { MatButtonModule } from '@angular/material/button';
import { AuthService } from '@core/auth/auth.service';
import { publicOrigin } from '@core/platform/platform';
import { NetworkService } from '@core/services/network.service';
import { NotificationService } from '@core/services/notification.service';
import { ComposerValue, PostComposerComponent } from './post-composer.component';
import { PhotoViewerService } from '@shared/photo-viewer/photo-viewer.service';
import { TellAFriendService } from '@core/services/tell-a-friend.service';
import { ShareInboxService } from '@core/platform/share-inbox';
import {
  Comment,
  DirectoryPerson,
  FeedItem,
  LinkPreview,
  PostReportCategory,
  ReactionType,
  TrendingTag,
} from '@core/models/network.models';

/** backend app/modules/network/official.py OFFICIAL_AUTHOR_ID */
export const OFFICIAL_AUTHOR_ID = '5e1d0f00-7a1d-4e5a-9c0b-000000000001';

@Component({
  selector: 'app-feed',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, DatePipe, RouterLink, MatIconModule, MatButtonModule, PostComposerComponent],
  templateUrl: './feed.component.html',
  styleUrl: './feed.component.scss',
})
export class FeedComponent implements OnInit {
  private readonly net = inject(NetworkService);
  private readonly notify = inject(NotificationService);
  protected readonly auth = inject(AuthService);
  private readonly tellAFriend = inject(TellAFriendService);

  protected readonly posts = signal<FeedItem[]>([]);
  protected readonly loading = signal(true);
  protected readonly draft = signal('');
  /** What the rich composer holds: HTML, its plain text and uploaded photo ids. */
  protected readonly composed = signal<ComposerValue>({ html: '', text: '', imageIds: [], uploading: false });
  private readonly composer = viewChild(PostComposerComponent);
  protected readonly canPost = computed(() => {
    const c = this.composed();
    return !this.posting() && !c.uploading && (!!c.text.trim() || c.imageIds.length > 0);
  });
  protected readonly posting = signal(false);
  protected readonly view = signal<'all' | 'saved' | 'mentions'>('all');
  protected readonly trending = signal<TrendingTag[]>([]);

  // Phones (3 Nov 2026): the composer is a one-line prompt until tapped, and long posts are clamped.
  protected readonly compact = signal(false);
  protected readonly composerOpen = signal(false);
  /** The sheet lives inside the content pane, below the shell's bars; hide them while it is open (18 Dec 2026). */
  private readonly sheetOpen = computed(() => this.compact() && this.composerOpen() && this.view() === 'all');
  private readonly sheetClass = effect(() => document.body.classList.toggle('vs-sheet-open', this.sheetOpen()));
  private readonly clearSheetClass = inject(DestroyRef).onDestroy(() => document.body.classList.remove('vs-sheet-open'));
  /** Something shared from another app (share-inbox.ts) opens a new post with it, once. */
  private readonly inbox = inject(ShareInboxService);
  private readonly takeShared = effect(() => {
    if (!this.inbox.waiting()) return;
    const item = this.inbox.take();
    if (!item) return;
    this.view.set('all');
    this.openComposer(true);
    setTimeout(() => {
      const c = this.composer();
      if (item.text) c?.setText(item.text);
      if (item.files.length) c?.addFiles(item.files);
    }, 120);
  });
  protected readonly expanded = signal<Set<string>>(new Set());

  constructor() {
    inject(BreakpointObserver).observe('(max-width: 767px)').pipe(takeUntilDestroyed())
      .subscribe(({ matches }) => this.compact.set(matches));
    // The dashboard's first-week card (20 Dec 2026): "Say hello" opens a new post with a short
    // introduction already written, for the member to change or post as it is.
    // `?compose=new` is the Post tab on phones; `?compose=<idea>` starts from one of the post ideas (30 Dec 2026).
    // A subscription, not the snapshot: Post is pressed while the feed is already on screen.
    const route = inject(ActivatedRoute);
    const router = inject(Router);
    route.queryParamMap.pipe(takeUntilDestroyed()).subscribe((q) => {
      const ask = q.get('compose');
      if (!ask) return;
      setTimeout(() => {
        this.view.set('all');
        this.startPost(ask);
        void router.navigate([], { queryParams: { compose: null }, queryParamsHandling: 'merge', replaceUrl: true });
      });
    });
  }

  /** Ideas for a first line (30 Dec 2026): most members read and never post, often for want of an opening. */
  protected readonly ideas = POST_IDEAS;
  protected startPost(key: string): void {
    this.openComposer(true);
    const text = key === 'hello' ? helloDraft(this.auth.user()?.full_name) : POST_IDEAS.find((i) => i.key === key)?.draft ?? '';
    if (text) setTimeout(() => this.composer()?.setText(text), 120);
  }

  protected openComposer(scrollToTop = false): void {
    this.composerOpen.set(true);
    if (scrollToTop && typeof window !== 'undefined') window.scrollTo({ top: 0, behavior: 'smooth' });
    setTimeout(() => this.composer()?.focus(), 50);
  }

  /** Photo / Camera doors on phones: the pictures chosen go straight into a new post (18 Dec 2026). */
  protected quickPhotos(input: HTMLInputElement): void {
    const files = Array.from(input.files ?? []);
    input.value = '';
    if (!files.length) return;
    this.openComposer();
    setTimeout(() => this.composer()?.addFiles(files), 80);
  }

  /** A long post shows its first lines with "See more" until opened. */
  protected clamped(post: FeedItem): boolean {
    return !this.expanded().has(post.id) && (post.content?.length ?? 0) > 420;
  }

  protected expand(post: FeedItem): void {
    this.expanded.update((s) => new Set(s).add(post.id));
  }

  // Link preview (LinkedIn/Facebook-style unfurl) for a URL in the draft.
  protected readonly linkPreview = signal<LinkPreview | null>(null);
  protected readonly previewLoading = signal(false);
  private previewTimer?: ReturnType<typeof setTimeout>;
  private lastPreviewUrl: string | null = null;
  private readonly dismissedUrls = new Set<string>();

  // Compose-time "tag people" picker.
  protected readonly showTagPicker = signal(false);
  protected readonly directory = signal<DirectoryPerson[]>([]);
  protected readonly taggedIds = signal<Set<string>>(new Set());
  protected readonly taggedPeople = computed(() =>
    this.directory().filter((p) => this.taggedIds().has(p.user_id)),
  );

  // Per-post UI state.
  protected readonly openComments = signal<Record<string, Comment[] | undefined>>({});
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

  protected readonly myInitials = computed(() => {
    const n = this.auth.user()?.full_name ?? '';
    return n.split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase() || 'U';
  });

  async ngOnInit(): Promise<void> {
    await Promise.all([this.load(), this.loadTrending()]);
  }

  private async loadTrending(): Promise<void> {
    try {
      this.trending.set(await firstValueFrom(this.net.trending()));
    } catch {
      /* handled */
    }
  }

  private async load(): Promise<void> {
    this.loading.set(true);
    try {
      const source =
        this.view() === 'saved'
          ? this.net.bookmarks()
          : this.view() === 'mentions'
            ? this.net.mentions()
            : this.net.feed();
      this.posts.set(await firstValueFrom(source));
    } catch {
      /* handled by interceptor */
    } finally {
      this.loading.set(false);
    }
  }

  protected async switchView(view: 'all' | 'saved' | 'mentions'): Promise<void> {
    if (this.view() === view) return;
    this.view.set(view);
    await this.load();
  }

  // ── Tag people ─────────────────────────────────────────────────
  protected async toggleTagPicker(): Promise<void> {
    const next = !this.showTagPicker();
    this.showTagPicker.set(next);
    if (next && this.directory().length === 0) {
      try {
        this.directory.set(await firstValueFrom(this.net.directory()));
      } catch {
        /* handled */
      }
    }
  }

  protected toggleTag(person: DirectoryPerson): void {
    this.taggedIds.update((set) => {
      const next = new Set(set);
      if (next.has(person.user_id)) next.delete(person.user_id);
      else next.add(person.user_id);
      return next;
    });
  }

  protected isTagged(userId: string): boolean {
    return this.taggedIds().has(userId);
  }

  protected async toggleBookmark(post: FeedItem): Promise<void> {
    const saved = post.bookmarked;
    this.patch(post.id, { bookmarked: !saved });
    try {
      await firstValueFrom(saved ? this.net.unbookmark(post.id) : this.net.bookmark(post.id));
      // In the Saved view, un-saving removes the card.
      if (saved && this.view() === 'saved') {
        this.posts.update((list) => list.filter((p) => p.id !== post.id));
      }
    } catch {
      this.patch(post.id, { bookmarked: saved });
    }
  }

  /** Posts by the official VidhiSangh account (Section of the day, judgments, news). */
  protected isOfficial(post: { author_id: string }): boolean {
    return post.author_id === OFFICIAL_AUTHOR_ID;
  }

  /** Share to any app through the phone's share sheet (20 Dec 2026; WhatsApp-only before): the post's public
   *  link when it has one (Section of the day, judgments, news); otherwise an excerpt and an invitation to
   *  join, since posts themselves need sign-in. */
  protected sendOut(post: FeedItem): Promise<void> {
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

  /** Draft input handler: updates the draft and debounces a link-preview fetch. */
  protected onDraftInput(value: string): void {
    this.draft.set(value);
    clearTimeout(this.previewTimer);
    const url = this.firstUrl(value);
    if (!url) {
      // No URL left in the text → drop any preview.
      this.linkPreview.set(null);
      this.previewLoading.set(false);
      this.lastPreviewUrl = null;
      return;
    }
    if (url === this.lastPreviewUrl || this.dismissedUrls.has(url)) return;
    this.previewTimer = setTimeout(() => void this.fetchPreview(url), 600);
  }

  private firstUrl(text: string): string | null {
    const m = text.match(/https?:\/\/[^\s<>"']+/i);
    return m ? m[0].replace(/[),.]+$/, '') : null;
  }

  private async fetchPreview(url: string): Promise<void> {
    this.lastPreviewUrl = url;
    this.previewLoading.set(true);
    this.linkPreview.set(null);
    try {
      const preview = await firstValueFrom(this.net.linkPreview(url));
      // Only apply if the URL is still present in the draft.
      if (this.draft().includes(url)) this.linkPreview.set(preview);
    } catch {
      this.linkPreview.set(null); // 404 / blocked / not reachable → no card
    } finally {
      this.previewLoading.set(false);
    }
  }

  /** Hide a preview image that fails to load (missing/slow OG image). */
  protected onPreviewImgError(ev: Event): void {
    (ev.target as HTMLElement).style.display = 'none';
  }

  /** Dismiss the preview and remember the URL so it isn't re-fetched. */
  protected removePreview(): void {
    const preview = this.linkPreview();
    if (preview) this.dismissedUrls.add(preview.url);
    this.linkPreview.set(null);
    this.previewLoading.set(false);
  }

  protected onComposed(value: ComposerValue): void {
    this.composed.set(value);
    this.onDraftInput(value.text);
  }

  protected imageUrl(id: string): string { return this.net.postImageUrl(id); }

  /** Full-screen viewer for a post's (or a repost's original) photos. */
  private readonly photoViewer = inject(PhotoViewerService);
  protected openPhotos(post: FeedItem, start: number): void {
    this.photoViewer.open((post.images ?? []).map((i) => this.imageUrl(i.id)), start);
  }
  protected openShared(post: FeedItem, start: number): void {
    this.photoViewer.open((post.shared_images ?? []).map((i) => this.imageUrl(i.id)), start);
  }

  protected async deletePost(post: FeedItem): Promise<void> {
    if (!window.confirm('Delete this post? It is removed from every feed.')) return;
    try {
      await firstValueFrom(this.net.deletePost(post.id));
      this.posts.update(list => list.filter(p => p.id !== post.id));
      this.notify.success('Post deleted.');
    } catch { /* handled */ }
  }

  protected async publish(): Promise<void> {
    const composed = this.composed();
    const content = composed.text.trim();
    if (!this.canPost()) return;
    this.posting.set(true);
    try {
      const hashtags = [...content.matchAll(/#(\w+)/g)].map((m) => m[1]);
      const mention_ids = [...this.taggedIds()];
      const preview = this.linkPreview();
      const created = await firstValueFrom(
        this.net.createPost({
          content,
          content_html: composed.html || null,
          image_ids: composed.imageIds,
          hashtags,
          mention_ids,
          link_url: preview?.url ?? null,
          link_title: preview?.title ?? null,
          link_description: preview?.description ?? null,
          link_image: preview?.image ?? null,
          link_site_name: preview?.site_name ?? null,
        }),
      );
      this.posts.update((list) => [created, ...list]);
      this.composer()?.clear();
      this.draft.set('');
      this.taggedIds.set(new Set());
      this.showTagPicker.set(false);
      this.linkPreview.set(null);
      this.lastPreviewUrl = null;
      this.dismissedUrls.clear();
      // Phones: back to the one-line prompt, with the new post right below it.
      if (this.compact()) this.composerOpen.set(false);
    } catch {
      /* handled */
    } finally {
      this.posting.set(false);
    }
  }

  protected reactionFor(type: ReactionType | null): { emoji: string; label: string } {
    return this.reactions.find((item) => item.type === type) ?? { emoji: '👍', label: 'React' };
  }

  protected async selectReaction(post: FeedItem, reaction: ReactionType): Promise<void> {
    const previous = post.my_reaction;
    const remove = previous === reaction;
    this.reactionPickerPost.set(null);
    // Optimistic update.
    this.patch(post.id, {
      my_reaction: remove ? null : reaction,
      like_count: post.like_count + (remove ? -1 : previous ? 0 : 1),
    });
    try {
      await firstValueFrom(remove ? this.net.unreact(post.id) : this.net.react(post.id, reaction));
    } catch {
      this.patch(post.id, { my_reaction: post.my_reaction, like_count: post.like_count });
    }
  }

  protected openReport(post: FeedItem): void {
    this.reportingPost.set(post.id);
    this.reportCategory = 'spam';
    this.reportReason = '';
  }

  /** Block the author of a post (App Store guideline 1.2); their posts leave the feed at once. */
  protected async blockAuthor(post: FeedItem): Promise<void> {
    if (!confirm(`Block ${post.author_name}? Their posts, comments and messages disappear for you, and they cannot contact you. Unblock later under Settings → Privacy.`)) return;
    try {
      await firstValueFrom(this.net.block(post.author_id));
      this.posts.update((list) => list.filter((p) => p.author_id !== post.author_id));
      this.reportingPost.set(null);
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
      const result = await firstValueFrom(this.net.reportPost(post.id, this.reportCategory, reason));
      this.reportedPosts.update((current) => new Set(current).add(post.id));
      this.reportingPost.set(null);
      this.notify.success(`Report ${result.ticket_number} sent to the Grievance Cell.`);
    } catch {
      /* handled */
    } finally {
      this.submittingReport.set(false);
    }
  }

  protected async share(post: FeedItem): Promise<void> {
    try {
      const repost = await firstValueFrom(this.net.share(post.id));
      // Reflect the incremented share count on the source card.
      const sourceId = post.shared_from_id ?? post.id;
      this.patch(sourceId, { share_count: (this.postById(sourceId)?.share_count ?? 0) + 1 });
      if (this.view() === 'all') this.posts.update((list) => [repost, ...list]);
      this.notify.success('Reposted to your feed.');
    } catch {
      /* handled */
    }
  }

  private postById(id: string): FeedItem | undefined {
    return this.posts().find((p) => p.id === id);
  }

  protected async toggleComments(post: FeedItem): Promise<void> {
    const open = this.openComments();
    if (open[post.id] !== undefined) {
      this.openComments.set({ ...open, [post.id]: undefined });
      return;
    }
    try {
      const comments = await firstValueFrom(this.net.comments(post.id));
      this.openComments.set({ ...this.openComments(), [post.id]: comments });
    } catch {
      /* handled */
    }
  }

  protected setCommentDraft(postId: string, value: string): void {
    this.commentDraft.set({ ...this.commentDraft(), [postId]: value });
  }

  protected async submitComment(post: FeedItem): Promise<void> {
    const body = (this.commentDraft()[post.id] ?? '').trim();
    if (!body) return;
    try {
      const comment = await firstValueFrom(this.net.addComment(post.id, body));
      const current = this.openComments()[post.id] ?? [];
      this.openComments.set({ ...this.openComments(), [post.id]: [...current, comment] });
      this.setCommentDraft(post.id, '');
      this.patch(post.id, { comment_count: post.comment_count + 1 });
    } catch {
      /* handled */
    }
  }

  private patch(postId: string, changes: Partial<FeedItem>): void {
    this.posts.update((list) =>
      list.map((p) => (p.id === postId ? { ...p, ...changes } : p)),
    );
  }
}

/** The first post a new member is offered: short, theirs to change. */
/** Openings a member can start a post from; the text is theirs to change. */
export const POST_IDEAS: ReadonlyArray<{ key: string; label: string; draft: string }> = [
  { key: 'hello', label: 'Introduce yourself', draft: '' },
  { key: 'question', label: 'Ask colleagues', draft: 'A question for colleagues here: ' },
  { key: 'milestone', label: 'Share a milestone', draft: 'Glad to share: ' },
  { key: 'court', label: 'News from your bar', draft: 'From our bar this week: ' },
  { key: 'referral', label: 'Find a colleague elsewhere', draft: 'I am looking for a colleague in (city) for (the work). Please message me, or tag someone you would recommend.' },
];

export function helloDraft(fullName: string | null | undefined): string {
  const name = (fullName ?? '').trim();
  return `Hello everyone${name ? `, I am ${name}` : ''}. I have just joined VidhiSangh and look forward to connecting with colleagues here.`;
}
