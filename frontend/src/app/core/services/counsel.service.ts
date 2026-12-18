import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '@env/environment';

/** A public counsel page: one advocate name in one court, as the court's published orders record it. */
export interface CounselPage {
  id: string;
  name: string;
  court: string;
  court_short: string;
  court_slug: string;
  slug: string;
  appearances: number;
  petitioner_appearances: number;
  respondent_appearances: number;
  first_date: string | null;
  last_date: string | null;
  path: string;
  url: string;
  claimed: boolean;
  visible: boolean;
}

export interface CounselClaim { status: 'approved' | 'pending'; page: CounselPage }
export interface CounselMine { pages: CounselPage[]; pending: CounselPage[] }

@Injectable({ providedIn: 'root' })
export class CounselService {
  private readonly http = inject(HttpClient);
  private readonly api = `${environment.apiBaseUrl}/counsel`;

  /** Public: shown on sign-up when the visitor arrives with ?claim=. */
  page(id: string): Observable<CounselPage> {
    return this.http.get<CounselPage>(`${this.api}/pages/${encodeURIComponent(id)}`);
  }

  search(q: string, court?: string | null): Observable<CounselPage[]> {
    const params: Record<string, string> = { q };
    if (court) params['court'] = court;
    return this.http.get<CounselPage[]>(`${this.api}/pages`, { params });
  }

  mine(): Observable<CounselMine> {
    return this.http.get<CounselMine>(`${this.api}/me`);
  }

  claim(id: string): Observable<CounselClaim> {
    return this.http.post<CounselClaim>(`${this.api}/pages/${encodeURIComponent(id)}/claim`, {});
  }
}
