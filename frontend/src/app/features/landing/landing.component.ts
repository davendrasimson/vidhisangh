import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterLink } from '@angular/router';
import { MatIconModule } from '@angular/material/icon';

interface Feature {
  id: string;
  eyebrow: string;
  title: string;
  text: string;
  points: string[];
  image: string;
  alt: string;
}

interface Card {
  id?: string;
  icon: string;
  title: string;
  text: string;
}

/** Google Play listing; the link works once the app is published. */
const PLAY_URL = 'https://play.google.com/store/apps/details?id=com.vidhisangh.app';
/** App Store listing (approved 30 Nov 2026). */
const APP_STORE_URL = 'https://apps.apple.com/in/app/vidhisangh-legal-network/id6837590731';

/**
 * Public home page for visitors (signed-in members are sent to the app by
 * `landingGuard`). VidhiSangh is the fraternity's professional network and
 * nothing else (owner, 30 Dec 2026): people, groups, posts, messages and a
 * profile. No research, bare acts or practice tools are offered here. It is
 * never sold as a way for advocates to win clients (BCI Rule 36).
 */
import { PublicFooterComponent, PublicHeaderComponent } from '@shared/public-chrome/public-chrome.component';
import { countStep } from '@core/analytics/funnel';

@Component({
  selector: 'app-landing',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, MatIconModule, PublicFooterComponent],
  template: `
    <header class="topbar">
      <a routerLink="/" class="brand" aria-label="VidhiSangh home">
        <img src="/brand-mark.svg?v=4" alt="" width="34" height="34" /><span class="vs-wordmark">Vidhi<b>Sangh</b></span>
      </a>
      <nav aria-label="Sections">
        <a href="#network">My network</a>
        <a href="#groups">Groups</a>
        <a href="#post">Posts</a>
        <a href="#messages">Messages</a>
        <a href="#profile">Profile</a>
      </nav>
      <div class="auth">
        <a routerLink="/auth/register" class="join">Join now</a>
        <a routerLink="/auth/login" class="signin">Sign in</a>
      </div>
    </header>

    <main>
      <section class="hero">
        <div class="hero-copy">
          <p class="eyebrow">विधि संघ · the association of law</p>
          <h1>Welcome to India's legal fraternity</h1>
          <p class="lede">The free professional network for advocates, judges, legal researchers, law students, munshis, law firms and corporate legal teams. Connect with colleagues from your court, your bar and your city, and share what is happening where you practise.</p>
          <div class="cta">
            <a routerLink="/auth/register" class="btn primary">Join now — it's free</a>
            <a routerLink="/auth/login" class="btn ghost">Sign in</a>
          </div>
          <div class="stores">
            <a [href]="playUrl" target="_blank" rel="noopener" class="play">
              <mat-icon class="material-icons-outlined">android</mat-icon> Android app on Google Play
            </a>
            <a [href]="appStoreUrl" target="_blank" rel="noopener" class="play">
              <mat-icon class="material-icons-outlined">phone_iphone</mat-icon> iPhone and iPad app on the App Store
            </a>
          </div>
        </div>
        <div class="hero-shot">
          <div class="phone"><img src="/images/landing/01-feed.webp" alt="Posts from advocates in the VidhiSangh feed" width="540" height="960" /></div>
        </div>
      </section>

      <section class="who" aria-labelledby="who-title">
        <h2 id="who-title">One home for everyone who works in Indian law</h2>
        <ul class="chips">
          @for (r of roles; track r.label) {
            <li><mat-icon class="material-icons-outlined">{{ r.icon }}</mat-icon>{{ r.label }}</li>
          }
        </ul>
      </section>

      <section class="stats" aria-label="VidhiSangh at a glance">
        <div><strong>26 courts</strong><span>a group for the Supreme Court and for each of the 25 High Courts, ready for you to join</span></div>
        <div><strong>Free</strong><span>to join, to connect, to post and to message: no plans, no paywall for members</span></div>
        <div><strong>Web and app</strong><span>in your browser, on Android and on iPhone and iPad, with one account</span></div>
      </section>

      @for (f of features; track f.id; let odd = $odd) {
        <section class="feature" [class.flip]="odd" [id]="f.id">
          <div class="feature-copy">
            <p class="eyebrow">{{ f.eyebrow }}</p>
            <h2>{{ f.title }}</h2>
            <p>{{ f.text }}</p>
            <ul>
              @for (p of f.points; track p) {
                <li><mat-icon class="material-icons-outlined">check_circle</mat-icon>{{ p }}</li>
              }
            </ul>
          </div>
          <div class="phone small"><img [src]="f.image" [alt]="f.alt" width="540" height="960" loading="lazy" /></div>
        </section>
      }

      <section class="band" id="post" aria-labelledby="post-title">
        <p class="eyebrow">Posts</p>
        <h2 id="post-title">Share what is happening at your bar</h2>
        <p class="intro">A network is worth what its members put into it, and a post can be two lines. If you are not sure how to begin, the app offers a first line for each of these.</p>
        <ul class="cards">
          @for (c of ideas; track c.title) {
            <li><mat-icon class="material-icons-outlined">{{ c.icon }}</mat-icon><h3>{{ c.title }}</h3><p>{{ c.text }}</p></li>
          }
        </ul>
        <p class="note">Add photos or a link. Colleagues can react, comment and repost, and you can save a post to read later.</p>
      </section>

      <section class="band" aria-labelledby="touch-title">
        <p class="eyebrow">Messages and profile</p>
        <h2 id="touch-title">Stay in touch, and be easy to find</h2>
        <ul class="cards">
          @for (c of more; track c.title) {
            <li [id]="c.id ?? null"><mat-icon class="material-icons-outlined">{{ c.icon }}</mat-icon><h3>{{ c.title }}</h3><p>{{ c.text }}</p></li>
          }
        </ul>
      </section>

      <section class="trust">
        <mat-icon class="material-icons-outlined">verified_user</mat-icon>
        <div>
          <h2>Private by design</h2>
          <p>Your data is encrypted in transit and at rest and handled under the Digital Personal Data Protection Act, 2023. You choose who sees your profile, and you can download your data or delete your account at any time.</p>
        </div>
        <a routerLink="/trust">How we protect your data →</a>
      </section>

      <section class="final">
        <h2>Join your colleagues on VidhiSangh</h2>
        <p>Create your profile, connect with colleagues from your court and write your first post. Free for every member of the legal fraternity.</p>
        <div class="cta">
          <a routerLink="/auth/register" class="btn primary">Join now — it's free</a>
          <a [href]="playUrl" target="_blank" rel="noopener" class="btn ghost">Android app</a>
          <a [href]="appStoreUrl" target="_blank" rel="noopener" class="btn ghost">iPhone app</a>
        </div>
      </section>
    </main>

    <vs-public-footer />
  `,
  styles: [`
    :host { display: block; min-height: 100vh; background: rgb(var(--vs-surface)); color: rgb(var(--vs-content)); }
    a { text-decoration: none; }
    .topbar { position: sticky; z-index: 10; inset: 0 0 auto; display: flex; align-items: center; gap: 1.5rem; padding: .75rem max(1rem, calc((100vw - 1160px) / 2)); background: rgb(var(--vs-surface-raised) / .92); backdrop-filter: blur(10px); border-bottom: 1px solid rgb(var(--vs-line)); }
    .brand { display: flex; align-items: center; gap: .55rem; color: rgb(var(--vs-content)); font-family: var(--vs-font-display); font-size: 1.3rem; font-weight: 700; }
    .topbar nav { display: flex; gap: 1.25rem; } .topbar nav a { color: rgb(var(--vs-text-muted)); font-size: .9rem; font-weight: 500; } .topbar nav a:hover { color: rgb(var(--vs-content)); }
    .auth { display: flex; align-items: center; gap: .5rem; margin-left: auto; }
    .join { padding: .7rem 1.4rem; border-radius: 999px; color: #fff; background: linear-gradient(135deg, #215dcc, #4934b8); font-weight: 700; font-size: .98rem; box-shadow: 0 8px 20px -8px rgb(33 93 204 / .7); }
    .join:hover { filter: brightness(1.08); }
    .signin { padding: .62rem 1.3rem; border-radius: 999px; border: 2px solid #215dcc; color: #215dcc; font-weight: 700; font-size: .98rem; }
    .signin:hover { background: rgb(33 93 204 / .08); }
    main { overflow-x: hidden; }
    .hero { display: grid; grid-template-columns: 1.1fr .9fr; align-items: center; gap: 2rem; padding: 4rem max(1rem, calc((100vw - 1160px) / 2)) 3rem; color: #fff; background: linear-gradient(160deg, #173b7a 0%, #215dcc 55%, #4934b8 100%); }
    .eyebrow { margin: 0 0 .75rem; color: #f4c86a; font-size: .8rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; }
    h1 { margin: 0; font-family: var(--vs-font-display); font-size: clamp(2.3rem, 5vw, 3.9rem); line-height: 1.05; }
    .lede { max-width: 560px; margin: 1.25rem 0 0; color: rgb(255 255 255 / .85); font-size: 1.15rem; line-height: 1.6; }
    .cta { display: flex; flex-wrap: wrap; gap: .75rem; margin-top: 2rem; }
    .btn { display: inline-flex; align-items: center; justify-content: center; min-width: 11rem; padding: 1rem 2rem; border-radius: 999px; font-weight: 700; font-size: 1.1rem; }
    .btn.primary { color: #173b7a; background: #f4c86a; box-shadow: 0 12px 28px -10px rgb(0 0 0 / .45); } .btn.primary:hover { background: #f7d48a; transform: translateY(-1px); }
    .btn.ghost { color: #fff; border: 2px solid #fff; background: rgb(255 255 255 / .08); } .btn.ghost:hover { background: rgb(255 255 255 / .18); }
    .stores { display: flex; flex-wrap: wrap; gap: .4rem 1.5rem; margin-top: 1.25rem; }
    .play { display: inline-flex; align-items: center; gap: .4rem; color: rgb(255 255 255 / .85); font-size: .92rem; } .play:hover { color: #fff; text-decoration: underline; }
    .hero-shot { display: flex; justify-content: center; }
    .phone { width: min(300px, 70vw); padding: 10px; border-radius: 36px; background: #0d1530; box-shadow: 0 30px 70px rgb(0 0 0 / .35); }
    .phone img { display: block; width: 100%; height: auto; border-radius: 28px; }
    .phone.small { width: min(260px, 66vw); }
    .who { padding: 3.5rem max(1rem, calc((100vw - 1160px) / 2)) 1rem; text-align: center; }
    .who h2, .final h2 { margin: 0; font-family: var(--vs-font-display); font-size: clamp(1.6rem, 3.2vw, 2.3rem); }
    .chips { display: flex; flex-wrap: wrap; justify-content: center; gap: .6rem; margin: 1.75rem 0 0; padding: 0; list-style: none; }
    .chips li { display: inline-flex; align-items: center; gap: .4rem; padding: .55rem 1rem; border: 1px solid rgb(var(--vs-line)); border-radius: 999px; background: rgb(var(--vs-surface-raised)); font-size: .92rem; font-weight: 500; }
    .chips mat-icon { width: 20px; height: 20px; font-size: 20px; color: #215dcc; }
    .stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 1rem; width: min(1160px, calc(100% - 2rem)); margin: 2.5rem auto; }
    .stats div { padding: 1.5rem; border-radius: 16px; background: rgb(var(--vs-surface-raised)); border: 1px solid rgb(var(--vs-line)); }
    .stats strong { display: block; font-family: var(--vs-font-display); font-size: 2.2rem; color: #215dcc; } .stats span { color: rgb(var(--vs-text-muted)); line-height: 1.5; }
    .feature { display: grid; grid-template-columns: 1.2fr .8fr; align-items: center; gap: 3rem; width: min(1160px, calc(100% - 2rem)); margin: 0 auto; padding: 3rem 0; border-top: 1px solid rgb(var(--vs-line)); scroll-margin-top: 70px; }
    .feature .phone { justify-self: center; }
    .feature.flip .feature-copy { order: 2; }
    .feature h2 { margin: 0; font-family: var(--vs-font-display); font-size: clamp(1.6rem, 3vw, 2.2rem); line-height: 1.15; }
    .feature .eyebrow { color: #215dcc; }
    .feature p { color: rgb(var(--vs-text-muted)); font-size: 1.05rem; line-height: 1.65; }
    .feature ul { display: grid; gap: .6rem; margin: 1.25rem 0 0; padding: 0; list-style: none; }
    .feature li { display: flex; gap: .55rem; align-items: flex-start; line-height: 1.45; }
    .feature li mat-icon { flex: none; width: 20px; height: 20px; font-size: 20px; color: rgb(var(--vs-success)); }
    .band { width: min(1160px, calc(100% - 2rem)); margin: 0 auto; padding: 3rem 0; border-top: 1px solid rgb(var(--vs-line)); scroll-margin-top: 70px; }
    .band .eyebrow { color: #215dcc; }
    .band h2 { margin: 0; font-family: var(--vs-font-display); font-size: clamp(1.6rem, 3vw, 2.2rem); line-height: 1.15; }
    .band .intro, .band .note { max-width: 720px; color: rgb(var(--vs-text-muted)); font-size: 1.05rem; line-height: 1.65; }
    .band .note { margin: 1.5rem 0 0; font-size: .98rem; }
    .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 1rem; margin: 1.75rem 0 0; padding: 0; list-style: none; }
    .cards li { padding: 1.25rem; border: 1px solid rgb(var(--vs-line)); border-radius: 16px; background: rgb(var(--vs-surface-raised)); scroll-margin-top: 80px; }
    .cards mat-icon { width: 28px; height: 28px; font-size: 28px; color: #215dcc; }
    .cards h3 { margin: .6rem 0 0; font-size: 1.05rem; }
    .cards p { margin: .35rem 0 0; color: rgb(var(--vs-text-muted)); line-height: 1.55; }
    .trust { display: grid; grid-template-columns: auto 1fr auto; align-items: center; gap: 1.25rem; width: min(1160px, calc(100% - 2rem)); margin: 2rem auto; padding: 1.5rem; border-radius: 16px; background: rgb(var(--vs-surface-sunken)); border: 1px solid rgb(var(--vs-line)); }
    .trust > mat-icon { width: 36px; height: 36px; font-size: 36px; color: rgb(var(--vs-success)); }
    .trust h2 { margin: 0; font-size: 1.2rem; } .trust p { margin: .3rem 0 0; color: rgb(var(--vs-text-muted)); line-height: 1.55; } .trust a { color: #215dcc; font-weight: 600; white-space: nowrap; }
    .final { margin-top: 3rem; padding: 4rem 1rem; text-align: center; color: #fff; background: linear-gradient(160deg, #173b7a 0%, #215dcc 55%, #4934b8 100%); }
    .final p { margin: .9rem 0 0; color: rgb(255 255 255 / .85); font-size: 1.1rem; } .final .cta { justify-content: center; }
    footer { display: flex; flex-wrap: wrap; align-items: center; gap: 1rem 2rem; padding: 2rem max(1rem, calc((100vw - 1160px) / 2)); color: rgb(var(--vs-text-muted)); font-size: .85rem; }
    .foot-brand { display: flex; align-items: center; gap: .45rem; color: rgb(var(--vs-content)); font-weight: 700; }
    footer nav { display: flex; flex-wrap: wrap; gap: 1.25rem; } footer nav a { color: rgb(var(--vs-text-muted)); } footer nav a:hover { color: rgb(var(--vs-content)); }
    footer p { flex-basis: 100%; margin: 0; }
    @media (max-width: 860px) {
      .topbar { gap: .75rem; } .topbar nav { display: none; }
      .brand span { font-size: 1.1rem; }
      .join { padding: .55rem 1rem; font-size: .9rem; } .signin { padding: .48rem .95rem; font-size: .9rem; }
      .cta .btn { flex: 1 1 100%; }
      .hero { grid-template-columns: 1fr; padding-top: 2.5rem; text-align: left; }
      .stats { grid-template-columns: 1fr; }
      .feature { grid-template-columns: 1fr; gap: 1.5rem; } .feature.flip .feature-copy { order: 0; }
      .trust { grid-template-columns: 1fr; }
    }
  `],
})
export class LandingComponent {
  protected readonly playUrl = PLAY_URL;
  protected readonly appStoreUrl = APP_STORE_URL;

  constructor() {
    countStep('landing_view');  // a no-op while prerendering
  }

  protected readonly roles = [
    { icon: 'gavel', label: 'Advocates and Senior Advocates' },
    { icon: 'account_balance', label: 'Judicial officers' },
    { icon: 'menu_book', label: 'Legal researchers and academics' },
    { icon: 'school', label: 'Law students' },
    { icon: 'badge', label: 'Munshis and court clerks' },
    { icon: 'apartment', label: 'Law firms and chambers' },
    { icon: 'business_center', label: 'Corporate legal teams' },
    { icon: 'handshake', label: 'Arbitrators and mediators' },
  ];

  protected readonly features: Feature[] = [
    {
      id: 'network', eyebrow: 'My network', title: 'Find colleagues from your court, your bar and your city',
      text: 'Say where you practise, and VidhiSangh shows you the members near you: seniors, peers and juniors. Send a connection request, or follow someone whose posts you want to read.',
      points: ['Colleagues in your city, shown first', 'Accept a connection request straight from its email, without signing in', 'Follow a member to see their posts without connecting'],
      image: '/images/landing/03-people.webp', alt: 'Connection requests and advocates to connect with',
    },
    {
      id: 'groups', eyebrow: 'Groups', title: 'A group for every High Court, and for what you practise',
      text: 'The Supreme Court and each High Court has its own group, beside groups such as Ask a Senior, Law Students, Women in Law and Corporate & In-house Counsel. Start one for your bar association, chamber or law college batch.',
      points: ['Open groups anyone can join, and private groups where members are approved', 'Invite colleagues to a group with a link', 'Pages for law firms and chambers'],
      image: '/images/landing/04-groups.webp', alt: 'Groups for arbitration, criminal law and young advocates',
    },
  ];

  /** The same openings the app offers above the feed (`POST_IDEAS` in the feed component). */
  protected readonly ideas: Card[] = [
    { icon: 'waving_hand', title: 'Introduce yourself', text: 'Say who you are and where you practise. A short introduction is written for you to change or post as it is.' },
    { icon: 'help_outline', title: 'Ask colleagues', text: 'A point of procedure, how another court does things, a book worth reading: ask the people who know.' },
    { icon: 'emoji_events', title: 'Share a milestone', text: 'An enrolment, a designation, a publication, a first appearance in court. Let colleagues congratulate you.' },
    { icon: 'campaign', title: 'News from your bar', text: 'An election, a reference, a lecture, a cricket match: what is happening at your court this week.' },
    { icon: 'travel_explore', title: 'Find a colleague elsewhere', text: 'Looking for someone who practises in another city? Ask, and members there can message you or tag a colleague.' },
  ];

  protected readonly more: Card[] = [
    { id: 'messages', icon: 'chat', title: 'Private messages', text: 'Write to a member from their profile. Messages are delivered at once, and replies reach you as notifications.' },
    { id: 'profile', icon: 'account_circle', title: 'A profile made for law', text: 'Bar Council and enrolment, the courts where you appear, areas of practice, languages, education and publications. You choose who sees each part.' },
    { icon: 'qr_code_2', title: 'Digital visiting card', text: 'A QR code and a contact card made from your profile, to show when you meet someone in court.' },
    { icon: 'person_add', title: 'Invite your colleagues', text: 'Share your personal link with your chamber and your bar, and see how many joined through you.' },
  ];
}
