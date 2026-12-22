import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatIconModule } from '@angular/material/icon';
import { firstValueFrom } from 'rxjs';
import { CourseService } from '@core/services/course.service';
import { Course } from '@core/models/course.models';
import { nextDay } from './course-utils';

/** The course on the Daily page: today's lesson for members taking it, an invitation for those who can enrol.
 *  Hidden while enrolment is closed to the member (before the launch), and once the certificate is issued. */
@Component({
  selector: 'app-course-card',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, MatIconModule],
  template: `
@if (view(); as v) {
  <a [routerLink]="v.link" class="flex items-center gap-3 rounded-card bg-surface-raised border border-brand/40 shadow-card p-4 hover:bg-surface-sunken">
    <mat-icon class="material-icons-outlined text-brand shrink-0">school</mat-icon>
    <span class="flex-1 min-w-0">
      <span class="block text-xs font-semibold uppercase tracking-wide text-brand">{{ v.kicker }}</span>
      <span class="block text-sm font-semibold text-content">{{ v.title }}</span>
    </span>
    <mat-icon class="material-icons-outlined text-brand">chevron_right</mat-icon>
  </a>
}
`,
})
export class CourseCardComponent implements OnInit {
  private readonly api = inject(CourseService);
  private readonly course = signal<Course | null>(null);

  protected readonly view = computed(() => {
    const c = this.course();
    if (!c || c.certificate) return null;
    if (!c.enrolled) {
      return c.can_enrol ? { kicker: 'Free course with a certificate', title: 'New Criminal Laws in 30 Days: start today', link: '/app/course' } : null;
    }
    const n = nextDay(c);
    if (n) return { kicker: `Your course · Day ${n.day} of ${c.days}`, title: n.title, link: `/app/course/day/${n.day}` };
    return { kicker: 'New Criminal Laws in 30 Days', title: c.completed ? 'Finished: see your result' : 'Done for today. The next day opens tomorrow.', link: '/app/course' };
  });

  ngOnInit(): void { void firstValueFrom(this.api.get()).then((c) => this.course.set(c)).catch(() => undefined); }
}
