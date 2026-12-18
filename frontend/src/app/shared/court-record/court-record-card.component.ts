import { DatePipe, DecimalPipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, Router } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { AuthService } from '@core/auth/auth.service';
import { problemMessage } from '@core/http/problem-message';
import { CounselPage, CounselService } from '@core/services/counsel.service';
import { NotificationService } from '@core/services/notification.service';

/**
 * "Your court record": the counsel pages (vidhisangh.com/advocates/<court>/<name>/) the member has
 * claimed, or a search to find their own name as the court spells it and claim it. Also completes a
 * claim started on a public page (`/app/profile?claim=<id>` after sign-in).
 */
@Component({
  selector: 'vs-court-record-card',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DatePipe, DecimalPipe, FormsModule, MatButtonModule, MatIconModule],
  template: `
    <section class="rounded-card bg-surface-raised border border-line shadow-card p-5 mb-5 grid gap-3">
      <div>
        <h2 class="font-semibold">Your court record</h2>
        <p class="text-sm text-content-muted">
          The courts' published orders name the counsel who appeared. VidhiSangh lists them per advocate and court, as public
          court record. Claim your page and it links here, so colleagues who find it can connect with you.
        </p>
      </div>
      @if (error()) { <p role="alert" class="text-sm text-danger">{{ error() }}</p> }
      @if (notice()) { <p role="status" class="text-sm text-success">{{ notice() }}</p> }

      @for (p of pages(); track p.id) {
        <div class="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line px-3 py-2">
          <div>
            <strong>{{ p.name }}</strong> · {{ p.court_short }}
            <p class="text-sm text-content-muted">{{ p.appearances | number }} published orders and judgments name you as counsel.</p>
          </div>
          <div class="flex gap-2">
            <a mat-stroked-button [href]="p.url" target="_blank" rel="noopener"><mat-icon class="material-icons-outlined">open_in_new</mat-icon> Open</a>
            <a mat-flat-button class="!bg-[#1f9d55] !text-white" [href]="whatsapp(p)" target="_blank" rel="noopener">
              <mat-icon class="material-icons-outlined">share</mat-icon> Share
            </a>
          </div>
        </div>
      }
      @for (p of pending(); track p.id) {
        <div class="rounded-lg border border-warning/50 bg-warning/10 px-3 py-2 text-sm">
          <strong>{{ p.name }}</strong>, {{ p.court_short }}: your claim is waiting for review (the registered name differs from the court's spelling). You will be told either way.
        </div>
      }

      @if (!pages().length) {
        <form class="grid gap-2" (ngSubmit)="search()">
          <label class="text-sm grid gap-1">Your name as the court spells it
            <input class="vs-input" name="q" [(ngModel)]="query" minlength="3" maxlength="80" required placeholder="e.g. K.S. Awasthi" />
          </label>
          <div class="flex flex-wrap gap-2">
            <button mat-flat-button color="primary" type="submit" [disabled]="busy() || query.trim().length < 3">Find my page</button>
          </div>
        </form>
        @if (searched() && !results().length) {
          <p class="text-sm text-content-muted">No page under that spelling yet. Pages exist for the Supreme Court and the Allahabad, Punjab and Haryana, Delhi and Uttarakhand High Courts; try initials or the surname alone.</p>
        }
        @for (r of results(); track r.id) {
          <div class="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line px-3 py-2">
            <div>
              <strong>{{ r.name }}</strong> · {{ r.court_short }}
              <p class="text-sm text-content-muted">{{ r.appearances | number }} orders and judgments@if (r.last_date) {, latest {{ r.last_date | date }}}</p>
            </div>
            <div class="flex gap-2">
              <a mat-stroked-button [href]="r.url" target="_blank" rel="noopener">View</a>
              @if (r.claimed) { <span class="text-sm text-content-muted self-center">Already claimed</span> }
              @else { <button mat-flat-button color="primary" type="button" [disabled]="busy()" (click)="claim(r)">This is me</button> }
            </div>
          </div>
        }
      }
    </section>
  `,
})
export class CourtRecordCardComponent implements OnInit {
  private readonly counsel = inject(CounselService);
  private readonly notify = inject(NotificationService);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly auth = inject(AuthService);

  protected readonly pages = signal<CounselPage[]>([]);
  protected readonly pending = signal<CounselPage[]>([]);
  protected readonly results = signal<CounselPage[]>([]);
  protected readonly searched = signal(false);
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly notice = signal<string | null>(null);
  protected query = '';

  async ngOnInit(): Promise<void> {
    this.query = (this.auth.user()?.full_name ?? '').replace(/^Adv\.?\s+/i, '');
    await this.load();
    // Arrived from a public page's "Already a member? Sign in": finish the claim now.
    const claim = this.route.snapshot.queryParamMap.get('claim');
    if (claim && /^[0-9a-f-]{36}$/i.test(claim)) {
      await this.claimId(claim);
      void this.router.navigate([], { relativeTo: this.route, queryParams: { claim: null }, queryParamsHandling: 'merge', replaceUrl: true });
    }
  }

  private async load(): Promise<void> {
    try {
      const mine = await firstValueFrom(this.counsel.mine());
      this.pages.set(mine.pages);
      this.pending.set(mine.pending);
    } catch { /* the card still offers the search */ }
  }

  protected async search(): Promise<void> {
    if (this.query.trim().length < 3 || this.busy()) return;
    this.busy.set(true);
    this.error.set(null);
    try {
      this.results.set(await firstValueFrom(this.counsel.search(this.query.trim())));
      this.searched.set(true);
    } catch (err) {
      this.error.set(problemMessage(err, 'Could not search right now.'));
    } finally {
      this.busy.set(false);
    }
  }

  protected claim(page: CounselPage): Promise<void> {
    return this.claimId(page.id);
  }

  private async claimId(id: string): Promise<void> {
    this.busy.set(true);
    this.error.set(null);
    try {
      const result = await firstValueFrom(this.counsel.claim(id));
      this.notice.set(result.status === 'approved'
        ? `Done: ${result.page.name} (${result.page.court_short}) is linked to your profile.`
        : `Your claim for ${result.page.name} (${result.page.court_short}) is waiting for review, because the names differ.`);
      this.results.set([]);
      await this.load();
    } catch (err) {
      this.error.set(problemMessage(err, 'Could not claim this page.'));
      this.notify.error?.('Could not claim this page.');
    } finally {
      this.busy.set(false);
    }
  }

  protected whatsapp(p: CounselPage): string {
    return `https://wa.me/?text=${encodeURIComponent(`${p.name}: ${p.appearances} ${p.court_short} orders on record, on VidhiSangh ${p.url}`)}`;
  }
}
