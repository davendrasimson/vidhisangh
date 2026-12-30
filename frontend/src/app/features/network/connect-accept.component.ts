import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { MatButtonModule } from '@angular/material/button';
import { environment } from '@env/environment';
import { AuthService } from '@core/auth/auth.service';
import { problemMessage } from '@core/http/problem-message';
import { PublicFooterComponent, PublicHeaderComponent } from '@shared/public-chrome/public-chrome.component';

interface AcceptLink {
  status: 'pending' | 'accepted' | 'declined';
  requester: { user_id: string; display_name: string; headline: string | null; city: string | null; is_verified: boolean } | null;
  requester_name: string;
  message: string | null;
  addressee_first_name: string;
  sent_at: string;
}

/**
 * /connect/:token — the Accept button in a connection-request email (and in the Daily brief).
 * Shows who is asking; one tap accepts, signed in or not (the token is the authorisation).
 * Not automatic on page load: mail scanners open links before people do.
 */
@Component({
  selector: 'app-connect-accept',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, MatButtonModule, PublicHeaderComponent, PublicFooterComponent],
  template: `
    <vs-public-header />
    <main class="min-h-[60vh] grid place-items-center px-4 py-12 bg-surface-sunken">
      <section class="w-full max-w-md rounded-card border border-line bg-surface-raised p-6 text-center shadow-card">
        @if (link(); as l) {
          @if (l.status === 'accepted') {
            <p class="text-xs font-bold uppercase tracking-wide text-success">Connected</p>
            <h1 class="text-2xl font-bold text-content mt-1">You and {{ l.requester_name }} are now connected</h1>
            <p class="mt-2 text-content-muted">You will see each other's posts, and you can message each other in the app.</p>
            @if (auth.user()) {
              <a mat-flat-button color="primary" class="mt-5 w-full h-11" [routerLink]="personLink(l)">See {{ firstName(l.requester_name) }}'s profile</a>
            } @else {
              <a mat-flat-button color="primary" class="mt-5 w-full h-11" routerLink="/auth/login" [queryParams]="{ returnUrl: personLink(l) }">Sign in to say hello</a>
            }
            <a mat-button class="mt-2 w-full" routerLink="/app/people">More people to connect with</a>
          } @else {
            <p class="text-xs font-bold uppercase tracking-wide text-brand">Connection request</p>
            <span class="vs-avatar-lg mx-auto mt-3">{{ initials(l.requester_name) }}</span>
            <h1 class="text-2xl font-bold text-content mt-3">{{ l.requester_name }} @if (l.requester?.is_verified) { <span class="text-brand text-base" title="Verified">✓</span> }</h1>
            @if (describe(l); as d) { <p class="mt-1 text-content-muted">{{ d }}</p> }
            <p class="mt-3 text-content">Hello {{ l.addressee_first_name }}, {{ firstName(l.requester_name) }} would like to connect with you on VidhiSangh.</p>
            @if (l.message) { <blockquote class="mt-3 rounded-lg bg-surface-sunken px-4 py-3 text-sm text-content-muted italic">“{{ l.message }}”</blockquote> }
            @if (error()) { <p role="alert" class="mt-3 text-danger text-sm">{{ error() }}</p> }
            <button mat-flat-button color="primary" class="mt-5 w-full h-11" [disabled]="busy()" (click)="accept()">{{ busy() ? 'Connecting…' : 'Accept' }}</button>
            <a mat-button class="mt-2 w-full" routerLink="/app/people">Not now — see all requests in the app</a>
          }
        } @else if (gone()) {
          <h1 class="text-2xl font-bold text-content">{{ gone() }}</h1>
          <p class="mt-2 text-content-muted">Your connection requests are under My network in the app.</p>
          <a mat-flat-button color="primary" class="mt-5" routerLink="/app/people">Open My network</a>
        } @else {
          <p class="text-content-muted">Loading…</p>
        }
      </section>
    </main>
    <vs-public-footer />
  `,
})
export class ConnectAcceptComponent implements OnInit {
  protected readonly auth = inject(AuthService);
  private readonly http = inject(HttpClient);
  private readonly token = inject(ActivatedRoute).snapshot.paramMap.get('token') ?? '';
  protected readonly link = signal<AcceptLink | null>(null);
  protected readonly gone = signal<string | null>(null);
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);

  private get url(): string {
    return `${environment.apiBaseUrl}/network/connect/${encodeURIComponent(this.token)}`;
  }

  async ngOnInit(): Promise<void> {
    if (typeof window === 'undefined') return;  // not prerendered: each token is different
    try {
      this.link.set(await firstValueFrom(this.http.get<AcceptLink>(this.url)));
    } catch (err) {
      const status = (err as { status?: number } | null)?.status;
      this.gone.set(status === 409 ? 'This request has already been answered' : 'This link is no longer valid');
    }
  }

  protected async accept(): Promise<void> {
    this.busy.set(true);
    this.error.set(null);
    try {
      this.link.set(await firstValueFrom(this.http.post<AcceptLink>(`${this.url}/accept`, {})));
    } catch (err) {
      this.error.set(problemMessage(err, 'That did not go through. Please try again.'));
    } finally {
      this.busy.set(false);
    }
  }

  protected describe(l: AcceptLink): string {
    return [l.requester?.headline, l.requester?.city].filter(Boolean).join(' · ');
  }

  protected personLink(l: AcceptLink): string {
    return l.requester ? `/app/people/${l.requester.user_id}` : '/app/people';
  }

  protected firstName(name: string): string {
    return name.trim().split(/\s+/)[0] || name;
  }

  protected initials(name: string): string {
    return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join('');
  }
}
