import { ChangeDetectionStrategy, Component } from '@angular/core';
import { RouterLink } from '@angular/router';

import { WHATSAPP_LINK, WHATSAPP_NUMBER } from '@core/contact';

import { PublicFooterComponent, PublicHeaderComponent } from '@shared/public-chrome/public-chrome.component';

@Component({
  selector: 'app-about',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, PublicHeaderComponent, PublicFooterComponent],
  template: `
    <div class="page">
      <vs-public-header />

      <main>
        <p class="eyebrow">About us</p>
        <h1>VidhiSangh — विधि संघ, the association of law</h1>
        <p class="lede">VidhiSangh is the free professional network for India's legal fraternity. One place for
          advocates, judges, legal researchers, law teachers, law students, munshis, law firms and in-house legal
          teams to find each other, stay in touch and share what is happening at their courts.</p>

        <section>
          <h2>What VidhiSangh offers</h2>
          <ul>
            <li><strong>Your network.</strong> Find colleagues from your court, your bar and your city. Connect
              with them, or follow members whose posts you want to read.</li>
            <li><strong>Groups.</strong> A group for the Supreme Court and for every High Court, groups such as Ask a
              Senior, Law Students and Women in Law, and groups you start yourself for a bar association, a chamber or
              a law college batch.</li>
            <li><strong>Posts.</strong> A feed where members introduce themselves, ask colleagues a question, share a
              milestone, pass on news from their bar or look for a colleague in another city.</li>
            <li><strong>Messages.</strong> Private messages between members.</li>
            <li><strong>A professional profile.</strong> Made for law: Bar Council and enrolment, courts, areas of
              practice, education and publications. You choose who sees each part.</li>
          </ul>
          <p>VidhiSangh is a network and nothing else: it is free, and it does not advertise or solicit work for
            advocates.</p>
        </section>

        <section class="company">
          <h2>Who builds it</h2>
          <p><strong>VidhiSangh is developed and managed by Simson Softwares Private Limited.</strong> Simson Softwares
            builds and runs the platform, its website and its Android and iOS apps, and is responsible for the
            service and the data it holds, as described in the <a routerLink="/privacy">privacy notice</a> and
            <a routerLink="/terms">terms of service</a>.</p>
        </section>

        <section>
          <h2>Contact</h2>
          <p>WhatsApp: <a [href]="whatsappLink" target="_blank" rel="noopener">{{ whatsappNumber }}</a></p>
          <p>Questions, complaints and data requests: <a href="mailto:grievance@vidhisangh.com">grievance@vidhisangh.com</a>.
            For help using the product, see the <a routerLink="/help">help centre</a>. Our security and privacy
            controls are summarised on the <a routerLink="/trust">trust page</a>.</p>
        </section>

        <p class="actions"><a routerLink="/auth/register" class="join">Join VidhiSangh free</a></p>
      </main>
      <vs-public-footer />
    </div>
  `,
  styles: [`
    :host { display: block; min-height: 100vh; background: rgb(var(--vs-surface)); color: rgb(var(--vs-content)); }
    main { width: min(860px, calc(100% - 2rem)); margin: 0 auto; padding: 3rem 0 4rem; line-height: 1.7; }
    .eyebrow { margin: 0 0 .5rem; color: rgb(var(--vs-brand)); font-size: .75rem; font-weight: 800; letter-spacing: .14em; text-transform: uppercase; }
    h1 { margin: 0; font-family: var(--vs-font-display); font-size: clamp(2rem, 5vw, 3rem); line-height: 1.1; }
    .lede { margin: 1.25rem 0 0; color: rgb(var(--vs-text-muted)); font-size: 1.1rem; }
    section { margin-top: 2.25rem; } h2 { margin: 0 0 .6rem; font-size: 1.3rem; }
    ul { margin: 0; padding-left: 1.2rem; } li { margin-bottom: .6rem; }
    a { color: rgb(var(--vs-brand)); }
    .company { padding: 1.25rem 1.5rem; border-radius: 16px; border: 1px solid rgb(var(--vs-line)); background: rgb(var(--vs-surface-raised)); }
    .company p { margin: 0; }
    .actions { margin-top: 2.5rem; }
    .join { display: inline-block; padding: .75rem 1.4rem; border-radius: 999px; color: #fff; background: linear-gradient(135deg, #215dcc, #4934b8); font-weight: 700; text-decoration: none; }
    @media (max-width: 600px) { nav a:not(:last-child) { display: none; } }
  `],
})
export class AboutComponent {
  protected readonly whatsappNumber = WHATSAPP_NUMBER;
  protected readonly whatsappLink = WHATSAPP_LINK;
}
