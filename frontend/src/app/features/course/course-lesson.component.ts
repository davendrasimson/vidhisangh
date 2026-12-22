import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { firstValueFrom } from 'rxjs';
import { CourseService } from '@core/services/course.service';
import { NotificationService } from '@core/services/notification.service';
import { publicOrigin } from '@core/platform/platform';
import { ACT_SHORT, Lesson } from '@core/models/course.models';

/** One day of New Criminal Laws in 30 Days: the lesson, then its three questions (one try each). */
@Component({
  selector: 'app-course-lesson',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DatePipe, RouterLink, MatButtonModule, MatIconModule],
  template: `
<div class="mx-auto w-full max-w-2xl">
  <nav class="mb-2 px-1"><a routerLink="/app/course" class="text-sm text-brand">← New Criminal Laws in 30 Days</a></nav>
  @if (loading() && !lesson()) {
    <p class="text-content-muted text-center py-10">Loading…</p>
  } @else if (missing()) {
    <section class="rounded-card bg-surface-raised border border-line shadow-card p-4">
      <p class="text-content">This day is not open yet. One day opens each day after you start.</p>
      <a mat-stroked-button routerLink="/app/course" class="mt-3">Back to the course</a>
    </section>
  } @else if (lesson(); as l) {
    <article class="rounded-card bg-surface-raised border border-line shadow-card p-4">
      <p class="text-xs font-semibold uppercase tracking-wide text-brand">Day {{ l.day }} of {{ l.days }} · {{ short(l.act) }} {{ l.section }}@if (oldText(); as o) { · was {{ o }} }</p>
      <h1 class="text-lg font-semibold text-content mt-1 leading-snug">{{ l.title }}</h1>

      <h2 class="text-sm font-semibold text-content mt-4">What it says</h2>
      <p class="text-sm text-content mt-1 leading-relaxed">{{ l.what_it_says }}</p>

      <h2 class="text-sm font-semibold text-content mt-4">What changed</h2>
      <ul class="mt-1 grid gap-1.5 list-disc pl-5 text-sm text-content leading-relaxed">
        @for (c of l.what_changed; track $index) { <li>{{ c }}</li> }
      </ul>

      <p class="mt-4 rounded-card bg-brand/10 border border-brand/30 px-3 py-2 text-sm text-content"><strong>Remember:</strong> {{ l.remember }}</p>

      @if (l.judgments.length) {
        <h2 class="text-sm font-semibold text-content mt-4">Supreme Court judgments</h2>
        <ul class="mt-1 grid gap-2">
          @for (j of l.judgments; track j.id) {
            <li class="text-sm">
              <a [routerLink]="['/app/research', j.id]" class="font-medium text-brand">{{ j.title }}</a>
              <span class="text-content-muted">@if (j.date) { · {{ j.date | date: 'dd/MM/yyyy' }} }@if (j.under) { · decided under {{ j.under }} }</span>
              @if (j.summary) { <p class="text-content-muted mt-0.5">{{ j.summary }}</p> }
            </li>
          }
        </ul>
      }
      <a [href]="origin + l.link" target="_blank" rel="noopener" class="inline-block mt-4 text-sm text-brand">Read the full text of {{ short(l.act) }} {{ l.section }} →</a>
    </article>

    <section class="rounded-card bg-surface-raised border border-line shadow-card p-4 mt-3" aria-label="Today's questions">
      <h2 class="font-semibold text-content">Three questions · one try each</h2>
      @for (q of l.questions; track q.index) {
        <div class="mt-4">
          <p class="text-sm font-medium text-content">{{ q.index + 1 }}. {{ q.question }}</p>
          <div class="grid gap-2 mt-2">
            @for (opt of q.options; track $index; let i = $index) {
              <button type="button" class="vs-quiz-opt" [class.vs-quiz-opt--right]="q.answer !== null && i === q.answer"
                      [class.vs-quiz-opt--wrong]="q.chosen === i && q.answer !== null && i !== q.answer"
                      [disabled]="q.chosen !== null || busy()" (click)="answer(q.index, i)">
                <span class="vs-quiz-opt__key">{{ 'ABCD'[i] }}</span>
                <span class="flex-1 min-w-0">{{ opt }}</span>
                @if (q.answer !== null && i === q.answer) { <mat-icon class="material-icons-outlined text-success">check_circle</mat-icon> }
                @if (q.chosen === i && q.answer !== null && i !== q.answer) { <mat-icon class="material-icons-outlined text-danger">cancel</mat-icon> }
              </button>
            }
          </div>
          @if (q.explanation) { <p class="text-sm text-content-muted mt-2">{{ q.explanation }}</p> }
        </div>
      }
      @if (allAnswered()) {
        <div class="mt-4 flex flex-wrap items-center gap-3">
          <p class="text-sm font-semibold text-content">{{ rightCount() }} of {{ l.questions.length }} right.</p>
          @if (l.day < l.days) {
            <a mat-flat-button color="primary" [routerLink]="['/app/course/day', l.day + 1]">Day {{ l.day + 1 }}</a>
          }
          <a mat-stroked-button routerLink="/app/course">The course</a>
        </div>
      }
    </section>
  }
</div>
`,
})
export class CourseLessonComponent implements OnInit {
  private readonly api = inject(CourseService);
  private readonly notify = inject(NotificationService);
  private readonly route = inject(ActivatedRoute);
  protected readonly origin = publicOrigin();

  protected readonly lesson = signal<Lesson | null>(null);
  protected readonly loading = signal(true);
  protected readonly missing = signal(false);
  protected readonly busy = signal(false);

  protected readonly allAnswered = computed(() => (this.lesson()?.questions ?? []).every((q) => q.chosen !== null));
  protected readonly rightCount = computed(() => (this.lesson()?.questions ?? []).filter((q) => q.correct).length);
  protected readonly oldText = computed(() => (this.lesson()?.old ?? []).map((o) => `${this.short(o.act)} ${o.section}`).join(', '));

  ngOnInit(): void {
    this.route.paramMap.subscribe((p) => void this.load(Number(p.get('day'))));
  }

  private async load(day: number): Promise<void> {
    this.loading.set(true);
    this.missing.set(false);
    try {
      this.lesson.set(await firstValueFrom(this.api.lesson(day)));
    } catch (e: unknown) {
      const status = (e as { status?: number })?.status;
      if (status === 404 || status === 409) this.missing.set(true);
      else this.notify.error('The lesson could not be loaded. Please try again.');
      this.lesson.set(null);
    } finally {
      this.loading.set(false);
    }
  }

  protected short(act: string): string { return ACT_SHORT[act] ?? act.toUpperCase(); }

  protected async answer(index: number, chosen: number): Promise<void> {
    const l = this.lesson();
    if (!l || this.busy()) return;
    this.busy.set(true);
    try {
      const a = await firstValueFrom(this.api.answer(l.day, index, chosen));
      this.lesson.set({
        ...l,
        questions: l.questions.map((q) => q.index === index
          ? { ...q, chosen: a.chosen, answer: a.answer, correct: a.correct, explanation: a.explanation } : q),
      });
      if (a.completed) this.notify.success('You have finished the course. Open the course page for your certificate.');
    } catch {
      this.notify.error('Your answer could not be saved. Please try again.');
    } finally {
      this.busy.set(false);
    }
  }
}
