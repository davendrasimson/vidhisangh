import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { DatePipe, NgTemplateOutlet } from '@angular/common';
import { RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { MatIconModule } from '@angular/material/icon';
import { MatButtonModule } from '@angular/material/button';
import { AuthService } from '@core/auth/auth.service';
import { allPages } from '@core/http/all-pages';
import { CalendarService } from '@core/services/calendar.service';
import { MattersService } from '@core/services/matters.service';
import { NotificationService } from '@core/services/notification.service';
import { AgendaItem, EventCreate, EventType, EventUpdate } from '@core/models/calendar.models';
import { VsDateInputComponent } from '@shared/date-input/vs-date-input.component';
import { WhatsappRemindersComponent } from '@shared/whatsapp-reminders/whatsapp-reminders.component';
import { TPipe } from '@core/i18n/t.pipe';
import { UiLanguageService } from '@core/i18n/ui-language.service';

interface DayGroup {
  dateIso: string;
  items: AgendaItem[];
}

type CalendarView = 'day' | 'week' | 'month' | 'detailed';
interface CalendarDay extends DayGroup { date: Date; inMonth: boolean; isToday: boolean; }

/** A matter an event can belong to. */
interface MatterChoice { id: string; matter_number: string; title: string; client_name: string; }

interface EventForm {
  title: string;
  event_type: EventType;
  /** "yyyy-mm-dd" for an all-day event, else the date-time `vs-date-input` gives (or the stored instant). */
  start: string;
  end: string;
  all_day: boolean;
  location: string;
  description: string;
}

/** The most matters the picker lists at once: past this the member narrows the list by typing. */
const MOST_CHOICES = 50;

@Component({
  selector: 'app-calendar',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [VsDateInputComponent, FormsModule, DatePipe, NgTemplateOutlet, RouterLink, MatIconModule, MatButtonModule, WhatsappRemindersComponent, TPipe],
  templateUrl: './calendar.component.html',
  styleUrl: './calendar.component.scss',
})
export class CalendarComponent implements OnInit {
  private readonly cal = inject(CalendarService);
  private readonly mattersApi = inject(MattersService);
  private readonly auth = inject(AuthService);
  private readonly notify = inject(NotificationService);
  private readonly i18n = inject(UiLanguageService);

  protected readonly agenda = signal<AgendaItem[]>([]);
  protected readonly loading = signal(true);
  protected readonly showForm = signal(false);
  protected readonly saving = signal(false);
  protected readonly view = signal<CalendarView>(this.initialView());
  protected readonly focusDate = signal(this.startOfDay(new Date()));
  protected form = this.blank();

  /** Adding, changing and deleting events needs `calendar:manage`; reading the diary does not. */
  protected readonly canManage = this.auth.hasPermission('calendar:manage');
  /** The event being corrected; `null` while a new one is being added. */
  protected readonly editing = signal<AgendaItem | null>(null);

  // ── The matter an event belongs to ──────────────────────────────
  protected readonly canPickMatter = this.auth.hasPermission('matter:read');
  /** The firm's matters, read once when the form is first opened (`null` until then). */
  protected readonly matters = signal<MatterChoice[] | null>(null);
  protected readonly matterSearch = signal('');
  protected readonly matterId = signal<string | null>(null);
  /** The matter the event had when the form opened: it is sent only if it was changed. */
  private matterBefore: string | null = null;
  private readonly matching = computed<MatterChoice[]>(() => {
    const all = this.matters() ?? [];
    const words = this.matterSearch().trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!words.length) return all;
    return all.filter((m) => { const text = `${m.matter_number} ${m.title} ${m.client_name}`.toLowerCase(); return words.every((w) => text.includes(w)); });
  });
  /** What the list offers: the first matches, and always the matter already chosen. */
  protected readonly matterChoices = computed<MatterChoice[]>(() => {
    const shown = this.matching().slice(0, MOST_CHOICES);
    const chosen = this.matterId();
    if (chosen && !shown.some((m) => m.id === chosen)) {
      const own = (this.matters() ?? []).find((m) => m.id === chosen);
      if (own) shown.unshift(own);
    }
    return shown;
  });
  protected readonly matterOverflow = computed(() => Math.max(0, this.matching().length - MOST_CHOICES));

  protected readonly grouped = computed<DayGroup[]>(() => {
    const map = new Map<string, AgendaItem[]>();
    for (const item of this.agenda()) {
      const key = this.localDateKey(new Date(item.start_at));
      (map.get(key) ?? map.set(key, []).get(key)!).push(item);
    }
    return [...map.entries()].map(([dateIso, items]) => ({ dateIso, items }));
  });

  /** The day view: what is on the day in focus. */
  protected readonly dayItems = computed<AgendaItem[]>(() => {
    const key = this.localDateKey(this.focusDate());
    return this.grouped().find((day) => day.dateIso === key)?.items ?? [];
  });
  protected readonly focusIsToday = computed(() => this.localDateKey(this.focusDate()) === this.localDateKey(new Date()));

  protected readonly title = computed(() => {
    const focus = this.focusDate();
    if (this.view() === 'day') return this.format(focus, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
    if (this.view() === 'month') return this.format(focus, { month: 'long', year: 'numeric' });
    if (this.view() === 'week') {
      const start = this.startOfWeek(focus);
      const end = this.addDays(start, 6);
      return `${this.format(start, { day: 'numeric', month: 'short' })} – ${this.format(end, { day: 'numeric', month: 'short', year: 'numeric' })}`;
    }
    const end = this.addDays(focus, 29);
    return `${this.format(focus, { day: 'numeric', month: 'short' })} – ${this.format(end, { day: 'numeric', month: 'short', year: 'numeric' })}`;
  });

  protected readonly weekDays = computed<CalendarDay[]>(() => this.makeDays(this.startOfWeek(this.focusDate()), 7, this.focusDate().getMonth()));
  protected readonly monthDays = computed<CalendarDay[]>(() => {
    const focus = this.focusDate();
    const first = new Date(focus.getFullYear(), focus.getMonth(), 1);
    return this.makeDays(this.startOfWeek(first), 42, focus.getMonth());
  });

  private range(): { start: string; end: string } {
    const focus = this.focusDate();
    let start: Date;
    let end: Date;
    if (this.view() === 'day') {
      start = this.startOfDay(focus);
      end = this.addDays(start, 1);
    } else if (this.view() === 'week') {
      start = this.startOfWeek(focus);
      end = this.addDays(start, 7);
    } else if (this.view() === 'month') {
      start = this.startOfWeek(new Date(focus.getFullYear(), focus.getMonth(), 1));
      end = this.addDays(start, 42);
    } else {
      start = this.startOfDay(focus);
      end = this.addDays(start, 30);
    }
    // The end is the first moment after the window; the server lists events up to and including it, so
    // the last millisecond of the window is asked for (a midnight event of the next day is not this day's).
    return { start: start.toISOString(), end: new Date(end.getTime() - 1).toISOString() };
  }

  protected async setView(view: CalendarView): Promise<void> {
    this.view.set(view);
    localStorage.setItem('vs.calendar.view', view);
    await this.load();
  }

  protected async move(direction: -1 | 1): Promise<void> {
    const next = new Date(this.focusDate());
    if (this.view() === 'month') next.setMonth(next.getMonth() + direction, 1);
    else next.setDate(next.getDate() + direction * (this.view() === 'day' ? 1 : this.view() === 'week' ? 7 : 30));
    this.focusDate.set(next);
    await this.load();
  }

  protected async goToday(): Promise<void> {
    this.focusDate.set(this.startOfDay(new Date()));
    await this.load();
  }

  /** A day pressed in the month or the week: that day on its own. */
  protected async openDay(day: CalendarDay): Promise<void> {
    this.focusDate.set(this.startOfDay(day.date));
    await this.setView('day');
  }

  async ngOnInit(): Promise<void> {
    await this.load();
  }

  private async load(): Promise<void> {
    this.loading.set(true);
    try {
      const { start, end } = this.range();
      this.agenda.set(await firstValueFrom(this.cal.agenda(start, end)));
    } catch {
      /* handled */
    } finally {
      this.loading.set(false);
    }
  }

  protected icon(item: AgendaItem): string {
    if (item.kind === 'hearing') return 'gavel';
    if (item.kind === 'deadline') return 'flag';
    if (item.kind === 'limitation') return 'timer';
    switch (item.event_type) {
      case 'court': return 'gavel';
      case 'appointment': return 'event_available';
      case 'reminder': return 'notifications';
      default: return 'event';
    }
  }

  // ── Adding and correcting an event ──────────────────────────────

  /** The form for a new event; in the day view it starts on the day being looked at. */
  protected openNew(): void {
    if (this.showForm() && !this.editing()) { this.closeForm(); return; }
    this.form = this.blank();
    if (this.view() === 'day') this.form.start = `${this.localDateKey(this.focusDate())}T10:00`;
    this.editing.set(null);
    this.matterId.set(null);
    this.matterBefore = null;
    this.openForm();
  }

  /** The form filled with a saved event, to correct it, move it, or tie it to a matter. */
  protected edit(item: AgendaItem): void {
    if (item.kind !== 'event' || !this.canManage) return;
    this.form = {
      title: item.title,
      event_type: (item.event_type as EventType) ?? 'meeting',
      // An all-day event is a day, not a moment: its date as it reads here.
      start: item.all_day ? this.localDateKey(new Date(item.start_at)) : item.start_at,
      end: !item.end_at ? '' : item.all_day ? this.localDateKey(new Date(item.end_at)) : item.end_at,
      all_day: item.all_day,
      location: item.location ?? '',
      description: item.description ?? '',
    };
    this.editing.set(item);
    this.matterId.set(item.matter_id);
    this.matterBefore = item.matter_id;
    this.openForm();
    // The form is at the top of the page; the event pressed may be far below it.
    if (typeof window !== 'undefined') window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  private openForm(): void {
    this.matterSearch.set('');
    this.showForm.set(true);
    void this.loadMatters();
  }

  protected closeForm(): void {
    this.showForm.set(false);
    this.editing.set(null);
    this.form = this.blank();
  }

  private async loadMatters(): Promise<void> {
    if (!this.canPickMatter || this.matters() !== null) return;
    try {
      const all = await firstValueFrom(allPages((page, size) => this.mattersApi.list(undefined, page, size)));
      this.matters.set(all.map((m) => ({ id: m.id, matter_number: m.matter_number, title: m.title, client_name: m.client_name ?? '' })));
    } catch {
      this.matters.set([]);
    }
  }

  /** All-day on: the date stays and the time goes. Off: the day gets a time the member can change. */
  protected setAllDay(on: boolean): void {
    const day = (value: string): string => (value ? this.dayOf(value) : '');
    this.form.all_day = on;
    this.form.start = on ? day(this.form.start) : this.form.start ? `${day(this.form.start)}T10:00` : '';
    this.form.end = on ? day(this.form.end) : this.form.end ? `${day(this.form.end)}T11:00` : '';
  }

  protected async submit(): Promise<void> {
    const title = this.form.title.trim();
    if (this.saving()) return;
    if (!title) { this.notify.error(this.i18n.t('Give the event a title.')); return; }
    const start = this.moment(this.form.start, false);
    if (!start) { this.notify.error(this.i18n.t('Choose the date of the event.')); return; }
    const end = this.form.end ? this.moment(this.form.end, true) : null;
    if (this.form.end && !end) { this.notify.error(this.i18n.t('The end date could not be read.')); return; }
    if (end && end.getTime() < start.getTime()) { this.notify.error(this.i18n.t('An event cannot end before it starts.')); return; }

    const payload: EventCreate = {
      title,
      event_type: this.form.event_type,
      start_at: start.toISOString(),
      end_at: end ? end.toISOString() : null,
      all_day: this.form.all_day,
      location: this.form.location.trim() || null,
      description: this.form.description.trim() || null,
    };
    const was = this.editing();
    this.saving.set(true);
    try {
      if (was) {
        const change: EventUpdate = { ...payload };
        // The matter is sent only when it was changed here: an event tied to a matter this list does not
        // hold is not untied by correcting its title.
        if (this.canPickMatter && this.matterId() !== this.matterBefore) change.matter_id = this.matterId();
        await firstValueFrom(this.cal.update(was.id, change));
      } else {
        if (this.canPickMatter && this.matterId()) payload.matter_id = this.matterId();
        await firstValueFrom(this.cal.create(payload));
      }
      const moved = !!was && this.localDateKey(new Date(was.start_at)) !== this.localDateKey(start);
      this.closeForm();
      if (was && moved) this.notify.success(`${this.i18n.t('Event moved to')} ${this.format(start, { day: '2-digit', month: '2-digit', year: 'numeric' })}.`);
      else this.notify.success(this.i18n.t(was ? 'Event updated.' : 'Event added.'));
      // In the day view the diary follows the event to its day: it would otherwise seem to have vanished.
      if (this.view() === 'day' && (moved || !was)) this.focusDate.set(this.startOfDay(start));
      await this.load();
    } catch {
      /* handled */
    } finally {
      this.saving.set(false);
    }
  }

  protected async deleteEvent(item: AgendaItem): Promise<void> {
    if (item.kind !== 'event' || !this.canManage) return;
    if (!window.confirm(`${this.i18n.t('Delete the event')} “${item.title}”? ${this.i18n.t('This cannot be undone.')}`)) return;
    try {
      await firstValueFrom(this.cal.remove(item.id));
      this.agenda.update((l) => l.filter((x) => !(x.kind === 'event' && x.id === item.id)));
      if (this.editing()?.id === item.id) this.closeForm();
      this.notify.success(this.i18n.t('Event deleted.'));
    } catch {
      /* handled */
    }
  }

  protected itemTime(item: AgendaItem): string {
    const start = new Date(item.start_at);
    const end = item.end_at ? new Date(item.end_at) : null;
    const otherDay = !!end && this.localDateKey(end) !== this.localDateKey(start);
    const date = (value: Date): string => this.format(value, { day: '2-digit', month: '2-digit', year: 'numeric' });
    const clock = (value: Date): string => this.format(value, { hour: 'numeric', minute: '2-digit' });
    if (item.all_day) return otherDay ? `${this.i18n.t('All day')} · ${this.i18n.t('until')} ${date(end!)}` : this.i18n.t('All day');
    if (!end || end.getTime() === start.getTime()) return clock(start);
    return otherDay ? `${clock(start)} – ${date(end)}, ${clock(end)}` : `${clock(start)} – ${clock(end)}`;
  }

  protected kindLabel(item: AgendaItem): string {
    return item.kind === 'event' ? (item.event_type?.replace('_', ' ') || 'event') : item.kind;
  }

  /**
   * What became of a hearing, when it is no longer simply listed: held, adjourned or cancelled. A hearing
   * that was held and one still to come looked the same on the diary.
   */
  protected hearingStatus(item: AgendaItem): 'held' | 'adjourned' | 'cancelled' | null {
    if (item.kind !== 'hearing') return null;
    return item.status === 'held' || item.status === 'adjourned' || item.status === 'cancelled' ? item.status : null;
  }

  protected statusLabel(item: AgendaItem): string {
    const status = this.hearingStatus(item);
    return status === 'held' ? 'Held' : status === 'adjourned' ? 'Adjourned' : status === 'cancelled' ? 'Cancelled' : '';
  }

  private makeDays(start: Date, count: number, activeMonth: number): CalendarDay[] {
    const groups = new Map(this.grouped().map((day) => [day.dateIso, day.items]));
    const today = this.localDateKey(new Date());
    return Array.from({ length: count }, (_, index) => {
      const date = this.addDays(start, index);
      const dateIso = this.localDateKey(date);
      return { date, dateIso, items: groups.get(dateIso) ?? [], inMonth: date.getMonth() === activeMonth, isToday: dateIso === today };
    });
  }

  private initialView(): CalendarView {
    const saved = localStorage.getItem('vs.calendar.view');
    return saved === 'day' || saved === 'week' || saved === 'month' || saved === 'detailed' ? saved : 'detailed';
  }

  /** "yyyy-mm-dd" of a form value, whether it is a plain date, a typed date-time or a stored instant. */
  private dayOf(value: string): string {
    if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
    // A date-time without a zone is local time already; one with a zone is read as it falls here.
    if (!/(Z|[+-]\d{2}:?\d{2})$/.test(value)) return value.slice(0, 10);
    const moment = new Date(value);
    return isNaN(moment.getTime()) ? value.slice(0, 10) : this.localDateKey(moment);
  }

  /**
   * The instant a form value stands for. An all-day event starts at the first moment of its day and, if it
   * has an end, ends at the last moment of that day, in this device's time.
   */
  private moment(value: string, isEnd: boolean): Date | null {
    if (!value) return null;
    if (this.form.all_day || /^\d{4}-\d{2}-\d{2}$/.test(value)) {
      const m = this.dayOf(value).match(/^(\d{4})-(\d{2})-(\d{2})$/);
      if (!m) return null;
      return isEnd && this.form.all_day ? new Date(+m[1], +m[2] - 1, +m[3], 23, 59, 0) : new Date(+m[1], +m[2] - 1, +m[3]);
    }
    const moment = new Date(value);
    return isNaN(moment.getTime()) ? null : moment;
  }

  private startOfDay(value: Date): Date { return new Date(value.getFullYear(), value.getMonth(), value.getDate()); }
  private startOfWeek(value: Date): Date { const start = this.startOfDay(value); start.setDate(start.getDate() - ((start.getDay() + 6) % 7)); return start; }
  private addDays(value: Date, days: number): Date { const result = new Date(value); result.setDate(result.getDate() + days); return result; }
  private localDateKey(value: Date): string { return `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(value.getDate()).padStart(2, '0')}`; }
  private format(value: Date, options: Intl.DateTimeFormatOptions): string { return new Intl.DateTimeFormat('en-IN', options).format(value); }

  private blank(): EventForm {
    return { title: '', event_type: 'meeting', start: '', end: '', all_day: false, location: '', description: '' };
  }
}
