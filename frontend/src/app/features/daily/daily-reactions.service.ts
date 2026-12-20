import { Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { BriefService } from '@core/services/brief.service';
import { NotificationService } from '@core/services/notification.service';
import { DailyReaction, ReactionSummary } from '@core/models/brief.models';
import { EMPTY_SUMMARY, nextSummary } from './daily-reactions';

/**
 * Reactions on Daily items, shared by the Daily cards and the reading view so both always show the
 * same thing (20 Dec 2026). Updates are instant; a failed save puts the previous state back.
 */
@Injectable({ providedIn: 'root' })
export class DailyReactionsService {
  private readonly briefs = inject(BriefService);
  private readonly notify = inject(NotificationService);
  private readonly state = signal<Record<string, ReactionSummary>>({});
  private readonly busy = new Set<string>();

  summary(key: string | null | undefined): ReactionSummary {
    return (key && this.state()[key]) || EMPTY_SUMMARY;
  }

  /** Fills in what the server says (the brief, or the reading view's own fetch). */
  seed(entries: Record<string, ReactionSummary | undefined>): void {
    const clean = Object.fromEntries(Object.entries(entries).filter(([, v]) => !!v)) as Record<string, ReactionSummary>;
    this.state.update((s) => ({ ...s, ...clean }));
  }

  async load(key: string): Promise<void> {
    try {
      this.seed({ [key]: await firstValueFrom(this.briefs.reactions(key)) });
    } catch { /* the buttons still work; counts show as none */ }
  }

  async pick(key: string, reaction: DailyReaction): Promise<void> {
    if (this.busy.has(key)) return;
    const before = this.summary(key);
    const after = nextSummary(before, reaction);
    this.seed({ [key]: after });
    this.busy.add(key);
    try {
      const saved = await firstValueFrom(after.mine ? this.briefs.react(key, after.mine) : this.briefs.unreact(key));
      this.seed({ [key]: { counts: saved.counts, total: saved.total, mine: saved.mine } });
    } catch {
      this.seed({ [key]: before });
      this.notify.error('Your reaction could not be saved. Please try again.');
    } finally {
      this.busy.delete(key);
    }
  }
}
