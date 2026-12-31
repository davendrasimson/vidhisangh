import { ChangeDetectionStrategy, Component, ElementRef, effect, input, untracked, viewChild } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { PostPager } from './post-pager';

/**
 * Under a list of posts: asks the pager for the next page as the member nears the end, and shows what the
 * page put inside it once there is nothing more (`<app-more-posts [pager]="pager"><p>…</p></app-more-posts>`).
 */
@Component({
  selector: 'app-more-posts',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [MatIconModule],
  template: `
    @if (!pager().loading() && pager().posts().length) {
      @if (pager().done()) {
        <ng-content />
      } @else {
        <div #more class="vs-more" aria-hidden="true">
          @if (pager().loadingMore()) { <mat-icon class="material-icons-outlined animate-spin">progress_activity</mat-icon> }
        </div>
      }
    }
  `,
  styles: [`
    :host { display: block; }
    .vs-more { display: grid; place-items: center; min-height: 3rem; color: rgb(var(--vs-text-muted)); }
  `],
})
export class MorePostsComponent {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  readonly pager = input.required<PostPager<any>>();
  private readonly more = viewChild<ElementRef<HTMLElement>>('more');

  /** The marker reports when it comes within a screen of view. */
  private readonly watch = effect((onCleanup) => {
    const el = this.more()?.nativeElement;
    if (!el || typeof IntersectionObserver === 'undefined') return;
    const seen = new IntersectionObserver((entries) => {
      if (entries.some((e) => e.isIntersecting)) void this.pager().more();
    }, { rootMargin: '600px 0px' });
    seen.observe(el);
    onCleanup(() => seen.disconnect());
  });

  /** It reports only on coming into view. If a page added nothing new (or little) it never left: ask again. */
  private readonly again = effect((onCleanup) => {
    if (this.pager().loadingMore()) return;
    const timer = setTimeout(() => untracked(() => {
      const el = this.more()?.nativeElement;
      if (el && !this.pager().done() && el.getBoundingClientRect().top < window.innerHeight + 600) void this.pager().more();
    }), 80);
    onCleanup(() => clearTimeout(timer));
  });
}
