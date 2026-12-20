import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { MatIconModule } from '@angular/material/icon';
import { MatButtonModule } from '@angular/material/button';
import { AuthService } from '@core/auth/auth.service';
import { TenantService } from '@core/services/tenant.service';
import { AnalyticsService } from '@core/services/analytics.service';
import { CalendarService } from '@core/services/calendar.service';
import { MattersService } from '@core/services/matters.service';
import { NetworkService } from '@core/services/network.service';
import { MessagingService } from '@core/services/messaging.service';
import { ProfileService } from '@core/services/profile.service';
import { GroupsService } from '@core/services/groups.service';
import { GroupFeedItem } from '@core/models/groups.models';
import { TellAFriendService, whatsappInvite } from '@core/services/tell-a-friend.service';
import { NotificationService } from '@core/services/notification.service';
import { AnalyticsOverview } from '@core/models/analytics.models';
import { AgendaItem } from '@core/models/calendar.models';
import { DailyCard, DailyRead, HomeNetwork } from '@core/models/network.models';
import { Brief, LEAD_TITLES, briefTeaser } from '@core/models/brief.models';
import { BriefService } from '@core/services/brief.service';
import { Conversation } from '@core/models/messaging.models';
import { profilePercent, profileSteps } from '@core/home/profile-progress';
import { FIRST_WEEK_CONNECTIONS, FIRST_WEEK_KEY, firstWeekSteps, readFlag, writeFlag } from '@core/home/first-week';
import { publicOrigin } from '@core/platform/platform';
import { VsDateInputComponent } from '@shared/date-input/vs-date-input.component';
import { WhatsappUpdatesComponent } from '@shared/whatsapp-updates/whatsapp-updates.component';

interface StatTile {
  label: string;
  value: string;
  icon: string;
  hint: string;
  tone: 'brand' | 'violet' | 'emerald' | 'amber';
  route: string;
}

type SearchWhere = 'judgments' | 'acts';

interface QuickAction {
  label: string;
  icon: string;
  route: string;
  params?: Record<string, string>;
  /** Unread count on the Messages door. */
  badge?: number;
}

/** Free tools and converters: static pages on vidhisangh.com (open in the browser). */
export const QUICK_TOOLS = [
  { label: 'IPC → BNS', path: '/acts/ipc-to-bns/' },
  { label: 'CrPC → BNSS', path: '/acts/crpc-to-bnss/' },
  { label: 'Evidence → BSA', path: '/acts/evidence-to-bsa/' },
  { label: 'Limitation calculator', path: '/tools/limitation-calculator/' },
  { label: 'Default bail', path: '/tools/default-bail-calculator/' },
  { label: 'Interest calculator', path: '/tools/interest-calculator/' },
];

/**
 * "My desk" (the Home tab; 22 Oct 2026, reshaped 18 Dec 2026): the member's own
 * work. Top to bottom: the Daily brief, four doors (matters, diary, research,
 * messages), today's and tomorrow's hearings and deadlines acted on in place
 * (held / adjourned → next date, tick a task); one search box for judgments
 * and Bare Acts with the free tools; the section, judgment and news of the
 * day. People — requests, colleagues to connect with, invitations — live on
 * the Network tab, so the two tabs no longer look alike on a phone. Firm
 * figures (stats, revenue, action centre) only appear once there is
 * something in them, so a new member never faces a wall of zeros.
 *
 * A sitting judicial officer (`judge`) gets the same screen in the court's
 * words: today's board of cases heard or adjourned, no clients, no fees. Their
 * token has no practice-analytics code, so the firm figures never load.
 */
@Component({
  selector: 'app-dashboard',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [MatIconModule, MatButtonModule, DatePipe, RouterLink, FormsModule, VsDateInputComponent, WhatsappUpdatesComponent],
  templateUrl: './dashboard.component.html',
  styleUrl: './dashboard.component.scss',
})
export class DashboardComponent implements OnInit {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly analytics = inject(AnalyticsService);
  private readonly calendar = inject(CalendarService);
  private readonly matters = inject(MattersService);
  private readonly network = inject(NetworkService);
  private readonly notify = inject(NotificationService);
  private readonly messaging = inject(MessagingService);
  private readonly profile = inject(ProfileService);
  private readonly groups = inject(GroupsService);
  private readonly invites = inject(TellAFriendService);
  protected readonly tenant = inject(TenantService);
  protected readonly today = new Date();
  protected readonly tools = QUICK_TOOLS;
  protected readonly origin = publicOrigin();

  protected readonly user = this.auth.user;
  protected readonly judge = this.auth.isJudicial;
  protected readonly greeting = signal(this.timeGreeting());
  protected readonly firstName = computed(() => {
    const parts = (this.user()?.full_name ?? '').replace(/^(adv\.?|advocate|hon'?ble|justice|dr\.?|mr\.?|ms\.?|mrs\.?)\s+/i, '').split(/\s+/);
    return parts[0] || '';
  });
  protected readonly overview = signal<AnalyticsOverview | null>(null);
  protected readonly daily = signal<DailyRead | null>(null);
  /** VidhiSangh Daily: the lead item, one tap to the page. */
  private readonly briefs = inject(BriefService);
  protected readonly brief = signal<Brief | null>(null);
  protected readonly briefTeaser = briefTeaser;
  protected leadTitle(b: Brief): string { return LEAD_TITLES[b.lead]; }

  // ── Today's board ─────────────────────────────────────────────────
  protected readonly agenda = signal<AgendaItem[] | null>(null);
  protected readonly board = computed(() => {
    const items = (this.agenda() ?? []).filter((i) => i.kind === 'hearing' || i.kind === 'deadline');
    const endOfToday = this.dayStart(1).getTime();
    return {
      today: items.filter((i) => new Date(i.start_at).getTime() < endOfToday),
      tomorrow: items.filter((i) => new Date(i.start_at).getTime() >= endOfToday),
    };
  });
  /** Hearing just marked held/adjourned: ask for the next date right here. */
  protected readonly nextFor = signal<AgendaItem | null>(null);
  protected nextDate = '';
  protected readonly busy = signal<string | null>(null);

  // ── Fraternity numbers, only for the invitation text (people themselves live on the Network tab) ──
  protected readonly homeNet = signal<HomeNetwork | null>(null);

  // ── Messages to read ──────────────────────────────────────────────
  protected readonly unread = signal<Conversation[]>([]);
  protected readonly unreadTotal = computed(() => this.unread().reduce((n, c) => n + c.unread_count, 0));

  /** The desk's doors (18 Dec 2026): the member's own work, one tap each, in the court's words for a judge. */
  protected readonly actions = computed<QuickAction[]>(() => {
    const badge = this.unreadTotal() || undefined;
    if (this.judge()) {
      return [
        { label: 'Cases', icon: 'gavel', route: '/app/matters' },
        { label: 'Cause list', icon: 'event_note', route: '/app/calendar' },
        { label: 'Research', icon: 'manage_search', route: '/app/research' },
        { label: 'Messages', icon: 'mail', route: '/app/messages', badge },
      ];
    }
    return [
      { label: this.noMatters() ? 'New matter' : 'Matters', icon: 'folder_shared', route: '/app/matters',
        params: this.noMatters() ? { open: 'new' } : undefined },
      { label: 'Diary', icon: 'event_note', route: '/app/calendar' },
      { label: 'Research', icon: 'manage_search', route: '/app/research' },
      { label: 'Messages', icon: 'mail', route: '/app/messages', badge },
    ];
  });
  /** The newest posts across the member's groups (hidden until they join one that has posts). */
  protected readonly groupPosts = signal<GroupFeedItem[]>([]);

  // ── Progress: profile completeness and the invite goal ────────────
  protected readonly steps = signal<ReturnType<typeof profileSteps> | null>(null);
  protected readonly percent = computed(() => profilePercent(this.steps() ?? []));
  protected readonly nextStep = computed(() => this.steps()?.find((s) => !s.done) ?? null);
  protected readonly referral = this.invites.referral;
  protected readonly inviteGoal = computed(() => this.referral()?.founding_goal ?? 3);
  protected readonly inviteRemaining = computed(() => Math.max(0, this.inviteGoal() - (this.referral()?.joined ?? 0)));
  protected readonly inviteLink = computed(() => whatsappInvite(this.referral()?.link ?? this.origin + '/', {
    members: this.homeNet()?.members, city: this.homeNet()?.city, in_city: this.homeNet()?.in_city,
  }));
  /** Shown while something is still to do: profile incomplete or badge not yet earned. */
  protected readonly showProgress = computed(() =>
    (this.steps() !== null && this.percent() < 100) || (this.referral() !== null && !this.referral()!.founding_member));

  // ── First week (20 Dec 2026): members came back to read Daily but never connected or posted ──
  protected readonly firstWeekGoal = FIRST_WEEK_CONNECTIONS;
  private readonly firstWeekHidden = signal(readFlag(FIRST_WEEK_KEY));
  protected readonly firstWeek = computed(() => {
    const h = this.homeNet();
    const s = this.steps();
    if (!h || !s || this.firstWeekHidden()) return null;
    const done = (k: string) => s.find((x) => x.key === k)?.done ?? true;
    const steps = firstWeekSteps({ photo: done('photo'), courts: done('courts'), connections: h.my_connections ?? 0, posts: h.my_posts ?? 0 });
    return steps.every((x) => x.done) ? null : { steps, left: steps.filter((x) => !x.done).length, waiting: h.my_requests_sent ?? 0 };
  });
  protected hideFirstWeek(): void {
    writeFlag(FIRST_WEEK_KEY);
    this.firstWeekHidden.set(true);
  }

  // ── Search ────────────────────────────────────────────────────────
  protected searchWhere: SearchWhere = 'judgments';
  protected searchText = '';

  /** Firm figures only once there is something to show. */
  protected readonly hasPractice = computed(() => {
    const o = this.overview();
    return !!o && (o.matters.total > 0 || o.revenue.total_invoiced > 0 || o.pipeline.total_leads > 0);
  });
  protected readonly hasOperations = computed(() => {
    const op = this.overview()?.operations;
    return !!op && (op.submitted_time_entries + op.pending_signatures + op.follow_ups_due > 0 || op.unbilled_time_value > 0);
  });
  protected readonly hasRevenue = computed(() => (this.overview()?.revenue.total_invoiced ?? 0) > 0);
  /** No matters at all yet: the board invites the first case instead. */
  protected readonly noMatters = computed(() => this.overview()?.matters.total === 0);

  protected readonly stats = computed<StatTile[]>(() => {
    const o = this.overview();
    const dash = (v: number | undefined) => (o ? String(v ?? 0) : '—');
    return [
      { label: 'Active matters', value: dash(o?.matters.open), icon: 'folder_shared',
        hint: o ? `${o.matters.total} total` : 'Loading…', tone: 'brand', route: '/app/matters' },
      { label: 'Upcoming hearings', value: dash(o?.productivity.upcoming_hearings), icon: 'gavel',
        hint: o ? `${o.productivity.hearings_next_7d} in next 7 days` : 'Loading…', tone: 'violet', route: '/app/calendar' },
      { label: 'Open tasks', value: dash(o?.productivity.open_tasks), icon: 'task_alt',
        hint: o ? `${o.productivity.overdue_tasks} overdue` : 'Loading…', tone: 'amber', route: '/app/matters' },
      { label: 'Outstanding', value: o ? this.inr(o.revenue.outstanding) : '—', icon: 'account_balance_wallet',
        hint: o ? `${this.inr(o.revenue.overdue_amount)} overdue` : 'Loading…', tone: 'emerald', route: '/app/billing' },
    ];
  });

  /** Revenue trend chart geometry (invoiced area + collected line). */
  protected readonly chart = computed(() => {
    const o = this.overview();
    const pts = o?.revenue_trend ?? [];
    if (pts.length < 2) return null;
    const W = 720, H = 200, padL = 8, padR = 8, padT = 14, padB = 26;
    const innerW = W - padL - padR, innerH = H - padT - padB, baseY = H - padB;
    const maxY = Math.max(1, ...pts.map((p) => Math.max(p.invoiced, p.collected))) * 1.15;
    const x = (i: number) => padL + (innerW * i) / (pts.length - 1);
    const y = (v: number) => baseY - (innerH * v) / maxY;
    const line = (key: 'invoiced' | 'collected') =>
      pts.map((p, i) => `${i ? 'L' : 'M'} ${x(i).toFixed(1)} ${y(p[key]).toFixed(1)}`).join(' ');
    const invLine = line('invoiced');
    const area = `${invLine} L ${x(pts.length - 1).toFixed(1)} ${baseY} L ${x(0).toFixed(1)} ${baseY} Z`;
    return {
      W, H, baseY, area, invLine, colLine: line('collected'),
      dots: pts.map((p, i) => ({ cx: x(i), cyc: y(p.collected), cyi: y(p.invoiced) })),
      labels: pts.map((p, i) => ({ x: x(i), text: this.monthLabel(p.month) })),
      grid: [0.25, 0.5, 0.75, 1].map((f) => baseY - innerH * f),
    };
  });

  async ngOnInit(): Promise<void> {
    // Independent: one failing (e.g. no calendar permission) never blanks the rest.
    void firstValueFrom(this.tenant.load()).catch(() => undefined);
    void this.loadAgenda();
    void firstValueFrom(this.network.daily()).then((d) => this.daily.set(d)).catch(() => undefined);
    void firstValueFrom(this.briefs.get()).then((b) => this.brief.set(b)).catch(() => undefined);
    if (this.auth.hasPermission('analytics:view')) {
      void firstValueFrom(this.analytics.overview()).then((o) => this.overview.set(o)).catch(() => undefined);
    }
    void firstValueFrom(this.network.home()).then((h) => this.homeNet.set(h)).catch(() => undefined);
    void firstValueFrom(this.messaging.list()).then((c) => this.unread.set(c.filter((x) => x.unread_count > 0))).catch(() => undefined);
    void firstValueFrom(this.profile.myProfile()).then((p) => this.steps.set(profileSteps(p, this.auth.user()?.avatar_url))).catch(() => undefined);
    if (this.auth.hasPermission('group:read')) {
      void firstValueFrom(this.groups.latestInMyGroups(3)).then((p) => this.groupPosts.set(p)).catch(() => undefined);
    }
    void this.invites.loadReferral();
  }

  /** The first line or so of a post, without markup. */
  protected snippet(p: GroupFeedItem): string {
    const text = p.content.replace(/\s+/g, ' ').trim();
    return text.length > 160 ? `${text.slice(0, 157).trimEnd()}…` : text;
  }

  /** "5 min ago", "3 h ago", "2 days ago" for the group card. */
  protected ago(iso: string): string {
    const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
    if (minutes < 1) return 'just now';
    if (minutes < 60) return `${minutes} min ago`;
    const hours = Math.round(minutes / 60);
    if (hours < 24) return `${hours} h ago`;
    const days = Math.round(hours / 24);
    return days === 1 ? 'yesterday' : `${days} days ago`;
  }

  /** Who the conversation is with (the other participants), for the unread list. */
  protected withWhom(c: Conversation): string {
    const me = this.user()?.id;
    const others = c.participants.filter((p) => p.user_id !== me).map((p) => p.participant_name);
    return c.title || others.join(', ') || 'Conversation';
  }

  private async loadAgenda(): Promise<void> {
    try {
      const items = await firstValueFrom(this.calendar.agenda(this.dayStart(0).toISOString(), this.dayStart(2).toISOString()));
      this.agenda.set(items);
    } catch {
      this.agenda.set([]);
    }
  }

  /** Midnight `days` from today, on this device's clock. */
  private dayStart(days: number): Date {
    const d = new Date();
    d.setHours(0, 0, 0, 0);
    d.setDate(d.getDate() + days);
    return d;
  }

  protected courtLine(i: AgendaItem): string {
    return [i.court ?? i.location, i.court_room ? `Court ${i.court_room}` : '', i.item_number ? `Item ${i.item_number}` : '']
      .filter(Boolean).join(' · ');
  }

  /** Held / adjourned only once the day has come, never for tomorrow's. */
  protected canMark(i: AgendaItem): boolean {
    return i.kind === 'hearing' && i.status === 'scheduled' && new Date(i.start_at).getTime() < this.dayStart(1).getTime();
  }

  protected async markHearing(i: AgendaItem, status: 'held' | 'adjourned'): Promise<void> {
    if (this.busy()) return;
    this.busy.set(i.id);
    try {
      await firstValueFrom(this.matters.updateHearing(i.id, { status }));
      this.agenda.update((list) => (list ?? []).map((x) => (x.id === i.id ? { ...x, status } : x)));
      this.nextDate = '';
      this.nextFor.set(i);
    } catch { /* handled */ } finally { this.busy.set(null); }
  }

  /** The next date given in court: a new hearing in the same court and courtroom. */
  protected async addNextDate(): Promise<void> {
    const prev = this.nextFor();
    if (!prev?.matter_id || !this.nextDate || this.busy()) return;
    this.busy.set(prev.id);
    try {
      await firstValueFrom(this.matters.addHearing(prev.matter_id, {
        scheduled_on: this.nextDate, court: prev.court ?? null, court_room: prev.court_room ?? null,
      }));
      this.nextFor.set(null);
      this.notify.success('Next date added to your diary.');
      void this.loadAgenda();
    } catch { /* handled */ } finally { this.busy.set(null); }
  }

  protected async completeTask(i: AgendaItem): Promise<void> {
    if (this.busy()) return;
    this.busy.set(i.id);
    try {
      await firstValueFrom(this.matters.setTaskDone(i.id));
      this.agenda.update((list) => (list ?? []).filter((x) => x.id !== i.id));
      this.notify.success('Done.');
    } catch { /* handled */ } finally { this.busy.set(null); }
  }

  // ── Search ────────────────────────────────────────────────────────
  protected search(): void {
    const q = this.searchText.trim();
    if (q.length < 2) return;
    if (this.searchWhere === 'judgments') void this.router.navigate(['/app/research'], { queryParams: { q } });
    else void this.router.navigate(['/app/knowledge'], { queryParams: { view: 'acts', q } });
  }

  // ── Daily cards ───────────────────────────────────────────────────
  /** The section of the day in the in-app Bare Act reader ("bns:318"). */
  protected sectionLink(c: DailyCard): { act: string; section: string } {
    const [act, section] = c.ref.split(':');
    return { act, section };
  }

  protected shareLink(c: DailyCard): string {
    const url = c.kind === 'judgment' ? `${this.origin}/judgments/${c.ref}/` : c.url ?? this.origin;
    return `https://wa.me/?text=${encodeURIComponent(`${c.title} — free on VidhiSangh: ${url}`)}`;
  }

  protected inr(n: number): string {
    if (n >= 1e7) return `₹${(n / 1e7).toFixed(2)}Cr`;
    if (n >= 1e5) return `₹${(n / 1e5).toFixed(1)}L`;
    if (n >= 1e3) return `₹${(n / 1e3).toFixed(0)}K`;
    return `₹${Math.round(n)}`;
  }

  private monthLabel(m: string): string {
    const d = new Date(m + '-01');
    return d.toLocaleDateString('en-IN', { month: 'short' });
  }

  private timeGreeting(): string {
    const h = new Date().getHours();
    if (h < 12) return 'Good morning';
    if (h < 17) return 'Good afternoon';
    return 'Good evening';
  }
}
