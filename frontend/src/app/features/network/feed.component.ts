import { ChangeDetectionStrategy, Component, DestroyRef, ElementRef, OnInit, computed, effect, inject, signal, viewChild } from '@angular/core';
import { BreakpointObserver } from '@angular/cdk/layout';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { DatePipe, NgTemplateOutlet } from '@angular/common';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { MatIconModule } from '@angular/material/icon';
import { MatButtonModule } from '@angular/material/button';
import { MatMenuModule } from '@angular/material/menu';
import { AuthService } from '@core/auth/auth.service';
import { publicOrigin } from '@core/platform/platform';
import { NetworkService } from '@core/services/network.service';
import { NotificationService } from '@core/services/notification.service';
import { ComposerValue, PostComposerComponent } from './post-composer.component';
import { PhotoViewerService } from '@shared/photo-viewer/photo-viewer.service';
import { TellAFriendService } from '@core/services/tell-a-friend.service';
import { ShareInboxService } from '@core/platform/share-inbox';
import { TextPart, countLabel, extraTags, linkLabel, photoLayout, tagHtml, textParts, timeAgo } from './post-text';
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
  imports: [FormsModule, DatePipe, NgTemplateOutlet, RouterLink, MatIconModule, MatButtonModule, MatMenuModule, PostComposerComponent],
  host: { '(document:pointerdown)': 'closePickerOutside($event)' },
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
  protected readonly view = signal<FeedView>('all');
  protected readonly views = FEED_VIEWS;
  protected readonly viewLabel = computed(() => FEED_VIEWS.find((v) => v.key === this.view())?.label ?? '');
  protected readonly trending = signal<TrendingTag[]>([]);

  // More posts as the member nears the end (31 Dec 2026): the feed used to stop at twenty.
  private page = 1;
  protected readonly done = signal(false);
  protected readonly loadingMore = signal(false);
  private readonly more = viewChild<ElementRef<HTMLElement>>('more');
  private readonly watchMore = effect((onCleanup) => {
    const el = this.more()?.nativeElement;
    if (!el || typeof IntersectionObserver === 'undefined') return;
    const seen = new IntersectionObserver((entries) => { if (entries.some((e) => e.isIntersecting)) void this.loadMore(); }, { rootMargin: '600px 0px' });
    seen.observe(el);
    onCleanup(() => seen.disconnect());
  });

  // Wide screens: a rail beside the posts with colleagues to connect with and the tags in use.
  protected readonly rail = signal(false);
  protected readonly suggested = signal<DirectoryPerson[]>([]);
  protected readonly asked = signal<Set<string>>(new Set());
  private railLoaded = false;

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
    const screen = inject(BreakpointObserver);
    screen.observe('(max-width: 767px)').pipe(takeUntilDestroyed())
      .subscribe(({ matches }) => this.compact.set(matches));
    screen.observe('(min-width: 1180px)').pipe(takeUntilDestroyed()).subscribe(({ matches }) => {
      this.rail.set(matches);
      if (matches && !this.railLoaded) { this.railLoaded = true; void this.loadRail(); }
    });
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

  /** The original inside a repost shows its first lines; the member opens the rest. */
  protected quoteClamped(post: FeedItem): boolean {
    return !this.expanded().has(`q:${post.id}`) && (post.shared_content?.length ?? 0) > 280;
  }

  protected expandQuote(post: FeedItem): void {
    this.expanded.update((s) => new Set(s).add(`q:${post.id}`));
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
    await this.load();
  }

  /** The rail (wide screens only): people the member is not yet connected with, and the tags in use. */
  private async loadRail(): Promise<void> {
    void firstValueFrom(this.net.trending()).then((t) => this.trending.set(t)).catch(() => undefined);
    try {
      const home = await firstValueFrom(this.net.home());
      const seen = new Set<string>();
      this.suggested.set([...home.nearby, ...home.recent].filter((p) => {
        if (p.connection_status || seen.has(p.user_id)) return false;
        seen.add(p.user_id);
        return true;
      }).slice(0, 5));
    } catch { /* handled */ }
  }

  private source(page: number) {
    return this.view() === 'saved' ? this.net.bookmarks(page, PAGE_SIZE)
      : this.view() === 'mentions' ? this.net.mentions(page, PAGE_SIZE)
        : this.net.feed(page, PAGE_SIZE);
  }

  private async load(): Promise<void> {
    this.loading.set(true);
    this.page = 1;
    this.done.set(false);
    const view = this.view();
    try {
      const first = await firstValueFrom(this.source(1));
      if (view !== this.view()) return;   // the member chose another view meanwhile
      this.posts.set(first);
      this.done.set(first.length < PAGE_SIZE);
    } catch {
      /* handled by interceptor */
    } finally {
      if (view === this.view()) this.loading.set(false);   // a later choice of view is still loading
    }
  }

  /** The next page, added below; a post that moved between pages meanwhile is not shown twice. */
  protected async loadMore(): Promise<void> {
    if (this.loading() || this.loadingMore() || this.done()) return;
    this.loadingMore.set(true);
    const view = this.view();
    try {
      const next = await firstValueFrom(this.source(this.page + 1));
      if (view !== this.view()) return;
      this.page += 1;
      const have = new Set(this.posts().map((p) => p.id));
      this.posts.update((list) => [...list, ...next.filter((p) => !have.has(p.id))]);
      this.done.set(next.length < PAGE_SIZE);
    } catch {
      this.done.set(true);   // do not ask again and again on a failing connection
    } finally {
      this.loadingMore.set(false);
      // The marker reports only when it comes into view. If the page added nothing new it never left: ask again.
      setTimeout(() => {
        const el = this.more()?.nativeElement;
        if (el && !this.done() && el.getBoundingClientRect().top < window.innerHeight + 600) void this.loadMore();
      }, 80);
    }
  }

  protected async switchView(view: FeedView): Promise<void> {
    if (this.view() === view) return;
    this.view.set(view);
    this.posts.set([]);
    await this.load();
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
  protected connect(post: FeedItem): Promise<void> {
    return this.sendRequest(post.author_id, post.author_name);
  }
  protected connectPerson(p: DirectoryPerson): Promise<void> {
    return this.sendRequest(p.user_id, p.display_name);
  }
  private async sendRequest(userId: string, name: string): Promise<void> {
    if (this.connecting()) return;
    this.connecting.set(userId);
    try {
      await firstValueFrom(this.net.connect(userId));
      this.asked.update((s) => new Set(s).add(userId));
      this.notify.success(`Request sent to ${name}.`);
    } catch { /* handled */ } finally { this.connecting.set(null); }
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
      // Back to the one-line prompt, with the new post right below it.
      this.composerOpen.set(false);
    } catch {
      /* handled */
    } finally {
      this.posting.set(false);
    }
  }

  protected reactionFor(type: ReactionType | null): { emoji: string; label: string } {
    return this.reactions.find((item) => item.type === type) ?? { emoji: '👍', label: 'Like' };
  }

  // Like is one tap (it took two: open the picker, then choose). Holding the button on a phone, or resting
  // the mouse on it, offers the other reactions.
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
      await firstValueFrom(remove ? this.net.unreact(post.id) : this.net.react(post.id, reaction));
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

  protected readonly repostingPost = signal<string | null>(null);
  protected readonly reposting = signal(false);
  protected repostText = '';
  protected startRepost(post: FeedItem): void {
    this.repostText = '';
    this.repostingPost.set(post.id);
  }

  /** Repost to the member's feed, with a few words of their own when they wrote some. */
  protected async share(post: FeedItem, thoughts = ''): Promise<void> {
    if (this.reposting()) return;
    this.reposting.set(true);
    try {
      const repost = await firstValueFrom(this.net.share(post.id, thoughts.trim()));
      this.repostingPost.set(null);
      // Reflect the incremented share count on the source card.
      const sourceId = post.shared_from_id ?? post.id;
      this.patch(sourceId, { share_count: (this.postById(sourceId)?.share_count ?? 0) + 1 });
      if (this.view() === 'all') this.posts.update((list) => [repost, ...list]);
      this.notify.success('Reposted to your feed.');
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
      const comments = await firstValueFrom(this.net.comments(post.id));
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

  protected async deleteComment(post: FeedItem, comment: Comment): Promise<void> {
    if (!window.confirm('Delete this comment?')) return;
    try {
      await firstValueFrom(this.net.deleteComment(comment.id));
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
      const comment = await firstValueFrom(this.net.addComment(post.id, body));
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

const PAGE_SIZE = 20;

export type FeedView = 'all' | 'saved' | 'mentions';
/** Which posts the column shows; chosen from the "Showing" line above them. */
export const FEED_VIEWS: ReadonlyArray<{ key: FeedView; label: string; icon: string }> = [
  { key: 'all', label: 'All posts', icon: 'dynamic_feed' },
  { key: 'saved', label: 'Saved posts', icon: 'bookmark_border' },
  { key: 'mentions', label: 'Posts that mention you', icon: 'alternate_email' },
];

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
