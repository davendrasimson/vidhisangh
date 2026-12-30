import { ChangeDetectionStrategy, Component, OnInit, computed, inject, output, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { Router, RouterLink } from '@angular/router';
import { MessagingService } from '@core/services/messaging.service';
import { firstValueFrom } from 'rxjs';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { AuthService } from '@core/auth/auth.service';
import { NetworkService } from '@core/services/network.service';
import { NotificationService } from '@core/services/notification.service';
import { Connection, ConnectionWithPerson, DirectoryPerson, HomeNetwork } from '@core/models/network.models';
import { InviteCardComponent } from '@shared/invite-card/invite-card.component';

/**
 * The "Network" tab of Home (17 Dec 2026, modelled on LinkedIn's For you / Network): what needs the
 * member's answer first (requests waiting), then colleagues to connect with, then the way to bring
 * their own colleagues in. People first; the full directory is one tap away.
 */
@Component({
  selector: 'vs-network-tab',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DecimalPipe, RouterLink, MatButtonModule, MatIconModule, InviteCardComponent],
  template: `
    <div class="space-y-3">
      <!-- My network (owner, 20 Dec 2026: "I can't see my network, requests received…"): three counts, each opens its list. -->
      <section class="rounded-card bg-surface-raised border border-line shadow-card p-3" aria-labelledby="mine-title">
        <h2 id="mine-title" class="text-sm font-semibold text-content mb-2">My network</h2>
        <div class="grid grid-cols-3 gap-2" role="tablist" aria-label="My network">
          @for (t of netTabs; track t.key) {
            <button type="button" role="tab" class="vs-net-stat" [class.vs-net-stat--on]="open() === t.key" [attr.aria-selected]="open() === t.key" (click)="toggle(t.key)">
              <span class="vs-net-stat__n" [class.text-danger]="t.key === 'requests' && requests().length">{{ countOf(t.key) }}</span>
              <span class="vs-net-stat__l">{{ t.label }}</span>
            </button>
          }
        </div>

        @switch (open()) {
          @case ('requests') {
            @if (!requests().length) { <p class="text-xs text-content-muted mt-3">No requests waiting.</p> }
            <ul class="divide-y divide-line mt-1" aria-label="Connection requests">
              @for (r of requests(); track r.id) {
                <li class="py-2 flex items-center gap-2.5">
                  <a [routerLink]="['/app/people', r.requester_id]" class="shrink-0">
                    @if (r.requester?.avatar_url) { <img [src]="r.requester!.avatar_url" alt="" class="vs-net-av object-cover" /> }
                    @else { <span class="vs-avatar-sm vs-net-av">{{ initials(r.requester?.display_name || '?') }}</span> }
                  </a>
                  <div class="min-w-0 flex-1">
                    <a [routerLink]="['/app/people', r.requester_id]" class="vs-net-name">{{ r.requester?.display_name || 'A member' }}</a>
                    <p class="text-xs text-content-muted truncate">{{ r.requester?.headline || 'Legal professional' }}@if (r.requester?.city) { · {{ r.requester!.city }} }</p>
                    @if (r.message) { <p class="text-xs text-content mt-0.5 line-clamp-2">“{{ r.message }}”</p> }
                  </div>
                  <div class="flex items-center gap-1 shrink-0">
                    <button mat-icon-button class="vs-net-ok" [disabled]="busy() === r.id" (click)="answer(r, true)" [attr.aria-label]="'Accept ' + (r.requester?.display_name || '')" title="Accept"><mat-icon>check</mat-icon></button>
                    <button mat-icon-button [disabled]="busy() === r.id" (click)="answer(r, false)" [attr.aria-label]="'Ignore ' + (r.requester?.display_name || '')" title="Ignore"><mat-icon>close</mat-icon></button>
                  </div>
                </li>
              }
            </ul>
          }
          @case ('connections') {
            @if (mine() === null) { <p class="text-xs text-content-muted mt-3">Loading…</p> }
            @else if (!mine()!.length) { <p class="text-xs text-content-muted mt-3">No connections yet. Connect with the colleagues below.</p> }
            <ul class="divide-y divide-line mt-1" aria-label="My connections">
              @for (c of mine() ?? []; track c.connection.id) {
                <li class="py-2 flex items-center gap-2.5">
                  <a [routerLink]="['/app/people', c.person.user_id]" class="shrink-0">
                    @if (c.person.avatar_url) { <img [src]="c.person.avatar_url" alt="" class="vs-net-av object-cover" /> }
                    @else { <span class="vs-avatar-sm vs-net-av">{{ initials(c.person.display_name) }}</span> }
                  </a>
                  <div class="min-w-0 flex-1">
                    <a [routerLink]="['/app/people', c.person.user_id]" class="vs-net-name">{{ c.person.display_name }}</a>
                    <p class="text-xs text-content-muted truncate">{{ c.person.headline || 'Legal professional' }}@if (c.person.city) { · {{ c.person.city }} }</p>
                  </div>
                  <button mat-icon-button [disabled]="busy() === c.person.user_id" (click)="message(c.person.user_id)" [attr.aria-label]="'Message ' + c.person.display_name" title="Message"><mat-icon class="material-icons-outlined">chat_bubble_outline</mat-icon></button>
                </li>
              }
            </ul>
          }
          @case ('sent') {
            @if (sent() === null) { <p class="text-xs text-content-muted mt-3">Loading…</p> }
            @else if (!sent()!.length) { <p class="text-xs text-content-muted mt-3">No requests waiting for an answer.</p> }
            <ul class="divide-y divide-line mt-1" aria-label="Requests I sent">
              @for (c of sent() ?? []; track c.connection.id) {
                <li class="py-2 flex items-center gap-2.5">
                  <a [routerLink]="['/app/people', c.person.user_id]" class="shrink-0">
                    @if (c.person.avatar_url) { <img [src]="c.person.avatar_url" alt="" class="vs-net-av object-cover" /> }
                    @else { <span class="vs-avatar-sm vs-net-av">{{ initials(c.person.display_name) }}</span> }
                  </a>
                  <div class="min-w-0 flex-1">
                    <a [routerLink]="['/app/people', c.person.user_id]" class="vs-net-name">{{ c.person.display_name }}</a>
                    <p class="text-xs text-content-muted truncate">{{ c.person.headline || 'Legal professional' }}</p>
                  </div>
                  <span class="text-xs text-content-muted shrink-0">Waiting</span>
                </li>
              }
            </ul>
          }
        }
      </section>

      @if (home(); as h) {
        <section class="rounded-card bg-surface-raised border border-line shadow-card p-3" aria-labelledby="people-title">
          <div class="flex items-center justify-between gap-3 mb-1">
            <h2 id="people-title" class="text-sm font-semibold text-content">
              {{ h.nearby.length ? 'Colleagues in ' + h.city : 'New on VidhiSangh' }}
            </h2>
            <a routerLink="/app/people" class="text-sm text-brand">All people →</a>
          </div>
          <p class="text-xs text-content-muted mb-1">
            <strong class="text-content">{{ h.members | number }}</strong> members
            @if (h.city && h.in_city > 1) { · <strong class="text-content">{{ h.in_city | number }}</strong> in {{ h.city }} }
            @if (h.joined_7d) { · <strong class="text-content">{{ h.joined_7d | number }}</strong> joined this week }
          </p>
          @if (!h.discoverable) {
            <div class="mb-2 rounded-lg bg-brand/5 border border-brand/20 p-3 flex flex-wrap items-center gap-3">
              @if (judge()) {
                <p class="text-sm text-content flex-1 min-w-[12rem]">You are not visible to other members. You can see everyone; choose who may see you: your connections, your groups, your bar, or everyone.</p>
                <a mat-stroked-button routerLink="/app/settings/privacy">Choose who sees me</a>
              } @else {
                <p class="text-sm text-content flex-1 min-w-[12rem]">You are not listed yet. Appear in the directory so colleagues{{ h.city ? ' in ' + h.city : '' }} can find you.</p>
                <button mat-flat-button color="primary" [disabled]="busy() === 'discoverable'" (click)="beFound()">Let colleagues find me</button>
              }
            </div>
          }
          @if (suggestions().length) {
            <ul class="divide-y divide-line" aria-label="People to connect with">
              @for (p of suggestions(); track p.user_id) {
                <li class="py-2 flex items-center gap-2.5">
                  <a [routerLink]="['/app/people', p.user_id]" class="shrink-0">
                    @if (p.avatar_url) { <img [src]="p.avatar_url" alt="" class="vs-net-av object-cover" /> }
                    @else { <span class="vs-avatar-sm vs-net-av">{{ initials(p.display_name) }}</span> }
                  </a>
                  <div class="min-w-0 flex-1">
                    <a [routerLink]="['/app/people', p.user_id]" class="vs-net-name">{{ p.display_name }}</a>
                    <p class="text-xs text-content-muted truncate">{{ p.headline || 'Legal professional' }}@if (p.city && p.city !== h.city) { · {{ p.city }} }</p>
                  </div>
                  @if (asked().has(p.user_id) || p.connection_status === 'pending_out') {
                    <span class="text-xs text-content-muted shrink-0">Requested</span>
                  } @else if (p.connection_status === 'connected') {
                    <span class="text-xs text-content-muted shrink-0">Connected</span>
                  } @else {
                    <button mat-stroked-button color="primary" class="vs-btn-compact vs-net-connect shrink-0" [disabled]="busy() === p.user_id" (click)="connect(p)">Connect</button>
                  }
                </li>
              }
            </ul>
          } @else if (!h.city) {
            <p class="text-sm text-content-muted">Add your city and court on your profile and we will show the colleagues practising near you. <a routerLink="/app/profile" class="text-brand">Edit profile →</a></p>
          }
        </section>
      }

      <vs-invite-card />

      <p class="text-sm text-content-muted px-1">
        <a routerLink="/app/groups" class="text-brand font-medium">Your court's group</a> ·
        <a routerLink="/app/messages" class="text-brand font-medium">Messages</a>
      </p>
    </div>
  `,
  styles: [`
    .vs-net-stat { display: flex; flex-direction: column; align-items: center; gap: 0.1rem; padding: 0.5rem 0.25rem; border-radius: 0.6rem; border: 1px solid rgb(var(--vs-line)); background: rgb(var(--vs-surface-raised)); }
    .vs-net-stat--on { border-color: rgb(var(--vs-brand)); background: rgb(var(--vs-brand) / 0.06); }
    .vs-net-stat__n { font-size: 1.05rem; font-weight: 700; color: rgb(var(--vs-content)); line-height: 1.2; }
    .vs-net-stat__l { font-size: 0.7rem; color: rgb(var(--vs-text-muted)); text-align: center; line-height: 1.2; }
    .vs-net-av { width: 2.25rem !important; height: 2.25rem !important; border-radius: 999px; font-size: 0.75rem; flex-shrink: 0; }
    .vs-net-name { display: block; font-size: 0.875rem; font-weight: 600; line-height: 1.3; color: rgb(var(--vs-content)); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    .vs-net-name:hover { color: rgb(var(--vs-brand)); }
    .vs-net-ok { color: rgb(var(--vs-brand)); }
    .vs-net-connect { font-size: 0.8rem; }
  `],
})
export class NetworkTabComponent implements OnInit {
  private readonly network = inject(NetworkService);
  private readonly notify = inject(NotificationService);
  private readonly messaging = inject(MessagingService);
  private readonly router = inject(Router);
  /** A sitting judicial officer chooses an audience instead of being listed (moved here from My desk, 18 Dec 2026). */
  protected readonly judge = inject(AuthService).isJudicial;

  /** How many requests are waiting, for the tab badge. */
  readonly pending = output<number>();

  protected readonly home = signal<HomeNetwork | null>(null);
  protected readonly requests = signal<Connection[]>([]);
  protected readonly asked = signal<Set<string>>(new Set());
  protected readonly netTabs = [
    { key: 'connections', label: 'Connections' },
    { key: 'requests', label: 'Requests' },
    { key: 'sent', label: 'Sent' },
  ] as const;
  /** Which list of the My network card is open; requests open by themselves when any are waiting. */
  protected readonly open = signal<'connections' | 'requests' | 'sent' | null>(null);
  protected readonly mine = signal<ConnectionWithPerson[] | null>(null);
  protected readonly sent = signal<ConnectionWithPerson[] | null>(null);
  protected readonly busy = signal<string | null>(null);
  /** Up to eight people: same city first, then the newest members. */
  protected readonly suggestions = computed<DirectoryPerson[]>(() => {
    const h = this.home();
    return h ? [...h.nearby, ...h.recent].slice(0, 8) : [];
  });

  async ngOnInit(): Promise<void> {
    void firstValueFrom(this.network.home()).then((h) => this.home.set(h)).catch(() => undefined);
    void firstValueFrom(this.network.incomingRequests()).then((r) => {
      this.requests.set(r); this.pending.emit(r.length);
      if (r.length && this.open() === null) this.open.set('requests');
    }).catch(() => undefined);
    void firstValueFrom(this.network.myNetwork('accepted')).then((m) => this.mine.set(m)).catch(() => this.mine.set([]));
    void firstValueFrom(this.network.myNetwork('pending')).then((m) => this.sent.set(m)).catch(() => this.sent.set([]));
  }

  protected toggle(key: 'connections' | 'requests' | 'sent'): void {
    this.open.update((o) => (o === key ? null : key));
  }

  protected countOf(key: 'connections' | 'requests' | 'sent'): string {
    const list = key === 'requests' ? this.requests() : key === 'connections' ? this.mine() : this.sent();
    return list === null ? '…' : String(list.length);
  }

  protected initials(name: string): string {
    return name.split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase() || '?';
  }

  protected async answer(r: Connection, accept: boolean): Promise<void> {
    if (this.busy()) return;
    this.busy.set(r.id);
    try {
      await firstValueFrom(accept ? this.network.acceptConnection(r.id) : this.network.declineConnection(r.id));
      this.requests.update((list) => list.filter((x) => x.id !== r.id));
      this.pending.emit(this.requests().length);
      if (accept) {
        this.notify.success(`You and ${r.requester?.display_name ?? 'this member'} are now connected.`);
        void firstValueFrom(this.network.myNetwork('accepted')).then((m) => this.mine.set(m)).catch(() => undefined);
      }
    } catch { /* handled by the interceptor */ } finally { this.busy.set(null); }
  }

  protected async connect(p: DirectoryPerson): Promise<void> {
    if (this.busy()) return;
    this.busy.set(p.user_id);
    try {
      await firstValueFrom(this.network.connect(p.user_id));
      this.asked.update((s) => new Set(s).add(p.user_id));
      void firstValueFrom(this.network.myNetwork('pending')).then((m) => this.sent.set(m)).catch(() => undefined);
      this.notify.success(`Request sent to ${p.display_name}.`);
    } catch { /* handled */ } finally { this.busy.set(null); }
  }

  protected async message(userId: string): Promise<void> {
    if (this.busy()) return;
    this.busy.set(userId);
    try {
      const conv = await firstValueFrom(this.messaging.startDirect(userId));
      await this.router.navigate(['/app/messages'], { queryParams: { c: conv.id } });
    } catch { /* handled */ } finally { this.busy.set(null); }
  }

  protected async beFound(): Promise<void> {
    if (this.busy()) return;
    this.busy.set('discoverable');
    try {
      await firstValueFrom(this.network.setDiscoverable(true));
      this.home.update((h) => (h ? { ...h, discoverable: true } : h));
      this.notify.success('You are now listed. Colleagues in your city can find you.');
    } catch { /* handled */ } finally { this.busy.set(null); }
  }
}
