import { ChangeDetectionStrategy, Component, OnInit, inject, signal } from '@angular/core';
import { DatePipe } from '@angular/common';
import { firstValueFrom } from 'rxjs';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { AdminService } from '@core/services/admin.service';
import { AuditEvent } from '@core/models/audit.models';

/** Entries asked for at a time. */
const PAGE = 50;

@Component({
  selector: 'app-audit-log',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [DatePipe, MatButtonModule, MatIconModule],
  templateUrl: './audit-log.component.html',
})
export class AuditLogComponent implements OnInit {
  private readonly admin = inject(AdminService);

  protected readonly events = signal<AuditEvent[]>([]);
  protected readonly loading = signal(true);
  /** Older entries remain (the last page came back full). */
  protected readonly hasOlder = signal(false);
  protected readonly loadingOlder = signal(false);
  private page = 1;

  async ngOnInit(): Promise<void> {
    try {
      const first = await firstValueFrom(this.admin.audit(undefined, 1, PAGE));
      this.events.set(first);
      this.hasOlder.set(first.length === PAGE);
    } catch {
      /* handled */
    } finally {
      this.loading.set(false);
    }
  }

  /** The log showed its latest fifty entries and nothing older could be reached. */
  protected async older(): Promise<void> {
    if (this.loadingOlder()) return;
    this.loadingOlder.set(true);
    try {
      const next = await firstValueFrom(this.admin.audit(undefined, this.page + 1, PAGE));
      this.page += 1;
      const have = new Set(this.events().map((e) => e.id));
      this.events.update((all) => [...all, ...next.filter((e) => !have.has(e.id))]);
      this.hasOlder.set(next.length === PAGE);
    } catch {
      /* handled */
    } finally {
      this.loadingOlder.set(false);
    }
  }

  protected icon(action: string): string {
    if (action.startsWith('feature_flag')) return 'toggle_on';
    if (action.startsWith('subscription')) return 'workspace_premium';
    if (action.startsWith('user') || action.startsWith('role')) return 'manage_accounts';
    return 'history';
  }
}
