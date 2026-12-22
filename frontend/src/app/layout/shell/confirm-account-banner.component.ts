import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { firstValueFrom } from 'rxjs';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { AuthService } from '@core/auth/auth.service';
import { problemMessage } from '@core/http/problem-message';
import { NotificationService } from '@core/services/notification.service';
import { VsPhoneInputComponent } from '@shared/phone-input/vs-phone-input.component';
import { SendCodeCooldown } from '../../features/auth/send-code-cooldown';

/**
 * Soft gate (17 Dec 2026): reading is open, publishing waits for a confirmed contact.
 * The banner offers the email link again and, since the link alone left members stuck
 * (22 Dec 2026: 7 of 9 unconfirmed members never opened two reminders), a WhatsApp
 * code instead: a verified number unlocks posting, connecting and messaging at once.
 */
@Component({
  selector: 'vs-confirm-account-banner',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, MatButtonModule, MatIconModule, VsPhoneInputComponent],
  template: `
    <div role="status" class="mb-3 grid gap-2 rounded-lg border border-brand/30 bg-brand/5 px-3 py-2 text-sm text-content">
      <div class="flex flex-wrap items-center gap-2">
        <mat-icon class="material-icons-outlined text-brand">mark_email_unread</mat-icon>
        <span class="flex-1 min-w-[12rem]">
          Confirm your account to post, connect and message: open the link we sent to <strong>{{ email() }}</strong>.
        </span>
        <button mat-button type="button" [disabled]="mailSent()" (click)="resend()">
          {{ mailSent() ? 'Sent, check your inbox' : 'Send the link again' }}
        </button>
        @if (!open()) {
          <button mat-button type="button" (click)="open.set(true)">Use WhatsApp instead</button>
        }
      </div>
      @if (open()) {
        <form class="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-start" (ngSubmit)="challenge() ? verify() : send()">
          @if (!challenge()) {
            <vs-phone-input name="phone" [(ngModel)]="number" #phoneField="ngModel" required />
            <button mat-flat-button type="submit" class="h-11" [disabled]="busy() || !number || !!phoneField.invalid || !!cooldown.seconds()">
              {{ cooldown.seconds() ? 'Wait ' + cooldown.seconds() + 's' : 'Send WhatsApp code' }}
            </button>
          } @else {
            <input class="vs-input" name="code" [(ngModel)]="code" inputmode="numeric" autocomplete="one-time-code" maxlength="6"
              placeholder="6-digit code from WhatsApp" aria-label="WhatsApp code" />
            <button mat-flat-button type="submit" class="h-11" [disabled]="busy() || code.length !== 6">Confirm</button>
            <button mat-button type="button" class="sm:col-span-2 justify-self-start" (click)="challenge.set(null)">Use a different number</button>
          }
          @if (error()) { <p role="alert" class="text-danger sm:col-span-2">{{ error() }}</p> }
          <p class="text-xs text-content-muted sm:col-span-2">We send a 6-digit code on WhatsApp from +91 73411 00692. Your number is not shown to other members.</p>
        </form>
      }
    </div>
  `,
})
export class ConfirmAccountBannerComponent {
  private readonly auth = inject(AuthService);
  private readonly notify = inject(NotificationService);

  protected readonly email = () => this.auth.user()?.email ?? '';
  protected readonly mailSent = signal(false);
  protected readonly open = signal(false);
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly challenge = signal<string | null>(null);
  protected readonly cooldown = new SendCodeCooldown();
  protected number = '';
  protected code = '';

  /** One fresh confirmation email per page load. */
  protected async resend(): Promise<void> {
    if (this.mailSent()) return;
    try {
      const r = await firstValueFrom(this.auth.resendVerification());
      this.mailSent.set(true);
      this.notify.success(r.detail);
    } catch {
      this.notify.error('The email could not be sent right now. Please try again in a minute.');
    }
  }

  protected async send(): Promise<void> {
    if (this.busy() || this.cooldown.seconds()) return;
    this.busy.set(true);
    this.error.set(null);
    try {
      const r = await firstValueFrom(this.auth.requestMyPhoneCode(this.number));
      this.challenge.set(r.challenge_id);
      this.code = '';
      this.cooldown.start();
    } catch (err) {
      this.cooldown.fromError(err);
      this.error.set(problemMessage(err, 'Could not send the code.'));
    } finally { this.busy.set(false); }
  }

  /** A verified number sets `is_phone_verified` on the signed-in user, which hides this banner. */
  protected async verify(): Promise<void> {
    const id = this.challenge();
    if (this.busy() || !id) return;
    this.busy.set(true);
    this.error.set(null);
    try {
      await firstValueFrom(this.auth.verifyMyPhone(id, this.code));
      this.notify.success('Your account is confirmed. You can now post, connect and message.');
    } catch (err) {
      this.error.set(problemMessage(err, 'That code did not work. Please try again.'));
    } finally { this.busy.set(false); }
  }
}
