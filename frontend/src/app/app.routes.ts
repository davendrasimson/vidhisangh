import { networkOnly } from '@core/product/network-only';
import { Routes } from '@angular/router';
import { authGuard } from '@core/guards/auth.guard';
import { landingGuard } from '@core/guards/landing.guard';
// Practice screens ask the same permission as the menu item that leads to them: a typed or shared link
// to a screen the member's role does not include used to open it and sit on "Loading…" for ever.
import { anyPermissionGuard, permissionGuard } from '@core/guards/permission.guard';

/**
 * Top-level routing. Feature areas are lazy-loaded so the initial bundle stays
 * small; each maps to a functional module on the roadmap. Authenticated areas
 * sit under the app shell behind `authGuard`.
 */
export const routes: Routes = [
  {
    // Public home page for visitors; members and the mobile app go to the dashboard.
    path: '',
    pathMatch: 'full',
    canActivate: [landingGuard],
    data: { seo: { title: "VidhiSangh — Free professional network for India's legal fraternity", description: 'The free professional network for advocates, judges, legal researchers, law students, munshis, law firms and corporate legal teams in India. Connect with colleagues from your court, bar and city, join the group for your High Court, post and message.' } },
    loadComponent: () => import('@features/landing/landing.component').then((m) => m.LandingComponent),
  },
  {
    path: 'help',
    // publicChrome: the site header and footer (the in-app /app/help has the app's own).
    data: { publicChrome: true, seo: { title: 'Help centre — VidhiSangh', description: 'How to use VidhiSangh: your professional profile, connecting with colleagues, groups, posting and private messages.' } },
    loadComponent: () => import('@features/help/help-center.component').then(m => m.HelpCenterComponent),
  },

  {
    path: 'auth',
    loadChildren: () => import('@features/auth/auth.routes').then((m) => m.AUTH_ROUTES),
  },

  {
    // Public legal documents (DPDP s.5 notice; Terms with the DPA schedule).
    path: 'privacy',
    data: { seo: { title: 'Privacy notice — VidhiSangh', description: 'How VidhiSangh collects, uses and protects personal data under the Digital Personal Data Protection Act, 2023, and how to exercise your rights.' } },
    loadComponent: () =>
      import('@features/legal/privacy-notice.component').then((m) => m.PrivacyNoticeComponent),
  },
  {
    path: 'terms',
    data: { seo: { title: 'Terms of service — VidhiSangh', description: 'The terms for using VidhiSangh, the professional network for the Indian legal fraternity.' } },
    loadComponent: () => import('@features/legal/terms.component').then((m) => m.TermsComponent),
  },
  {
    path: 'join/:code',
    data: { seo: { title: 'Join a group on VidhiSangh', description: 'An invitation to a group on VidhiSangh, the professional network for India\'s legal fraternity.' } },
    loadComponent: () => import('@features/groups/join-group.component').then(m => m.JoinGroupComponent),
  },
  {
    path: 'unsubscribe/:token',
    loadComponent: () => import('@features/outreach/unsubscribe.component').then(m => m.UnsubscribeComponent),
  },
  {
    // The Accept button in a connection-request email: who is asking, one tap connects (no sign-in needed).
    path: 'connect/:token',
    loadComponent: () => import('@features/network/connect-accept.component').then(m => m.ConnectAcceptComponent),
  },
  {
    path: 'about',
    data: { seo: { title: 'About us — VidhiSangh', description: 'VidhiSangh is the free professional network for India\'s legal fraternity: advocates, judges, legal researchers, law students, munshis and law firms. Developed and managed by Simson Softwares Private Limited.' } },
    loadComponent: () => import('@features/legal/about.component').then((m) => m.AboutComponent),
  },
  {
    path: 'trust',
    data: { seo: { title: 'Trust and security — VidhiSangh', description: 'Security and privacy controls at VidhiSangh: OWASP Top 10 review, DPDP Act 2023 controls, encryption and tenant isolation.' } },
    loadComponent: () =>
      import('@features/legal/compliance-status.component').then((m) => m.ComplianceStatusComponent),
  },

  {
    // Public, login-free KYC form a client reaches from the tokenised link.
    path: 'kyc/:token',
    loadComponent: () =>
      import('@features/clients/kyc-form.component').then((m) => m.KycFormComponent),
  },

  {
    // Public, login-free client portal (magic-link token).
    path: 'portal/:token',
    loadComponent: () =>
      import('@features/portal/client-portal.component').then((m) => m.ClientPortalComponent),
  },
  {
    path: 'pay/:token',
    loadComponent: () =>
      import('@features/billing/public-invoice.component').then((m) => m.PublicInvoiceComponent),
  },
  {
    path: 'verify/invoice/:code',
    loadComponent: () =>
      import('@features/billing/invoice-verification.component').then((m) => m.InvoiceVerificationComponent),
  },
  {
    path: 'esign/:token',
    loadComponent: () =>
      import('@features/documents/public-sign.component').then((m) => m.PublicSignComponent),
  },
  {
    path: 'platform-admin',
    canActivate: [authGuard],
    loadComponent: () =>
      import('@features/platform-admin/platform-admin.component').then((m) => m.PlatformAdminComponent),
  },

  {
    path: 'app',
    canActivate: [authGuard],
    loadComponent: () =>
      import('./layout/shell/shell.component').then((m) => m.ShellComponent),
    children: networkOnly([
      { path: 'help', loadComponent: () => import('@features/help/help-center.component').then(m => m.HelpCenterComponent) },
      {
        // Home: For you (feed) · Network · My desk (the former dashboard). 17 Dec 2026.
        path: 'dashboard',
        loadComponent: () =>
          import('@features/home/home.component').then((m) => m.HomeComponent),
      },
      {
        path: 'profile',
        loadComponent: () =>
          import('@features/profile/profile.component').then((m) => m.ProfileComponent),
      },
      {
        path: 'network',
        loadComponent: () =>
          import('@features/network/feed.component').then((m) => m.FeedComponent),
      },
      {
        path: 'people',
        loadComponent: () =>
          import('@features/network/people.component').then((m) => m.PeopleComponent),
      },
      {
        path: 'people/:id',
        loadComponent: () =>
          import('@features/network/person.component').then((m) => m.PersonComponent),
      },
      {
        path: 'groups',
        loadComponent: () =>
          import('@features/groups/groups.component').then((m) => m.GroupsComponent),
      },
      {
        path: 'groups/:id',
        loadComponent: () =>
          import('@features/groups/group-detail.component').then((m) => m.GroupDetailComponent),
      },
      {
        path: 'messages',
        loadComponent: () =>
          import('@features/messaging/messages.component').then((m) => m.MessagesComponent),
      },
      {
        path: 'matters',
        canActivate: [permissionGuard('matter:read')],
        loadComponent: () =>
          import('@features/matters/matters.component').then((m) => m.MattersComponent),
      },
      {
        // Before `matters/:id` so "board" is not read as a matter id.
        path: 'matters/board',
        canActivate: [permissionGuard('matter:read')],
        loadComponent: () =>
          import('@features/matters/matter-board.component').then((m) => m.MatterBoardComponent),
      },
      {
        path: 'matters/:id',
        canActivate: [permissionGuard('matter:read')],
        loadComponent: () =>
          import('@features/matters/matter-detail.component').then((m) => m.MatterDetailComponent),
      },
      {
        path: 'documents',
        canActivate: [permissionGuard('document:read')],
        loadComponent: () =>
          import('@features/documents/documents.component').then((m) => m.DocumentsComponent),
      },
      {
        // The full-page word processor for one draft.
        path: 'documents/drafts/:id',
        canActivate: [permissionGuard('document:read')],
        loadComponent: () =>
          import('@features/documents/draft-editor.component').then((m) => m.DraftEditorComponent),
      },
      {
        path: 'matters/:id/portal',
        canActivate: [permissionGuard('client:read')],
        loadComponent: () =>
          import('@features/portal/matter-portal.component').then((m) => m.MatterPortalComponent),
      },
      {
        path: 'calendar',
        canActivate: [anyPermissionGuard('hearing:read', 'calendar:read')],
        loadComponent: () =>
          import('@features/calendar/calendar.component').then((m) => m.CalendarComponent),
      },
      {
        path: 'research',
        loadComponent: () =>
          import('@features/research/research.component').then((m) => m.ResearchComponent),
      },
      {
        // Before `research/:id` so "cite-check" is not read as a judgment id.
        path: 'research/cite-check',
        loadComponent: () =>
          import('@features/research/cite-check.component').then((m) => m.CiteCheckComponent),
      },
      {
        // Before `research/:id` so "case" is not read as a judgment id.
        path: 'research/case/:cnr',
        loadComponent: () =>
          import('@features/research/case-detail.component').then((m) => m.CaseDetailComponent),
      },
      {
        path: 'research/:id',
        loadComponent: () =>
          import('@features/research/judgment-detail.component').then((m) => m.JudgmentDetailComponent),
      },
      {
        path: 'news',
        loadComponent: () =>
          import('@features/news/news.component').then((m) => m.NewsComponent),
      },
      {
        // One Daily item to read and share (20 Dec 2026): ?item=section:bnss:365&day=2026-12-20
        path: 'daily/read',
        loadComponent: () =>
          import('@features/daily/daily-read.component').then((m) => m.DailyReadComponent),
      },
      {
        path: 'daily',
        loadComponent: () =>
          import('@features/daily/daily-brief.component').then((m) => m.DailyBriefComponent),
      },
      {
        // New Criminal Laws in 30 Days (22 Dec 2026): the course, then one page per day.
        path: 'course',
        loadComponent: () => import('@features/course/course.component').then((m) => m.CourseComponent),
      },
      {
        path: 'course/day/:day',
        loadComponent: () => import('@features/course/course-lesson.component').then((m) => m.CourseLessonComponent),
      },
      {
        path: 'payments',
        canActivate: [permissionGuard('invoice:read')],
        loadComponent: () =>
          import('@features/payments/payments.component').then((m) => m.PaymentsComponent),
      },
      {
        path: 'crm',
        canActivate: [permissionGuard('lead:read')],
        loadComponent: () =>
          import('@features/crm/crm.component').then((m) => m.CrmComponent),
      },
      {
        path: 'clients',
        canActivate: [permissionGuard('client:read')],
        loadComponent: () =>
          import('@features/clients/clients.component').then((m) => m.ClientsComponent),
      },
      {
        path: 'clients/:id',
        canActivate: [permissionGuard('client:read')],
        loadComponent: () =>
          import('@features/clients/client-detail.component').then((m) => m.ClientDetailComponent),
      },
      {
        path: 'crm/:id',
        canActivate: [permissionGuard('lead:read')],
        loadComponent: () =>
          import('@features/crm/lead-detail.component').then((m) => m.LeadDetailComponent),
      },
      {
        path: 'billing',
        canActivate: [anyPermissionGuard('invoice:read', 'timeentry:read')],
        loadComponent: () =>
          import('@features/billing/billing.component').then((m) => m.BillingComponent),
      },
      {
        path: 'billing/:id',
        canActivate: [permissionGuard('invoice:read')],
        loadComponent: () =>
          import('@features/billing/invoice-detail.component').then((m) => m.InvoiceDetailComponent),
      },
      {
        path: 'knowledge',
        loadComponent: () =>
          import('@features/knowledge/knowledge.component').then((m) => m.KnowledgeComponent),
      },
      {
        path: 'knowledge/reader',
        loadComponent: () =>
          import('@features/knowledge/act-reader.component').then((m) => m.ActReaderComponent),
      },
      {
        path: 'marketplace',
        loadComponent: () =>
          import('@features/marketplace/marketplace.component').then((m) => m.MarketplaceComponent),
      },
      {
        path: 'analytics',
        canActivate: [permissionGuard('analytics:view')],
        loadComponent: () =>
          import('@features/analytics/analytics.component').then((m) => m.AnalyticsComponent),
      },
      {
        // Platform admin inside the app for administrators (the server checks
        // is_superuser on every call; others see "access required").
        path: 'platform-admin',
        data: { embedded: true },
        loadComponent: () =>
          import('@features/platform-admin/platform-admin.component').then((m) => m.PlatformAdminComponent),
      },
      {
        path: 'settings',
        loadComponent: () =>
          import('@features/settings/settings-home.component').then(
            (m) => m.SettingsHomeComponent,
          ),
      },
      {
        path: 'settings/appearance',
        loadComponent: () =>
          import('@features/settings/appearance-settings.component').then(
            (m) => m.AppearanceSettingsComponent,
          ),
      },
      {
        path: 'settings/notifications',
        loadComponent: () =>
          import('@features/settings/notification-settings.component').then(
            (m) => m.NotificationSettingsComponent,
          ),
      },
      {
        path: 'settings/counsel-rates',
        canActivate: [permissionGuard('matter:read')],
        loadComponent: () =>
          import('@features/settings/counsel-rates.component').then((m) => m.CounselRatesComponent),
      },
      {
        path: 'settings/billing-branding',
        canActivate: [permissionGuard('tenant:manage')],
        loadComponent: () =>
          import('@features/settings/billing-branding.component').then((m) => m.BillingBrandingComponent),
      },
      {
        path: 'settings/security',
        loadComponent: () =>
          import('@features/settings/security-settings.component').then(
            (m) => m.SecuritySettingsComponent,
          ),
      },
      {
        // Privacy & data: export / delete my account, directory opt-out, org offboarding.
        path: 'settings/privacy',
        loadComponent: () =>
          import('@features/settings/privacy-settings.component').then(
            (m) => m.PrivacySettingsComponent,
          ),
      },
      {
        path: 'admin/feature-flags',
        canActivate: [permissionGuard('tenant:manage')],
        loadComponent: () =>
          import('@features/admin/feature-flags.component').then((m) => m.FeatureFlagsComponent),
      },
      {
        path: 'admin/subscription',
        loadComponent: () =>
          import('@features/admin/subscription.component').then((m) => m.SubscriptionComponent),
      },
      {
        path: 'admin/users',
        canActivate: [permissionGuard('user:read')],
        loadComponent: () =>
          import('@features/admin/users.component').then((m) => m.UsersComponent),
      },
      {
        path: 'admin/audit',
        canActivate: [permissionGuard('audit:read')],
        loadComponent: () =>
          import('@features/admin/audit-log.component').then((m) => m.AuditLogComponent),
      },
      {
        path: 'admin/system',
        canActivate: [permissionGuard('tenant:manage')],
        loadComponent: () =>
          import('@features/admin/system.component').then((m) => m.SystemComponent),
      },
      {
        path: 'admin/webhooks',
        canActivate: [permissionGuard('webhook:manage')],
        loadComponent: () =>
          import('@features/admin/webhooks.component').then((m) => m.WebhooksComponent),
      },
      {
        path: 'admin/api-keys',
        canActivate: [permissionGuard('apikey:manage')],
        loadComponent: () =>
          import('@features/admin/api-keys.component').then((m) => m.ApiKeysComponent),
      },
      // ── Roadmap: lazy feature areas ─────────────────────────────
      // { path: 'network',   loadChildren: … },
      // { path: 'research',  loadChildren: … },
      // { path: 'matters',   loadChildren: … },
      // { path: 'documents', loadChildren: … },
      // { path: 'billing',   canActivate: [permissionGuard('billing:manage')], … },
      { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
    ]),
  },
  { path: '**', redirectTo: 'app/dashboard' },
];
