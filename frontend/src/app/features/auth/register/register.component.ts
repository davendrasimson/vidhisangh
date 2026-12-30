import { DecimalPipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatButtonModule } from '@angular/material/button';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSelectModule } from '@angular/material/select';
import { AuthService, InviteDetails } from '@core/auth/auth.service';
import { CounselPage, CounselService } from '@core/services/counsel.service';
import { isNativeApp } from '@core/platform/platform';
import { problemMessage } from '@core/interceptors/error.interceptor';
import { STRICT_EMAIL } from '../send-code-cooldown';
import { countStep } from '@core/analytics/funnel';
import { rememberNext, takeNext } from '@core/navigation/after-signup';
import { PROFESSIONAL_ROLES } from '../professional-roles';
import { WhatsappLoginComponent } from '../whatsapp-login.component';
import { TPipe } from '@core/i18n/t.pipe';
import { UiLanguageService } from '@core/i18n/ui-language.service';
import {
  PasswordStrengthComponent,
  STRONG_PASSWORD,
} from '@shared/password-strength/password-strength.component';

/**
 * Sign-up. WhatsApp first (number → code → name and role: no password, no
 * email link to wait for); email + password is the alternative, and the
 * firm/chamber questions only appear for someone registering a firm.
 */
@Component({
  selector: 'app-register',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    DecimalPipe, ReactiveFormsModule, RouterLink, WhatsappLoginComponent,
    MatFormFieldModule, MatInputModule, MatButtonModule, MatCheckboxModule,
    MatIconModule, MatProgressBarModule, MatSelectModule, PasswordStrengthComponent, TPipe,
  ],
  templateUrl: './register.component.html',
})
export class RegisterComponent implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly i18n = inject(UiLanguageService);
  protected readonly lang = this.i18n.lang;

  protected readonly roles = PROFESSIONAL_ROLES;
  protected readonly submitting = signal(false);
  protected readonly errorMsg = signal<string | null>(null);
  protected readonly infoMsg = signal<string | null>(null);
  protected readonly pendingEmail = signal(false);
  protected readonly hidePassword = signal(true);
  /** WhatsApp is shown until the server says it is not configured. */
  protected readonly whatsappAvailable = signal(true);
  protected readonly useEmail = signal(false);
  /** Set when the page was opened from an invitation email: the form is prefilled and the court named. */
  protected readonly invite = signal<InviteDetails | null>(null);
  /** "Continue with Google": web only (the app cannot receive the redirect yet). */
  protected readonly googleAvailable = signal(false);
  /** Set when the visitor came from a public counsel page's "Claim this page" (?claim=<page id>). */
  protected readonly claiming = signal<CounselPage | null>(null);
  private readonly counsel = inject(CounselService);
  private claimPageId: string | null = null;

  protected readonly form = this.fb.nonNullable.group({
    firm: [false],
    organisation_name: [''],
    full_name: ['', [Validators.required, Validators.pattern(/\s*\S(?:[\s\S]*\S)\s*/), Validators.maxLength(200)]],
    // STRICT_EMAIL alone: Validators.email rejects the trailing space phone
    // keyboards add after an autocompleted address (trimmed on submit).
    email: ['', [Validators.required, Validators.pattern(STRICT_EMAIL)]],
    professional_role: ['', [Validators.required]],
    city: [''],
    court: [''],
    password: ['', [Validators.required, Validators.pattern(STRONG_PASSWORD)]],
    add_sample_data: [false],  // networking only (30 Dec 2026): the sample practice workspace is no longer offered
    accept_terms: [false, [Validators.requiredTrue]],
  });

  private readonly route = inject(ActivatedRoute);
  private inviteToken: string | null = null;

  async ngOnInit(): Promise<void> {
    countStep('register_view');
    // Came from a public page ("save this section"): go there once signed in,
    // even when sign-in happens later (email verification) or on another screen.
    rememberNext(this.route.snapshot.queryParamMap.get('returnUrl'));
    // From an invitation email's join link: the join is counted against that invitation.
    this.inviteToken = (this.route.snapshot.queryParamMap.get('invite') || '').slice(0, 64) || null;
    if (this.inviteToken) void this.prefillFromInvite(this.inviteToken);
    // From a public counsel page: show what is being claimed and send the page id with the registration.
    const claim = this.route.snapshot.queryParamMap.get('claim') || '';
    if (/^[0-9a-f-]{36}$/i.test(claim)) {
      this.claimPageId = claim;
      firstValueFrom(this.counsel.page(claim)).then(p => {
        this.claiming.set(p);
        if (!this.form.controls.full_name.value) this.form.patchValue({ full_name: p.name, professional_role: 'advocate', court: p.court_short });
        this.useEmail.set(true);
        countStep('claim_started');
      }).catch(() => { this.claimPageId = null; });
    }
    if (!isNativeApp()) {
      firstValueFrom(this.auth.ssoProviders())
        .then(list => this.googleAvailable.set(list.some(p => p.name === 'google')))
        .catch(() => { /* Google stays hidden. */ });
    }
    try {
      const options = await firstValueFrom(this.auth.authOptions());
      this.whatsappAvailable.set(options.whatsapp_available);
    } catch { /* Keep WhatsApp on offer; the email form is one tap away. */ }
  }

  protected async continueWithGoogle(): Promise<void> {
    this.errorMsg.set(null);
    try {
      await this.auth.startSso('google');
    } catch (err) {
      this.errorMsg.set(problemMessage(err, this.i18n.t('Could not open Google sign-in. Please try again.')));
    }
  }

  /** An invitee arrives with their name, email and court already known: ask only for a password.
   *  (22 Nov 2026: half of those who clicked the email never finished the form.) */
  private async prefillFromInvite(token: string): Promise<void> {
    try {
      const d = await firstValueFrom(this.auth.inviteDetails(token));
      this.invite.set(d);
      this.form.patchValue({
        full_name: d.name ?? '', email: d.email, professional_role: 'advocate',
        city: d.city ?? '', court: d.court ?? '',
      });
      this.useEmail.set(true);
      countStep('invite_prefilled');
    } catch {
      /* unknown or spent link: the ordinary sign-up page */
    }
  }

  protected showEmailForm(): void {
    this.useEmail.set(true);
    countStep('email_form_opened');
  }

  protected changeFirm(): void {
    const name = this.form.controls.organisation_name;
    name.setValidators(this.form.controls.firm.value
      ? [Validators.required, Validators.pattern(/\s*\S(?:[\s\S]*\S)\s*/), Validators.maxLength(200)] : []);
    name.updateValueAndValidity();
  }

  protected async resendVerification(): Promise<void> {
    this.submitting.set(true);
    try {
      const result = await firstValueFrom(this.auth.resendPublicVerification(this.form.controls.email.value));
      this.infoMsg.set(result.detail);
    } catch (err) {
      this.errorMsg.set(problemMessage(err, this.i18n.t('Could not resend. Please try again.')));
    } finally { this.submitting.set(false); }
  }

  /** What is still missing, in the order of the form (shown next to the button). */
  protected missing(): string[] {
    const c = this.form.controls;
    const out: string[] = [];
    if (c.full_name.invalid) out.push(this.i18n.t('your full name'));
    if (c.email.invalid) out.push(this.i18n.t('a valid email address'));
    if (c.professional_role.invalid) out.push(this.i18n.t('what best describes you'));
    if (c.password.invalid) out.push(this.i18n.t('a password of at least 8 characters with upper and lower case, a number and a symbol'));
    if (c.organisation_name.invalid) out.push(this.i18n.t('your firm or chamber name'));
    if (c.accept_terms.invalid) out.push(this.i18n.t('agreement to the Terms of Service'));
    return out;
  }

  protected async submit(): Promise<void> {
    if (this.submitting()) return;
    if (this.form.invalid) {
      // The button stays tappable: a silent disabled button on a phone looks
      // like "nothing happens". Say what is missing, next to the button.
      this.form.markAllAsTouched();
      this.errorMsg.set(`${this.i18n.t('Please add')} ${this.missing().join('; ')}.`);
      return;
    }
    this.submitting.set(true);
    this.errorMsg.set(null);
    try {
      const values = this.form.getRawValue();
      const result = await firstValueFrom(this.auth.register({
        practice_type: values.firm ? 'firm' : 'individual',
        organisation_name: values.firm ? values.organisation_name.trim() : undefined,
        full_name: values.full_name,
        email: values.email.trim(),
        professional_role: values.professional_role,
        city: values.city.trim() || undefined,
        court: values.court.trim() || undefined,
        invite_token: this.inviteToken ?? undefined,
        claim_page_id: this.claimPageId ?? undefined,
        password: values.password,
        // Off since networking only (30 Dec 2026): the checkbox is gone, so this is always false.
        add_sample_data: values.firm && values.add_sample_data,
        accept_terms: values.accept_terms,
      }));
      if ('verification_required' in result) {
        this.pendingEmail.set(true);
        this.infoMsg.set(result.detail);
        return;
      }
      await firstValueFrom(this.auth.loadCurrentUser());
      await this.router.navigateByUrl(takeNext() ?? '/app/dashboard');
    } catch (err) {
      this.errorMsg.set(problemMessage(err, this.i18n.t('Registration failed. Please try again.')));
    } finally {
      this.submitting.set(false);
    }
  }
}
