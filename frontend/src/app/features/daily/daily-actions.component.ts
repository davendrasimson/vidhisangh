import { ChangeDetectionStrategy, Component, ElementRef, HostListener, computed, inject, input, signal } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { TellAFriendService } from '@core/services/tell-a-friend.service';
import { NotificationService } from '@core/services/notification.service';
import { DailyReaction } from '@core/models/brief.models';
import { DailyReactionsService } from './daily-reactions.service';
import { DAILY_REACTIONS, topReactions } from './daily-reactions';

/**
 * React · Share (· Copy link) under a Daily item, on the card and in the reading view (20 Dec 2026).
 * Reactions are the feed's five; tapping React opens the picker, tapping your reaction there removes it.
 * Share uses the phone's share sheet (the app's native bridge, else the browser's), else copies the link.
 */
@Component({
  selector: 'vs-daily-actions',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [MatIconModule],
  template: `
    @if (summary().total) {
      <p class="vs-da-count" [attr.aria-label]="summary().total + ' reactions'">
        <span aria-hidden="true">{{ top().join('') }}</span> {{ summary().total }}
      </p>
    }
    <div class="vs-da-row">
      @if (item(); as key) {
        <div class="vs-da-react">
          <button type="button" class="vs-da-btn" [class.vs-da-on]="mine()" (click)="picker.set(!picker())"
                  [attr.aria-expanded]="picker()" aria-haspopup="menu">
            <span class="vs-da-emoji" aria-hidden="true">{{ mineInfo()?.emoji ?? '👍' }}</span>
            <span>{{ mineInfo()?.label ?? 'React' }}</span>
          </button>
          @if (picker()) {
            <div class="vs-da-picker" role="menu" aria-label="Choose a reaction">
              @for (r of reactions; track r.type) {
                <button type="button" role="menuitem" [class.vs-da-picked]="mine() === r.type" (click)="pick(key, r.type)"
                        [attr.aria-label]="mine() === r.type ? 'Remove ' + r.label : r.label" [title]="r.label">{{ r.emoji }}</button>
              }
            </div>
          }
        </div>
      }
      <button type="button" class="vs-da-btn" (click)="share()" aria-label="Share to another app">
        <mat-icon class="material-icons-outlined">share</mat-icon><span>Share</span>
      </button>
      @if (copy()) {
        <button type="button" class="vs-da-btn" (click)="copyLink()" aria-label="Copy link">
          <mat-icon class="material-icons-outlined">link</mat-icon><span>Copy link</span>
        </button>
      }
    </div>
  `,
  styles: [`
    :host { display: block; }
    .vs-da-count { margin: 0 0 0.25rem; font-size: 0.75rem; color: rgb(var(--vs-text-muted)); }
    .vs-da-row { display: flex; align-items: center; gap: 0.25rem; border-top: 1px solid rgb(var(--vs-line)); padding-top: 0.25rem; }
    .vs-da-react { position: relative; }
    .vs-da-btn {
      display: inline-flex; align-items: center; gap: 0.3rem; min-height: 40px; padding: 0.35rem 0.6rem;
      border: 0; border-radius: 0.5rem; background: transparent; color: rgb(var(--vs-text-muted));
      font: inherit; font-size: 0.8rem; font-weight: 600; cursor: pointer; white-space: nowrap;
    }
    .vs-da-btn:active, .vs-da-btn:hover { background: rgb(var(--vs-surface-sunken)); }
    .vs-da-btn mat-icon { width: 18px; height: 18px; font-size: 18px; }
    .vs-da-emoji { font-size: 1rem; line-height: 18px; }
    .vs-da-on { color: rgb(var(--vs-brand)); }
    .vs-da-picker {
      position: absolute; bottom: calc(100% + 6px); left: 0; z-index: 30; display: flex; gap: 0.15rem; padding: 0.3rem;
      border: 1px solid rgb(var(--vs-line)); border-radius: 999px; background: rgb(var(--vs-surface-raised));
      box-shadow: 0 6px 18px rgb(0 0 0 / 0.18);
    }
    .vs-da-picker button {
      width: 40px; height: 40px; border: 0; border-radius: 999px; background: transparent; font-size: 1.35rem; cursor: pointer;
      transition: transform 0.12s;
    }
    .vs-da-picker button:active { transform: scale(1.2); }
    .vs-da-picker .vs-da-picked { background: rgb(var(--vs-brand) / 0.14); box-shadow: inset 0 0 0 2px rgb(var(--vs-brand)); }
  `],
})
export class DailyActionsComponent {
  /** The item's reaction key ("section:bnss:365"); without one only Share shows. */
  readonly item = input<string | null | undefined>(null);
  readonly shareTitle = input.required<string>();
  readonly shareText = input('');
  readonly shareUrl = input.required<string>();
  /** Show an explicit Copy link button too (the reading view). */
  readonly copy = input(false);

  private readonly host = inject(ElementRef<HTMLElement>);
  private readonly store = inject(DailyReactionsService);
  private readonly tellAFriend = inject(TellAFriendService);
  private readonly notify = inject(NotificationService);
  protected readonly reactions = DAILY_REACTIONS;
  protected readonly picker = signal(false);
  protected readonly summary = computed(() => this.store.summary(this.item()));
  protected readonly mine = computed(() => this.summary().mine);
  protected readonly mineInfo = computed(() => DAILY_REACTIONS.find((r) => r.type === this.mine()) ?? null);
  protected readonly top = computed(() => topReactions(this.summary()));

  @HostListener('document:click', ['$event'])
  protected outside(event: Event): void {
    if (this.picker() && !this.host.nativeElement.contains(event.target as Node)) this.picker.set(false);
  }

  protected pick(key: string, reaction: DailyReaction): void {
    this.picker.set(false);
    void this.store.pick(key, reaction);
  }

  protected share(): Promise<void> {
    return this.tellAFriend.shareLink(this.shareTitle(), this.shareText() || this.shareTitle(), this.shareUrl());
  }

  protected async copyLink(): Promise<void> {
    try {
      await navigator.clipboard.writeText(this.shareUrl());
      this.notify.success('Link copied.');
    } catch {
      this.notify.error(`Could not copy. The link is ${this.shareUrl()}`);
    }
  }
}
