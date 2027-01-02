import { ChangeDetectionStrategy, Component, computed, input, model } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';

/** Rows a long list draws at first, and how many each press adds. */
export const SHOW_STEP = 100;

/**
 * Under a long list: "Show 100 more (4,900 not shown)".
 *
 * A list of thousands of rows drawn at once made the page heavy to open and to scroll (5,000 matters were
 * 150,000 elements and seven seconds, 2 Jan 2027). The screen keeps the whole list for its counts and its
 * search, draws `list.slice(0, shown())`, and this button raises `shown`:
 * `<vs-show-more [total]="visible().length" [(shown)]="shown" />`.
 */
@Component({
  selector: 'vs-show-more',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [MatButtonModule],
  template: `
    @if (left() > 0) {
      <div class="mt-4 text-center">
        <button mat-stroked-button type="button" (click)="shown.set(shown() + step())">
          Show {{ next() }} more
        </button>
        <p class="mt-1 text-xs text-content-muted" aria-live="polite">{{ left() }} not shown. Search to find one directly.</p>
      </div>
    }
  `,
})
export class VsShowMoreComponent {
  readonly total = input.required<number>();
  readonly shown = model.required<number>();
  readonly step = input(SHOW_STEP);
  protected readonly left = computed(() => Math.max(0, this.total() - this.shown()));
  protected readonly next = computed(() => Math.min(this.step(), this.left()));
}
