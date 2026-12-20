import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { HttpClient } from '@angular/common/http';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { firstValueFrom } from 'rxjs';
import { BriefService } from '@core/services/brief.service';
import { publicOrigin } from '@core/platform/platform';
import { Brief, DailyItemKind } from '@core/models/brief.models';
import { ACTS, BARE_ACTS_EDITION } from '@features/knowledge/data/acts';
import { ActSection, extractSection } from './daily-section';
import { DailyActionsComponent } from './daily-actions.component';
import { DailyReactionsService } from './daily-reactions.service';
import { publicItemPath, shortExcerpt } from './daily-reactions';

type State = 'loading' | 'ready' | 'error' | 'notfound';

interface ReadItem {
  kind: 'section' | 'judgment' | 'otd';
  label: string;
  title: string;
  summary: string | null;
  section: ActSection | null;
  ai: boolean;
  /** Where the full text lives: the Act reader or the judgment. */
  full: { link: unknown[]; query?: Record<string, string>; text: string };
}

/**
 * The reading view for one Daily item (20 Dec 2026): /app/daily/read?item=section:bnss:365&day=…
 * A section opens as its own text (not the whole Act), at the top, the width of the screen; a judgment
 * opens as its summary with a button to the full judgment. Never blank: loading, error + retry, not found.
 */
@Component({
  selector: 'app-daily-read',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DatePipe, RouterLink, MatButtonModule, MatIconModule, DailyActionsComponent],
  template: `
    <div class="mx-auto w-full max-w-2xl">
      <a [routerLink]="['/app/daily']" [queryParams]="day() ? { day: day() } : {}" class="text-sm text-content-muted inline-flex items-center gap-1 mb-3">
        <mat-icon class="material-icons-outlined text-base">arrow_back</mat-icon> VidhiSangh Daily
      </a>

      @switch (state()) {
        @case ('loading') {
          <section class="rounded-card bg-surface-raised border border-line shadow-card p-4" aria-busy="true" aria-label="Loading">
            <div class="vs-skel w-24 h-3"></div>
            <div class="vs-skel w-3/4 h-5 mt-3"></div>
            @for (w of [100, 96, 92, 98, 70]; track $index) { <div class="vs-skel h-3 mt-3" [style.width.%]="w"></div> }
            <p class="sr-only">Loading…</p>
          </section>
        }
        @case ('error') {
          <section class="rounded-card bg-surface-raised border border-line shadow-card p-6 text-center" role="alert">
            <mat-icon class="material-icons-outlined text-danger !text-4xl !w-10 !h-10">wifi_off</mat-icon>
            <h1 class="font-semibold text-content mt-2">This could not be opened</h1>
            <p class="text-sm text-content-muted mt-1">Check your connection and try again.</p>
            <button mat-flat-button color="primary" class="mt-4" (click)="load()"><mat-icon class="material-icons-outlined">refresh</mat-icon> Try again</button>
          </section>
        }
        @case ('notfound') {
          <section class="rounded-card bg-surface-raised border border-line shadow-card p-6 text-center">
            <mat-icon class="material-icons-outlined text-content-muted !text-4xl !w-10 !h-10">search_off</mat-icon>
            <h1 class="font-semibold text-content mt-2">This item is not available</h1>
            <p class="text-sm text-content-muted mt-1">The link may be old or incomplete.</p>
            <div class="flex flex-wrap justify-center gap-2 mt-4">
              @if (actLink(); as a) { <a mat-stroked-button routerLink="/app/knowledge/reader" [queryParams]="a">Open the Act</a> }
              <a mat-flat-button color="primary" routerLink="/app/daily">Today's Daily</a>
            </div>
          </section>
        }
        @case ('ready') {
          @if (item(); as it) {
            <article class="vs-read rounded-card bg-surface-raised border border-line shadow-card p-4">
              <p class="text-xs font-semibold uppercase tracking-wide text-brand">{{ it.label }}</p>
              <h1 class="vs-read-title">{{ it.title }}</h1>
              @if (day()) { <p class="text-xs text-content-muted mt-1">VidhiSangh Daily · {{ day() | date: 'dd/MM/yyyy' }}</p> }

              @if (it.section; as s) {
                <div class="vs-read-body mt-4">
                  @for (p of s.paragraphs; track $index) { <p>{{ p }}</p> }
                </div>
                @if (it.summary) {
                  <aside class="vs-read-note mt-4"><strong>In short.</strong> {{ it.summary }}</aside>
                }
              } @else if (it.summary) {
                <div class="vs-read-body mt-3"><p>{{ it.summary }}</p></div>
              }
              @if (it.ai) { <p class="text-xs text-content-muted mt-2">AI-generated summary: read the judgment before relying on it.</p> }

              <div class="mt-4 mb-3">
                <a mat-stroked-button [routerLink]="it.full.link" [queryParams]="it.full.query ?? {}" class="vs-btn-compact">
                  <mat-icon class="material-icons-outlined">menu_book</mat-icon> {{ it.full.text }}
                </a>
              </div>
              <vs-daily-actions [item]="key()" [shareTitle]="it.title" [shareText]="shareText()" [shareUrl]="shareUrl()" [copy]="true" />
            </article>
          }
        }
      }
    </div>
  `,
  styles: [`
    .vs-read-title { margin-top: 0.25rem; font-size: 1.2rem; line-height: 1.35; font-weight: 700; color: rgb(var(--vs-content)); overflow-wrap: anywhere; }
    .vs-read-body { font-size: 0.95rem; line-height: 1.65; color: rgb(var(--vs-content)); overflow-wrap: anywhere; }
    .vs-read-body p { margin: 0 0 0.75em; text-align: justify; hyphens: auto; -webkit-hyphens: auto; }
    .vs-read-note { padding: 0.6rem 0.75rem; border-left: 3px solid rgb(var(--vs-brand)); border-radius: 0.4rem; background: rgb(var(--vs-brand) / 0.06); font-size: 0.875rem; line-height: 1.55; color: rgb(var(--vs-content)); }
    .vs-skel { border-radius: 0.35rem; background: linear-gradient(90deg, rgb(var(--vs-surface-sunken)), rgb(var(--vs-line)), rgb(var(--vs-surface-sunken))); background-size: 200% 100%; animation: vs-skel 1.2s linear infinite; }
    @keyframes vs-skel { to { background-position: -200% 0; } }
    @media (max-width: 767px) {
      .vs-read { margin-inline: -0.75rem; border-radius: 0; border-inline: 0; box-shadow: none; }
    }
  `],
})
export class DailyReadComponent {
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly http = inject(HttpClient);
  private readonly briefs = inject(BriefService);
  private readonly reactions = inject(DailyReactionsService);
  private readonly origin = publicOrigin();

  protected readonly key = signal('');
  protected readonly day = signal<string | null>(null);
  protected readonly state = signal<State>('loading');
  protected readonly item = signal<ReadItem | null>(null);
  protected readonly actLink = signal<{ act: string; section: string } | null>(null);

  /** Shared links go to the item's public page, readable without an account (owner, 20 Dec 2026). */
  private readonly publishedActs = signal<string[]>([]);
  protected readonly shareUrl = computed(() => `${this.origin}${publicItemPath(this.key(), this.publishedActs())}`);
  protected readonly shareText = computed(() => {
    const it = this.item();
    if (!it) return '';
    const excerpt = shortExcerpt(it.section?.paragraphs.join(' ') || it.summary, 180);
    return `${it.title}${excerpt ? `\n“${excerpt}”` : ''}\nOn VidhiSangh Daily:`;
  });

  constructor() {
    void import('@features/knowledge/data/correspondence-data').then((m) => this.publishedActs.set(m.PUBLISHED_ACTS)).catch(() => undefined);
    this.route.queryParamMap.pipe(takeUntilDestroyed()).subscribe((q) => {
      this.key.set(q.get('item')?.trim() ?? '');
      const day = q.get('day');
      this.day.set(day && /^\d{4}-\d{2}-\d{2}$/.test(day) ? day : null);
      void this.load();
    });
  }

  protected async load(): Promise<void> {
    const key = this.key();
    const [prefix, ...rest] = key.split(':');
    const ref = rest.join(':');
    this.state.set('loading');
    this.item.set(null);
    this.actLink.set(null);
    this.toTop();
    if (prefix === 'quiz') {
      await this.router.navigate(['/app/daily'], { queryParams: this.day() ? { day: this.day() } : {}, replaceUrl: true });
      return;
    }
    if (!ref || !['section', 'judgment', 'otd'].includes(prefix)) { this.state.set('notfound'); return; }

    // The day's brief gives the card's title and summary and the reactions; an old or odd day still works without it.
    let brief: Brief | null = null;
    try {
      brief = await firstValueFrom(this.briefs.get(this.day()));
    } catch (err) {
      if ((err as { status?: number })?.status === 0 && prefix !== 'section') { this.state.set('error'); return; }
    }
    const kind = (prefix === 'otd' ? 'on_this_day' : prefix) as DailyItemKind;
    const inBrief = brief?.items?.[kind] === key;
    if (inBrief && brief?.reactions?.[kind]) this.reactions.seed({ [key]: brief.reactions[kind] });
    else void this.reactions.load(key);

    try {
      if (prefix === 'section') {
        const [act, section] = [ref.split(':')[0], ref.split(':').slice(1).join(':')];
        const guide = ACTS.find((a) => a.id === act);
        if (!guide || !section) { this.state.set('notfound'); return; }
        this.actLink.set({ act, section });
        const text = await firstValueFrom(this.http.get(`/bare-acts/text/${act}.txt?edition=${BARE_ACTS_EDITION}`, { responseType: 'text' }));
        const found = extractSection(text, section);
        if (!found || !found.paragraphs.length) { this.state.set('notfound'); return; }
        const card = inBrief ? brief!.section : null;
        this.item.set({
          kind: 'section', label: `Section of the day · ${guide.short} s. ${found.number}`,
          title: found.title ? `Section ${found.number}, ${guide.short}: ${found.title}` : (card?.title ?? `Section ${found.number}, ${guide.short}`),
          summary: card?.description ?? null, section: found, ai: false,
          full: { link: ['/app/knowledge/reader'], query: { act, section: found.number }, text: `Read in the full ${guide.short}` },
        });
      } else if (prefix === 'judgment') {
        const card = inBrief ? brief!.judgment : null;
        if (!card) { this.state.set('notfound'); return; }
        this.item.set({
          kind: 'judgment', label: 'Supreme Court · Judgment of the day', title: card.title, summary: card.description,
          section: null, ai: true, full: { link: ['/app/research', card.ref], text: 'Read the full judgment' },
        });
      } else {
        const o = inBrief ? brief!.on_this_day : null;
        if (!o) { this.state.set('notfound'); return; }
        this.item.set({
          kind: 'otd', label: `On this day in ${o.decided.slice(0, 4)}`, title: o.case, summary: o.holding, section: null,
          ai: o.basis === 'ai',
          full: o.judgment_id ? { link: ['/app/research', o.judgment_id], text: 'Read the judgment' } : { link: ['/app/daily'], text: 'Back to Daily' },
        });
      }
      this.state.set('ready');
      this.toTop();
    } catch (err) {
      this.state.set((err as { status?: number })?.status === 404 ? 'notfound' : 'error');
    }
  }

  /** Open at the top: the shell scrolls its content pane, the browser the window. */
  private toTop(): void {
    if (typeof window === 'undefined') return;
    window.scrollTo({ top: 0 });
    document.querySelector('mat-sidenav-content')?.scrollTo({ top: 0 });
    document.querySelector('.vs-main')?.scrollTo({ top: 0 });
  }
}
