import { HttpClient, HttpContext } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';
import { environment } from '@env/environment';
import { SILENT_ERRORS } from '@core/interceptors/error.interceptor';
import { NotificationService } from '@core/services/notification.service';
import { isNativeApp } from '@core/platform/platform';

const SITE_URL = 'https://vidhisangh.com/?utm_source=tell_a_friend';
const PLAY_URL = 'https://play.google.com/store/apps/details?id=com.vidhisangh.app';
const APP_STORE_URL = 'https://apps.apple.com/in/app/vidhisangh-legal-network/id6837590731';

const TITLE = 'Join me on VidhiSangh';

/** What the member can say about their own fraternity, when the home screen knows it. */
export interface InviteContext {
  members?: number;
  city?: string | null;
  in_city?: number;
}

/**
 * The message a member forwards to their own colleagues. Short, in the first person, with
 * the numbers that matter to a colleague (how many are already there, how many from their
 * city) ahead of the feature list: 75 members had an invite link and one colleague had
 * joined through them before this rewrite (17 Dec 2026).
 */
export function inviteText(ctx: InviteContext = {}): string {
  const who = ctx.members && ctx.members >= 50
    ? `${ctx.members.toLocaleString('en-IN')} advocates and judges are already on it` +
      (ctx.city && (ctx.in_city ?? 0) >= 3 ? `, ${ctx.in_city} of them from ${ctx.city}` : '')
    : 'advocates and judges across India are joining';
  return (
    "Namaste. I'm on VidhiSangh, the free network for India's legal fraternity: " +
    `${who}. Find colleagues by court, keep your hearing dates, and read the day's Supreme Court orders.\n\n` +
    'Join me here, it takes a minute:'
  );
}

const TEXT = inviteText();
/** Store links, added after the personal link so the message starts with the person, not the shops. */
export const APP_LINKS = `Android app: ${PLAY_URL}\niPhone app: ${APP_STORE_URL}`;

export interface MyReferral {
  code: string;
  link: string;
  joined: number;
  /** Colleagues who must join through the link for the Founding Member badge. */
  founding_goal?: number;
  founding_member?: boolean;
}

/** The invite as one WhatsApp message (personal link included). */
export function whatsappInvite(link: string, ctx: InviteContext = {}): string {
  return `https://wa.me/?text=${encodeURIComponent(`${inviteText(ctx)} ${link}\n\n${APP_LINKS}`)}`;
}

/**
 * "Tell a friend": the phone's share sheet in the app, the browser's share
 * sheet where it exists, otherwise the invite is copied to the clipboard.
 * The link is the user's personal invite link (vidhisangh.com/?ref=CODE), so
 * people who sign up through it are counted for them; if it cannot be fetched,
 * the plain site address is shared instead.
 */
@Injectable({ providedIn: 'root' })
export class TellAFriendService {
  private readonly notify = inject(NotificationService);
  private readonly http = inject(HttpClient);
  /** The signed-in user's invite link and how many joined through it. */
  readonly referral = signal<MyReferral | null>(null);

  async loadReferral(): Promise<MyReferral | null> {
    try {
      const mine = await firstValueFrom(this.http.get<MyReferral>(`${environment.apiBaseUrl}/referrals/me`, {
        context: new HttpContext().set(SILENT_ERRORS, true),
      }));
      this.referral.set(mine);
      return mine;
    } catch {
      return null;
    }
  }

  async share(): Promise<void> {
    const link = (this.referral() ?? (await this.loadReferral()))?.link ?? SITE_URL;
    return this.shareLink(TITLE, `${TEXT}\n\n${APP_LINKS}\nOn the web:`, link, 'Tell a friend');
  }

  /** Share any public link the same way: share sheet, else clipboard. */
  async shareLink(title: string, text: string, url: string, dialogTitle = 'Share'): Promise<void> {
    try {
      if (isNativeApp()) {
        const { Share } = await import('@capacitor/share');
        await Share.share({ title, text, url, dialogTitle });
        return;
      }
      if (navigator.share) {
        await navigator.share({ title, text, url });
        return;
      }
      await navigator.clipboard.writeText(`${text} ${url}`);
      this.notify.success('Link copied — paste it into WhatsApp, email or a message.');
    } catch (err) {
      // Closing the share sheet is not an error worth reporting.
      const name = (err as { name?: string; message?: string })?.name ?? '';
      const message = (err as { message?: string })?.message ?? '';
      if (name === 'AbortError' || /cancel/i.test(message)) return;
      this.notify.error(`Could not open sharing. Copy this link instead: ${url}`);
    }
  }
}
