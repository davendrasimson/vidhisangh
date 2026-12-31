import { ChangeDetectionStrategy, Component, DestroyRef, ElementRef, OnInit, computed, effect, inject, signal, viewChild } from '@angular/core';
import { BreakpointObserver } from '@angular/cdk/layout';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { MatIconModule } from '@angular/material/icon';
import { MatButtonModule } from '@angular/material/button';
import { MatMenuModule } from '@angular/material/menu';
import { AuthService } from '@core/auth/auth.service';
import { NetworkService } from '@core/services/network.service';
import { NotificationService } from '@core/services/notification.service';
import { ComposerValue, PostComposerComponent } from './post-composer.component';
import { ShareInboxService } from '@core/platform/share-inbox';
import { PostCardsComponent } from './post-cards.component';
import { DirectoryPerson, FeedItem, LinkPreview, TrendingTag } from '@core/models/network.models';

export { OFFICIAL_AUTHOR_ID } from './post-cards.component';

@Component({
  selector: 'app-feed',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, MatIconModule, MatButtonModule, MatMenuModule, PostComposerComponent, PostCardsComponent],
  templateUrl: './feed.component.html',
  styleUrl: './feed.component.scss',
})
export class FeedComponent implements OnInit {
  private readonly net = inject(NetworkService);
  private readonly notify = inject(NotificationService);
  protected readonly auth = inject(AuthService);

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

  protected readonly connecting = signal<string | null>(null);
  protected connectPerson(p: DirectoryPerson): Promise<void> {
    return this.sendRequest(p.user_id, p.display_name);
  }
  /** Connect from the rail; the posts' cards send their own requests and share `asked` with it. */
  private async sendRequest(userId: string, name: string): Promise<void> {
    if (this.connecting()) return;
    this.connecting.set(userId);
    try {
      await firstValueFrom(this.net.connect(userId));
      this.asked.update((s) => new Set(s).add(userId));
      this.notify.success(`Request sent to ${name}.`);
    } catch { /* handled */ } finally { this.connecting.set(null); }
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

  /** A repost made from a card goes to the top of the full feed. */
  protected onReposted(repost: FeedItem): void {
    if (this.view() === 'all') this.posts.update((list) => [repost, ...list]);
  }

  /** In the Saved view, un-saving removes the card. */
  protected onUnsaved(post: FeedItem): void {
    if (this.view() === 'saved') this.posts.update((list) => list.filter((p) => p.id !== post.id));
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
