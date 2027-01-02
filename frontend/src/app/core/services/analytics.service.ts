import { HttpClient, HttpContext } from '@angular/common/http';
import { SILENT_ERRORS } from '@core/interceptors/error.interceptor';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '@env/environment';
import { AnalyticsOverview } from '@core/models/analytics.models';
import { MatterFieldReport } from '@core/models/matters.models';

@Injectable({ providedIn: 'root' })
export class AnalyticsService {
  private readonly http = inject(HttpClient);
  private readonly api = `${environment.apiBaseUrl}/analytics`;

  /** `quiet`: for My desk, which shows the figures when it can and says nothing when it cannot. */
  overview(quiet = false): Observable<AnalyticsOverview> {
    return this.http.get<AnalyticsOverview>(`${this.api}/overview`, quiet ? { context: new HttpContext().set(SILENT_ERRORS, true) } : {});
  }

  matterFields(): Observable<MatterFieldReport[]> {
    return this.http.get<MatterFieldReport[]>(`${environment.apiBaseUrl}/matter-fields/report`);
  }
}
