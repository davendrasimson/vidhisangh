import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { MatIconModule } from '@angular/material/icon';
import { FeedComponent } from '@features/network/feed.component';
import { DashboardComponent } from '@features/dashboard/dashboard.component';
import { NetworkTabComponent } from './network-tab.component';
import { FirstWeekComponent } from './first-week.component';
import { ShareInboxService, sharedText } from '@core/platform/share-inbox';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { PRACTICE_TOOLS } from '@core/product/network-only';

export type HomeTab = 'for-you' | 'network' | 'desk';
const ALL_TABS: ReadonlyArray<{ key: HomeTab; label: string }> = [
  { key: 'for-you', label: 'For you' },
  { key: 'network', label: 'Network' },
  { key: 'desk', label: 'My desk' },
];
// My desk (hearings today, matters, practice overview) stays with the practice tools (owner, 30 Dec 2026).
const TABS = PRACTICE_TOOLS ? ALL_TABS : ALL_TABS.filter((t) => t.key !== 'desk');
const STORAGE_KEY = 'vs-home-tab';

/**
 * Home (17 Dec 2026, the owner's ask: "like LinkedIn, For you and Network"). The feed is the
 * front door; the Network tab answers requests and suggests colleagues; My desk is the former
 * dashboard (Daily brief, hearings, search, news, practice overview). The tab is remembered and
 * can be deep-linked (`?tab=network`, used by the connection emails).
 */
@Component({
  selector: 'app-home',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [MatIconModule, FeedComponent, NetworkTabComponent, DashboardComponent, FirstWeekComponent],
  template: `
    <nav class="vs-home-tabs" role="tablist" aria-label="Home">
      @for (t of tabs; track t.key) {
        <button type="button" role="tab" class="vs-home-tab" [class.vs-home-tab--on]="tab() === t.key"
                [attr.aria-selected]="tab() === t.key" (click)="select(t.key)">
          {{ t.label }}
          @if (t.key === 'network' && pending() > 0) { <span class="vs-home-tab__badge">{{ pending() }}</span> }
        </button>
      }
    </nav>
    @switch (tab()) {
      @case ('network') { <vs-network-tab (pending)="pending.set($event)" /> }
      @case ('desk') { @defer { <app-dashboard /> } }
      @default { <app-feed><vs-first-week /></app-feed> }
    }
  `,
  styles: [`
    .vs-home-tabs { display: flex; gap: 0; margin: -0.5rem 0 0.75rem; border-bottom: 1px solid rgb(var(--vs-line)); position: sticky; top: 0; z-index: 5; background: rgb(var(--vs-surface)); }
    @media (max-width: 767px) { .vs-home-tabs { margin: -0.75rem -0.75rem 0.5rem; } }   /* phones: edge to edge, flush under the top bar */
    .vs-home-tab { flex: 1; padding: 0.75rem 0.5rem; font-weight: 600; color: rgb(var(--vs-content-muted)); border-bottom: 2px solid transparent; display: inline-flex; justify-content: center; align-items: center; gap: 0.4rem; }
    .vs-home-tab--on { color: rgb(var(--vs-content)); border-bottom-color: rgb(var(--vs-content)); }
    .vs-home-tab__badge { min-width: 1.25rem; height: 1.25rem; padding: 0 0.35rem; border-radius: 999px; background: rgb(var(--vs-danger)); color: #fff; font-size: 0.7rem; display: inline-flex; align-items: center; justify-content: center; }
  `],
})
export class HomeComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly inbox = inject(ShareInboxService);
  protected readonly tabs = TABS;
  protected readonly tab = signal<HomeTab>('for-you');
  protected readonly pending = signal(0);

  constructor() {
    // "Post" in the phone tab bar (`?compose=new`) and the post ideas: the composer lives on For you.
    this.route.queryParamMap.pipe(takeUntilDestroyed()).subscribe((q) => { if (q.has('compose')) this.tab.set('for-you'); });
  }

  ngOnInit(): void {
    // The installed web app's share target (manifest.webmanifest): text and links shared from another app.
    const q = this.route.snapshot.queryParamMap;
    if (q.has('share_text') || q.has('share_url') || q.has('share_title')) {
      this.inbox.put({ text: sharedText(q.get('share_title'), q.get('share_text'), q.get('share_url')), files: [] });
      this.tab.set('for-you');
      void this.router.navigate([], { relativeTo: this.route, queryParams: { share_title: null, share_text: null, share_url: null, tab: null }, queryParamsHandling: 'merge', replaceUrl: true });
      return;
    }
    const asked = this.route.snapshot.queryParamMap.get('tab');
    const remembered = typeof localStorage !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null;
    const wanted = (asked ?? remembered) as HomeTab | null;
    if (wanted && TABS.some((t) => t.key === wanted)) this.tab.set(wanted);
  }

  protected select(tab: HomeTab): void {
    this.tab.set(tab);
    try { localStorage.setItem(STORAGE_KEY, tab); } catch { /* private mode */ }
    void this.router.navigate([], { relativeTo: this.route, queryParams: { tab: tab === 'for-you' ? null : tab }, queryParamsHandling: 'merge', replaceUrl: true });
  }
}
