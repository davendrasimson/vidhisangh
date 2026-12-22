import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { DatePipe, NgTemplateOutlet } from '@angular/common';
import { RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { firstValueFrom } from 'rxjs';
import { CourseService } from '@core/services/course.service';
import { NotificationService } from '@core/services/notification.service';
import { TellAFriendService } from '@core/services/tell-a-friend.service';
import { publicOrigin } from '@core/platform/platform';
import { ACT_SHORT, Course, CourseLeaderboard, CourseLessonSummary } from '@core/models/course.models';
import { linkedInCertificationUrl, nextDay, opensOn } from './course-utils';

/**
 * New Criminal Laws in 30 Days (22 Dec 2026): enrol, one section a day, a certificate at the end.
 * Backend: app/modules/course. Until the launch only superusers can enrol (a preview).
 */
@Component({
  selector: 'app-course',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DatePipe, NgTemplateOutlet, RouterLink, MatButtonModule, MatIconModule],
  template: `
<div class="mx-auto w-full max-w-2xl">
  <header class="mb-3 px-1">
    <p class="text-xs font-semibold uppercase tracking-wide text-brand">Free course · BNS, BNSS, BSA</p>
    <h1 class="text-xl font-semibold text-content leading-tight">New Criminal Laws in 30 Days</h1>
    <p class="text-sm text-content-muted mt-1">One important section a day: what it says, what changed from the old law, the Supreme Court judgments on it, and three questions. Finish with a certificate.</p>
  </header>

  @if (loading() && !course()) {
    <p class="text-content-muted text-center py-10">Loading…</p>
  } @else if (course(); as c) {
    @if (!c.open && c.can_enrol) {
      <p class="mb-3 text-sm rounded-card border border-warning/40 bg-warning/10 px-3 py-2 text-content">Preview: enrolment is closed to members until the launch. You can take the course now as a reviewer.</p>
    }
    @if (!c.enrolled) {
      <section class="rounded-card bg-surface-raised border border-line shadow-card p-4">
        <ul class="text-sm text-content grid gap-2">
          <li class="flex gap-2"><mat-icon class="material-icons-outlined text-brand shrink-0">today</mat-icon>Day 1 opens today and one more each day. Missed a day? Catch up whenever you like.</li>
          <li class="flex gap-2"><mat-icon class="material-icons-outlined text-brand shrink-0">quiz</mat-icon>Three questions a day, one try each. {{ c.pass_mark }} of {{ c.questions }} right earns the certificate.</li>
          <li class="flex gap-2"><mat-icon class="material-icons-outlined text-brand shrink-0">workspace_premium</mat-icon>A VidhiSangh certificate with your name and a link anyone can use to check it.</li>
        </ul>
        <div class="mt-4 flex items-center gap-3 flex-wrap">
          @if (c.can_enrol) {
            <button mat-flat-button color="primary" (click)="enrol()" [disabled]="busy()">Start the course</button>
          } @else {
            <p class="text-sm font-semibold text-content">Enrolment opens soon. We will tell you on VidhiSangh Daily.</p>
          }
          @if (c.enrolments > 0) { <span class="text-xs text-content-muted">{{ c.enrolments }} enrolled</span> }
        </div>
      </section>
    } @else {
      <section class="rounded-card bg-surface-raised border border-line shadow-card p-4">
        <div class="flex items-baseline justify-between gap-2">
          <h2 class="font-semibold text-content">{{ doneDays() }} of {{ c.days }} days done</h2>
          <span class="text-sm text-content-muted">{{ c.right }} of {{ c.answered }} right</span>
        </div>
        <div class="h-2 rounded-full bg-surface-sunken mt-2 overflow-hidden" role="progressbar" [attr.aria-valuenow]="doneDays()" aria-valuemin="0" [attr.aria-valuemax]="c.days">
          <div class="h-full bg-brand" [style.width.%]="100 * doneDays() / c.days"></div>
        </div>
        @if (next(); as n) {
          <a class="mt-3 flex items-center gap-2 rounded-card bg-brand text-white px-4 py-2.5 text-sm font-semibold hover:opacity-90" [routerLink]="['/app/course/day', n.day]">
            <span class="flex-1 min-w-0">Day {{ n.day }}: {{ n.title }}</span><mat-icon class="material-icons-outlined shrink-0">arrow_forward</mat-icon></a>
        } @else if (!c.completed) {
          <p class="text-sm text-content-muted mt-3">All done for today. Day {{ (c.today ?? 0) + 1 }} opens tomorrow.</p>
        }
        @if (c.completed) {
          @if (c.certificate; as cert) {
            <div class="mt-4 rounded-card border border-line p-3 bg-surface">
              <p class="text-xs font-semibold uppercase tracking-wide text-brand">Your certificate</p>
              <p class="font-semibold text-content mt-1">{{ cert.name }}</p>
              <p class="text-sm text-content-muted">Issued {{ cert.issued_at | date: 'dd/MM/yyyy' }} · {{ cert.code }}</p>
              <div class="flex flex-wrap gap-2 mt-3">
                <button mat-flat-button color="primary" (click)="shareCertificate()"><mat-icon class="material-icons-outlined">share</mat-icon>Share</button>
                <a mat-stroked-button [href]="linkedIn()" target="_blank" rel="noopener">Add to LinkedIn</a>
                <a mat-button [href]="origin + cert.url" target="_blank" rel="noopener">View</a>
              </div>
            </div>
          } @else if (c.passed) {
            <p class="text-sm text-content mt-3">You finished with {{ c.right }} of {{ c.questions }} right. Your certificate will carry the name on your account.</p>
            <button mat-flat-button color="primary" class="mt-2" (click)="claim()" [disabled]="busy()">Get my certificate</button>
          } @else {
            <p class="text-sm text-content mt-3">You finished with {{ c.right }} of {{ c.questions }} right. The certificate needs {{ c.pass_mark }}. Start again from day 1: your new answers count afresh.</p>
            <button mat-stroked-button class="mt-2" (click)="restart()" [disabled]="busy()">Start again</button>
          }
        }
      </section>
    }

    <section class="rounded-card bg-surface-raised border border-line shadow-card mt-3" aria-label="The 30 days">
      <ol class="divide-y divide-line">
        @for (l of c.lessons; track l.day) {
          <li>
            @if (l.unlocked) {
              <a class="flex items-center gap-3 px-4 py-3 hover:bg-surface-sunken" [routerLink]="['/app/course/day', l.day]">
                <ng-container [ngTemplateOutlet]="row" [ngTemplateOutletContext]="{ l }" />
              </a>
            } @else {
              <div class="flex items-center gap-3 px-4 py-3 opacity-70">
                <ng-container [ngTemplateOutlet]="row" [ngTemplateOutletContext]="{ l }" />
              </div>
            }
          </li>
        }
      </ol>
    </section>
    <ng-template #row let-l="l">
      <span class="w-8 h-8 rounded-full grid place-items-center text-xs font-semibold shrink-0"
            [class.bg-success]="l.done" [class.text-white]="l.done" [class.bg-surface-sunken]="!l.done">{{ l.day }}</span>
      <span class="flex-1 min-w-0">
        <span class="block text-sm font-medium text-content truncate">{{ l.title }}</span>
        <span class="block text-xs text-content-muted">{{ short(l.act) }} {{ l.section }}@if (l.done) { · {{ l.right }} of 3 right }@if (!l.unlocked && c.enrolled) { · opens {{ opens(l) | date: 'dd/MM/yyyy' }} }</span>
      </span>
      @if (l.done) { <mat-icon class="material-icons-outlined text-success">check_circle</mat-icon> }
      @else if (!l.unlocked) { <mat-icon class="material-icons-outlined text-content-muted">lock</mat-icon> }
      @else { <mat-icon class="material-icons-outlined text-brand">chevron_right</mat-icon> }
    </ng-template>

    @if (board(); as b) {
      @if (b.court || b.courts.length) {
        <section class="rounded-card bg-surface-raised border border-line shadow-card p-4 mt-3" aria-label="Leaderboard">
          @if (b.court) {
            <h2 class="font-semibold text-content">{{ b.court }}</h2>
            <ol class="mt-2 grid gap-1">
              @for (m of b.members; track m.rank) {
                <li class="flex items-center gap-3 text-sm" [class.font-semibold]="m.me">
                  <span class="w-6 text-content-muted text-right">{{ m.rank }}</span>
                  <span class="flex-1 min-w-0 truncate">{{ m.name }}</span>
                  <span class="text-content-muted">{{ m.days_done }} days · {{ m.right }} right</span>
                </li>
              }
            </ol>
          } @else {
            <p class="text-sm text-content-muted">Add your court to your profile to see your colleagues here.</p>
          }
          @if (b.courts.length) {
            <h3 class="text-xs font-semibold uppercase tracking-wide text-content-muted mt-4">Courts taking part</h3>
            <ul class="mt-1 grid gap-1">
              @for (ct of b.courts; track ct.name) {
                <li class="flex justify-between text-sm"><span>{{ ct.name }}</span><span class="text-content-muted">{{ ct.enrolled }}</span></li>
              }
            </ul>
          }
        </section>
      }
    }
  }
</div>
`,
})
export class CourseComponent implements OnInit {
  private readonly api = inject(CourseService);
  private readonly notify = inject(NotificationService);
  private readonly tellAFriend = inject(TellAFriendService);
  protected readonly origin = publicOrigin();

  protected readonly course = signal<Course | null>(null);
  protected readonly board = signal<CourseLeaderboard | null>(null);
  protected readonly loading = signal(true);
  protected readonly busy = signal(false);

  protected readonly doneDays = computed(() => (this.course()?.lessons ?? []).filter((l) => l.done).length);
  protected readonly next = computed(() => { const c = this.course(); return c ? nextDay(c) : null; });
  protected readonly linkedIn = computed(() => {
    const c = this.course();
    return c?.certificate ? linkedInCertificationUrl(c.title, c.certificate, this.origin) : '';
  });

  ngOnInit(): void { void this.load(); }

  private async load(): Promise<void> {
    this.loading.set(true);
    try {
      const c = await firstValueFrom(this.api.get());
      this.course.set(c);
      if (c.enrolled) this.board.set(await firstValueFrom(this.api.leaderboard()).catch(() => null));
    } catch {
      this.notify.error('The course could not be loaded. Please try again.');
    } finally {
      this.loading.set(false);
    }
  }

  protected short(act: string): string { return ACT_SHORT[act] ?? act.toUpperCase(); }
  protected opens(l: CourseLessonSummary): Date | null { return opensOn(this.course()?.started_on ?? null, l.day); }

  private async run(action: () => Promise<Course | unknown>, failure: string): Promise<void> {
    this.busy.set(true);
    try {
      await action();
      await this.load();
    } catch (e: unknown) {
      const detail = (e as { error?: { detail?: string } })?.error?.detail;
      this.notify.error(typeof detail === 'string' ? detail : failure);
    } finally {
      this.busy.set(false);
    }
  }

  protected enrol(): Promise<void> { return this.run(() => firstValueFrom(this.api.enrol()), 'Could not enrol. Please try again.'); }
  protected restart(): Promise<void> { return this.run(() => firstValueFrom(this.api.restart()), 'Could not start again. Please try again.'); }
  protected claim(): Promise<void> { return this.run(() => firstValueFrom(this.api.certificate()), 'The certificate could not be issued.'); }

  protected shareCertificate(): Promise<void> {
    const c = this.course();
    if (!c?.certificate) return Promise.resolve();
    return this.tellAFriend.shareLink(`${c.certificate.name}: ${c.title}`,
      `I completed ${c.title} on VidhiSangh, a free course on the BNS, BNSS and BSA.`, `${this.origin}${c.certificate.url}`);
  }
}
