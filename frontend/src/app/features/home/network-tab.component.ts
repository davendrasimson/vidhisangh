import { ChangeDetectionStrategy, Component, OnInit, computed, inject, output, signal } from '@angular/core';
import { DecimalPipe } from '@angular/common';
import { RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { AuthService } from '@core/auth/auth.service';
import { NetworkService } from '@core/services/network.service';
import { NotificationService } from '@core/services/notification.service';
import { Connection, DirectoryPerson, HomeNetwork } from '@core/models/network.models';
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
    <div class="space-y-4">
      @if (requests().length) {
        <section class="rounded-card bg-surface-raised border border-line shadow-card p-4" aria-labelledby="req-title">
          <h2 id="req-title" class="font-semibold text-content flex items-center gap-2 mb-1">
            <mat-icon class="material-icons-outlined text-brand">person_add</mat-icon>
            {{ requests().length === 1 ? 'One advocate wants to connect' : requests().length + ' advocates want to connect' }}
          </h2>
          <ul class="divide-y divide-line" aria-label="Connection requests">
            @for (r of requests(); track r.id) {
              <li class="py-2 flex items-center gap-3">
                <a [routerLink]="['/app/people', r.requester_id]" class="shrink-0">
                  @if (r.requester?.avatar_url) { <img [src]="r.requester!.avatar_url" alt="" class="w-10 h-10 rounded-full object-cover" /> }
                  @else { <span class="vs-avatar-sm w-10 h-10 text-sm">{{ initials(r.requester?.display_name || '?') }}</span> }
                </a>
                <div class="min-w-0 flex-1">
                  <a [routerLink]="['/app/people', r.requester_id]" class="font-medium text-content hover:text-brand flex items-center gap-1">
                    {{ r.requester?.display_name || 'A member' }}
                    @if (r.requester?.is_verified) { <mat-icon class="material-icons-outlined text-brand" style="font-size:16px;height:16px;width:16px">verified</mat-icon> }
                  </a>
                  <p class="text-xs text-content-muted truncate">{{ r.requester?.headline || 'Legal professional' }}@if (r.requester?.city) { · {{ r.requester!.city }} }</p>
                  @if (r.message) { <p class="text-xs text-content mt-0.5 line-clamp-2">“{{ r.message }}”</p> }
                </div>
                <div class="flex items-center gap-1 shrink-0">
                  <button mat-flat-button color="primary" class="vs-btn-compact" [disabled]="busy() === r.id" (click)="answer(r, true)">Accept</button>
                  <button mat-button class="vs-btn-compact" [disabled]="busy() === r.id" (click)="answer(r, false)">Ignore</button>
                </div>
              </li>
            }
          </ul>
        </section>
      }

      @if (home(); as h) {
        <section class="rounded-card bg-surface-raised border border-line shadow-card p-4" aria-labelledby="people-title">
          <div class="flex items-center justify-between gap-3 mb-1">
            <h2 id="people-title" class="font-semibold text-content flex items-center gap-2">
              <mat-icon class="material-icons-outlined text-brand">groups</mat-icon>
              {{ h.nearby.length ? 'Colleagues in ' + h.city : 'New on VidhiSangh' }}
            </h2>
            <a routerLink="/app/people" class="text-sm text-brand">All people →</a>
          </div>
          <p class="text-sm text-content-muted mb-2">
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
                <li class="py-2 flex items-center gap-3">
                  <a [routerLink]="['/app/people', p.user_id]" class="shrink-0">
                    @if (p.avatar_url) { <img [src]="p.avatar_url" alt="" class="w-10 h-10 rounded-full object-cover" /> }
                    @else { <span class="vs-avatar-sm w-10 h-10 text-sm">{{ initials(p.display_name) }}</span> }
                  </a>
                  <div class="min-w-0 flex-1">
                    <a [routerLink]="['/app/people', p.user_id]" class="font-medium text-content hover:text-brand flex items-center gap-1">{{ p.display_name }}
                      @if (p.is_verified) { <mat-icon class="material-icons-outlined text-brand" style="font-size:16px;height:16px;width:16px">verified</mat-icon> }
                    </a>
                    <p class="text-xs text-content-muted truncate">{{ p.headline || 'Legal professional' }}@if (p.city && p.city !== h.city) { · {{ p.city }} }</p>
                  </div>
                  @if (asked().has(p.user_id) || p.connection_status === 'pending_out') {
                    <span class="text-xs text-content-muted shrink-0">Requested</span>
                  } @else if (p.connection_status === 'connected') {
                    <span class="text-xs text-content-muted shrink-0">Connected</span>
                  } @else {
                    <button mat-stroked-button class="vs-btn-compact shrink-0" [disabled]="busy() === p.user_id" (click)="connect(p)"><mat-icon class="material-icons-outlined">person_add</mat-icon> Connect</button>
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
})
export class NetworkTabComponent implements OnInit {
  private readonly network = inject(NetworkService);
  private readonly notify = inject(NotificationService);
  /** A sitting judicial officer chooses an audience instead of being listed (moved here from My desk, 18 Dec 2026). */
  protected readonly judge = inject(AuthService).isJudicial;

  /** How many requests are waiting, for the tab badge. */
  readonly pending = output<number>();

  protected readonly home = signal<HomeNetwork | null>(null);
  protected readonly requests = signal<Connection[]>([]);
  protected readonly asked = signal<Set<string>>(new Set());
  protected readonly busy = signal<string | null>(null);
  /** Up to eight people: same city first, then the newest members. */
  protected readonly suggestions = computed<DirectoryPerson[]>(() => {
    const h = this.home();
    return h ? [...h.nearby, ...h.recent].slice(0, 8) : [];
  });

  async ngOnInit(): Promise<void> {
    void firstValueFrom(this.network.home()).then((h) => this.home.set(h)).catch(() => undefined);
    void firstValueFrom(this.network.incomingRequests()).then((r) => { this.requests.set(r); this.pending.emit(r.length); }).catch(() => undefined);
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
      if (accept) this.notify.success(`You and ${r.requester?.display_name ?? 'this member'} are now connected.`);
    } catch { /* handled by the interceptor */ } finally { this.busy.set(null); }
  }

  protected async connect(p: DirectoryPerson): Promise<void> {
    if (this.busy()) return;
    this.busy.set(p.user_id);
    try {
      await firstValueFrom(this.network.connect(p.user_id));
      this.asked.update((s) => new Set(s).add(p.user_id));
      this.notify.success(`Request sent to ${p.display_name}.`);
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
