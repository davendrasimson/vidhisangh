import { ChangeDetectionStrategy, Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { firstValueFrom } from 'rxjs';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { AuthService } from '@core/auth/auth.service';
import { PROFILE_SETUP_KEY, addCourt, needsProfileSetup, readFlag, writeFlag } from '@core/home/first-week';
import { ProfileService } from '@core/services/profile.service';
import { NotificationService } from '@core/services/notification.service';
import { squareJpeg } from '@shared/photo/square-jpeg';

/**
 * "Help colleagues find you": a photo and the courts the member practises in, asked once right after
 * sign-up (and once to existing members missing either). Of 62 members who signed up in the 30 days
 * to 22 Dec 2026, 1 had both, and without them the People directory and "colleagues at your court"
 * have nothing to match on. Saved or skipped, it does not come back on this device.
 */
@Component({
  selector: 'vs-profile-setup',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, MatButtonModule, MatIconModule],
  template: `
    @if (open()) {
      <div class="fixed inset-0 z-[60] overflow-y-auto bg-surface" role="dialog" aria-modal="true" aria-labelledby="setup-title">
        <div class="mx-auto grid max-w-lg gap-5 px-4 pb-10 pt-[max(1.5rem,env(safe-area-inset-top))]">
          <header class="grid gap-1">
            <h1 id="setup-title" class="text-xl font-semibold text-content">Help colleagues find you</h1>
            <p class="text-sm text-content-muted">Colleagues recognise a face and look for people from their court. It takes a minute; you can change both later on your profile.</p>
          </header>

          <section class="flex items-center gap-4">
            @if (avatar(); as src) {
              <img [src]="src" alt="Your photo" class="h-20 w-20 shrink-0 rounded-full object-cover" />
            } @else {
              <span class="grid h-20 w-20 shrink-0 place-items-center rounded-full bg-brand/10 text-2xl font-semibold text-brand">{{ initials() }}</span>
            }
            <div class="grid gap-1">
              <label class="inline-flex">
                <input type="file" accept="image/*" class="sr-only" (change)="pickPhoto($event)" [disabled]="photoBusy()" />
                <span class="cursor-pointer rounded-full border border-line px-4 py-2 text-sm font-medium text-brand hover:border-brand">
                  {{ photoBusy() ? 'Saving…' : avatar() ? 'Change photo' : 'Add your photo' }}
                </span>
              </label>
              <span class="text-xs text-content-muted">A clear photo of your face, like on your Bar ID.</span>
            </div>
          </section>

          <section class="grid gap-2">
            <h2 class="font-semibold text-content">Courts you practise in</h2>
            <form class="flex gap-2" (ngSubmit)="addTyped()">
              <input class="vs-input flex-1 min-w-0" name="court" [(ngModel)]="typed" maxlength="120"
                placeholder="e.g. Allahabad High Court, District Court Lucknow" aria-label="Court name" />
              <button mat-stroked-button type="submit" class="h-11" [disabled]="!typed.trim()">Add</button>
            </form>
            @if (courts().length) {
              <ul class="flex flex-wrap gap-2" aria-label="Your courts">
                @for (c of courts(); track c) {
                  <li class="inline-flex items-center gap-1 rounded-full bg-brand px-3 py-1 text-sm text-white">
                    {{ c }}
                    <button type="button" class="leading-none" (click)="remove(c)" [attr.aria-label]="'Remove ' + c"><mat-icon class="!h-4 !w-4 !text-base">close</mat-icon></button>
                  </li>
                }
              </ul>
            }
            @if (suggestions().length) {
              <p class="text-xs text-content-muted">Or tap the kind of court or forum:</p>
              <div class="flex flex-wrap gap-2">
                @for (c of suggestions(); track c) {
                  <button type="button" class="rounded-full border border-line px-3 py-1 text-sm text-content hover:border-brand" (click)="add(c)">{{ c }}</button>
                }
              </div>
            }
          </section>

          @if (error()) { <p role="alert" class="text-sm text-danger">{{ error() }}</p> }

          <div class="flex flex-wrap items-center gap-3">
            <button mat-flat-button type="button" class="h-11" [disabled]="saving() || photoBusy()" (click)="save()">
              {{ saving() ? 'Saving…' : 'Save and continue' }}
            </button>
            <button mat-button type="button" (click)="close()">Skip for now</button>
          </div>
        </div>
      </div>
    }
  `,
})
export class ProfileSetupComponent {
  private readonly auth = inject(AuthService);
  private readonly profiles = inject(ProfileService);
  private readonly notify = inject(NotificationService);

  protected readonly open = signal(false);
  protected readonly courts = signal<string[]>([]);
  private readonly savedCourts = signal<string[]>([]);
  private readonly kinds = signal<string[]>([]);
  protected readonly photoBusy = signal(false);
  protected readonly saving = signal(false);
  protected readonly error = signal<string | null>(null);
  protected typed = '';
  private checkedFor: string | null = null;

  protected readonly avatar = computed(() => this.auth.user()?.avatar_url ?? null);
  protected readonly initials = computed(() =>
    (this.auth.user()?.full_name ?? '').split(' ').map((p) => p[0]).slice(0, 2).join('').toUpperCase() || 'U');
  protected readonly suggestions = computed(() => {
    const have = new Set(this.courts().map((c) => c.toLowerCase()));
    return this.kinds().filter((k) => !have.has(k.toLowerCase()));
  });

  constructor() {
    // Once per signed-in member and page load: decide, then load what the step needs.
    effect(() => {
      const me = this.auth.user();
      if (!me || this.checkedFor === me.id) return;
      this.checkedFor = me.id;
      untracked(() => void this.check(me.id, !!me.avatar_url, me.is_superuser));
    });
  }

  private async check(userId: string, photo: boolean, superuser: boolean): Promise<void> {
    const done = readFlag(PROFILE_SETUP_KEY(userId));
    if (!needsProfileSetup({ photo, courts: 0, superuser, canEdit: this.auth.hasPermission('profile:update'), done })) return;
    try {
      const [profile, masters] = await Promise.all([
        firstValueFrom(this.profiles.myProfile()), firstValueFrom(this.profiles.masters())]);
      if (!needsProfileSetup({ photo, courts: profile.courts.length, superuser, canEdit: true, done })) return;
      this.courts.set([...profile.courts]);
      this.savedCourts.set([...profile.courts]);
      this.kinds.set(masters.courts);
      this.open.set(true);
    } catch { /* the step is optional: never block the app on it */ }
  }

  protected add(court: string): void { this.courts.update((list) => addCourt(list, court)); }
  protected remove(court: string): void { this.courts.update((list) => list.filter((c) => c !== court)); }
  protected addTyped(): void {
    this.add(this.typed);
    this.typed = '';
  }

  protected async pickPhoto(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file || this.photoBusy()) return;
    this.photoBusy.set(true);
    this.error.set(null);
    try {
      await firstValueFrom(this.auth.uploadAvatar(await squareJpeg(file)));
    } catch (err) {
      this.error.set(err instanceof Error && err.message ? err.message : 'The photo could not be saved. Use a JPEG or PNG photo.');
    } finally { this.photoBusy.set(false); }
  }

  protected async save(): Promise<void> {
    if (this.saving()) return;
    if (this.typed.trim()) this.addTyped();  // typed but not added: keep it
    const courts = this.courts();
    const changed = courts.length !== this.savedCourts().length || courts.some((c, i) => c !== this.savedCourts()[i]);
    if (changed) {
      this.saving.set(true);
      this.error.set(null);
      try {
        await firstValueFrom(this.profiles.update({ courts }));
      } catch {
        this.error.set('Your courts could not be saved. Please try again.');
        return;
      } finally { this.saving.set(false); }
    }
    if (changed || this.avatar()) this.notify.success('Saved. Colleagues can now find you.');
    this.close();
  }

  protected close(): void {
    const me = this.auth.user();
    if (me) writeFlag(PROFILE_SETUP_KEY(me.id));
    this.open.set(false);
  }
}
