import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { AuthService } from '@core/auth/auth.service';
import { FIRST_WEEK_KEY, firstWeekSteps, readFlag, writeFlag } from '@core/home/first-week';
import { profileSteps } from '@core/home/profile-progress';
import { HomeNetwork } from '@core/models/network.models';
import { NetworkService } from '@core/services/network.service';
import { ProfileService } from '@core/services/profile.service';

/**
 * The first-week card above the feed on Home · For you (20 Dec 2026): members came back to read
 * Daily but never connected or posted. Three steps that tick themselves off; gone once all are
 * done or it is closed. Steps in `core/home/first-week.ts`.
 */
@Component({
  selector: 'vs-first-week',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, MatButtonModule, MatIconModule],
  template: `
<!-- First week (20 Dec 2026): connect and say hello, not just read; goes once done or dismissed -->
@if (firstWeek(); as fw) {
  <section class="block rounded-card bg-surface-raised border border-brand/30 shadow-card p-4 mb-3" aria-labelledby="first-week-title">
    <div class="flex items-start gap-2">
      <h2 id="first-week-title" class="flex-1 text-sm font-semibold text-content">Your first week on VidhiSangh <span class="font-normal text-content-muted">· {{ fw.left }} {{ fw.left === 1 ? 'step' : 'steps' }} left</span></h2>
      <button type="button" class="text-content-muted hover:text-content -mt-1 -mr-1 p-1" aria-label="Hide these steps" (click)="hideFirstWeek()"><mat-icon class="material-icons-outlined !text-[20px]">close</mat-icon></button>
    </div>
    <ol class="mt-2 grid gap-2">
      @for (s of fw.steps; track s.key) {
        <li class="flex items-center gap-3">
          <mat-icon class="material-icons-outlined shrink-0" [class.text-success]="s.done" [class.text-content-muted]="!s.done">{{ s.done ? 'check_circle' : 'radio_button_unchecked' }}</mat-icon>
          <span class="flex-1 min-w-0">
            <span class="block text-sm" [class.text-content]="!s.done" [class.text-content-muted]="s.done" [class.line-through]="s.done">{{ s.label }}</span>
            @if (!s.done) { <span class="block text-xs text-content-muted">{{ s.hint }}@if (s.key === 'connect' && fw.waiting) { {{ fw.waiting }} {{ fw.waiting === 1 ? 'request is' : 'requests are' }} waiting for a reply. }</span> }
          </span>
          @if (!s.done) { <a mat-stroked-button class="shrink-0" [routerLink]="s.route" [queryParams]="s.params ?? null">{{ s.action }}</a> }
        </li>
      }
    </ol>
  </section>
}
  `,
})
export class FirstWeekComponent {
  private readonly auth = inject(AuthService);
  private readonly hidden = signal(readFlag(FIRST_WEEK_KEY));
  private readonly home = signal<HomeNetwork | null>(null);
  private readonly profile = signal<ReturnType<typeof profileSteps> | null>(null);

  protected readonly firstWeek = computed(() => {
    const h = this.home();
    const s = this.profile();
    if (!h || !s || this.hidden()) return null;
    const done = (k: string) => s.find((x) => x.key === k)?.done ?? true;
    const steps = firstWeekSteps({ photo: done('photo'), courts: done('courts'), connections: h.my_connections ?? 0, posts: h.my_posts ?? 0 });
    return steps.every((x) => x.done) ? null : { steps, left: steps.filter((x) => !x.done).length, waiting: h.my_requests_sent ?? 0 };
  });

  constructor() {
    if (this.hidden()) return;
    const network = inject(NetworkService);
    const profiles = inject(ProfileService);
    void firstValueFrom(network.home()).then((h) => this.home.set(h)).catch(() => undefined);
    void firstValueFrom(profiles.myProfile()).then((p) => this.profile.set(profileSteps(p, this.auth.user()?.avatar_url))).catch(() => undefined);
  }

  protected hideFirstWeek(): void {
    writeFlag(FIRST_WEEK_KEY);
    this.hidden.set(true);
  }
}
