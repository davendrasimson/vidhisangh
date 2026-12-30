import { ChangeDetectionStrategy, Component, computed, signal } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';

/** One short tip per day, under the sign-in and sign-up forms: how to use the network well. */
export const PRODUCT_TIPS: readonly string[] = [
  'Add your photo and the courts where you appear. Colleagues recognise a face and look for people from their court.',
  'Sign in with a WhatsApp code: no password to remember. Your number is enough.',
  'Connect with three colleagues in your first week. Their posts then fill your feed.',
  'Invite colleagues with your personal link (Tell a friend). You can see how many joined through you.',
  'Not sure what to post? Tap "Introduce yourself" above the feed: a short introduction is written for you to change.',
  'Join the group for your High Court. Every High Court and the Supreme Court has one.',
  'Ask colleagues a question in a post. A point of procedure in another court is often answered by someone who appears there.',
  'Share a milestone: an enrolment, a designation, a publication. Let colleagues congratulate you.',
  'Looking for a colleague in another city? Say so in a post, and members there can message you or tag someone.',
  'Join or start a group for your bar association, court or law college to share updates in one place.',
  'Message other members directly. Connection requests and replies arrive as notifications.',
  'Choose who sees your role on your profile: everyone, only your connections, or nobody.',
  'Follow a senior whose posts you want to read. You do not have to be connected.',
  'A connection request by email has an Accept button: one tap connects you, signed in or not.',
  'Lost the signal? The app keeps you signed in and reconnects by itself.',
  'You can block a member from their profile: their posts and messages disappear for you, and they cannot contact you.',
  'React to a colleague\'s post or leave a comment. It takes a moment and they will see it.',
  'Save a post to read later. Saved posts are under the Saved tab above the feed.',
  'Your digital visiting card is on your profile: a QR code and a contact card to show when you meet someone in court.',
  'Use "Tag people" when you write a post, and the colleagues you name are notified.',
  'VidhiSangh is free for the legal fraternity: advocates, judges, researchers, law students, munshi and law firms.',
];

function istDayNumber(now = new Date()): number {
  // Day count in India time, so the tip changes at midnight IST.
  return Math.floor((now.getTime() + 5.5 * 3600 * 1000) / 86_400_000);
}

@Component({
  selector: 'app-daily-tip',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [MatIconModule],
  template: `
    <aside class="mt-6 rounded-xl border border-line bg-surface-raised p-4" aria-label="Tip of the day">
      <div class="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-brand">
        <mat-icon class="material-icons-outlined !text-base !w-4 !h-4" aria-hidden="true">lightbulb</mat-icon>
        Tip of the day
        <span class="flex-1"></span>
        <button type="button" class="normal-case font-medium text-content-muted hover:text-brand" (click)="offset.set(offset() + 1)">Next tip</button>
      </div>
      <p class="mt-2 text-sm leading-relaxed text-content">{{ tip() }}</p>
    </aside>
  `,
})
export class DailyTipComponent {
  protected readonly offset = signal(0);
  protected readonly tip = computed(() => PRODUCT_TIPS[(istDayNumber() + this.offset()) % PRODUCT_TIPS.length]);
}
