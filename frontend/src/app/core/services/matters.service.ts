import { HttpClient, HttpParams } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '@env/environment';
import {
  Advocate,
  AdvocateCreate,
  ECourtsCase,
  ECourtsImport,
  ECourtsLookup,
  FeeArrangement,
  FeeArrangementCreate,
  FeeEvent,
  FeeEventStatus,
  FeeSummary,
  Hearing,
  Matter,
  MatterCreate,
  MatterDetail,
  MatterStatus,
  MatterUpdate,
  Milestone,
  Note,
  Party,
  Person,
  Task,
  TeamHandover,
  TeamMember,
  TeamMemberCreate,
  TeamTransfer,
  TeamTransferResult,
  TeamConflict,
  WorkloadRow,
  TimelineEntry,
  MatterAuthority,
  MatterCustomField,
  MatterCustomSection,
  MatterCustomValue,
  MatterFieldSettings,
  MatterFieldReport,
  MatterBoard,
  IntakeConflict,
} from '@core/models/matters.models';

@Injectable({ providedIn: 'root' })
export class MattersService {
  private readonly http = inject(HttpClient);
  private readonly api = `${environment.apiBaseUrl}/matters`;
  private readonly fieldApi = `${environment.apiBaseUrl}/matter-fields`;

  fieldSettings(): Observable<MatterFieldSettings> {
    return this.http.get<MatterFieldSettings>(`${this.fieldApi}/settings`);
  }

  createFieldSection(payload: { name: string; description?: string | null; position?: number }): Observable<MatterCustomSection> {
    return this.http.post<MatterCustomSection>(`${this.fieldApi}/sections`, payload);
  }

  deleteFieldSection(id: string): Observable<void> {
    return this.http.delete<void>(`${this.fieldApi}/sections/${id}`);
  }

  createCustomField(payload: Partial<MatterCustomField> & { label: string; field_type: string; section_key: string }): Observable<MatterCustomField> {
    return this.http.post<MatterCustomField>(`${this.fieldApi}/fields`, payload);
  }

  updateCustomField(id: string, payload: Partial<MatterCustomField>): Observable<MatterCustomField> {
    return this.http.patch<MatterCustomField>(`${this.fieldApi}/fields/${id}`, payload);
  }

  deleteCustomField(id: string): Observable<void> {
    return this.http.delete<void>(`${this.fieldApi}/fields/${id}`);
  }

  customValues(matterId: string): Observable<MatterCustomValue[]> {
    return this.http.get<MatterCustomValue[]>(`${this.fieldApi}/matters/${matterId}/values`);
  }

  saveCustomValues(matterId: string, values: Array<{ field_id: string; value: unknown }>): Observable<MatterCustomValue[]> {
    return this.http.put<MatterCustomValue[]>(`${this.fieldApi}/matters/${matterId}/values`, { values });
  }

  revealCustomValue(matterId: string, fieldId: string): Observable<MatterCustomValue> {
    return this.http.get<MatterCustomValue>(`${this.fieldApi}/matters/${matterId}/values/${fieldId}/reveal`);
  }

  customFieldReport(): Observable<MatterFieldReport[]> {
    return this.http.get<MatterFieldReport[]>(`${this.fieldApi}/report`);
  }

  list(status?: MatterStatus, page = 1, size = 50, extra: { client_id?: string; user_id?: string } = {}): Observable<Matter[]> {
    const params: Record<string, string | number> = { page, size };
    if (status) params['status'] = status;
    if (extra.client_id) params['client_id'] = extra.client_id;
    if (extra.user_id) params['user_id'] = extra.user_id;
    return this.http.get<Matter[]>(this.api, { params });
  }

  // ─── Team ─────────────────────────────────────────────────────────
  people(): Observable<Person[]> {
    return this.http.get<Person[]>(`${this.api}/team/people`);
  }

  addTeamMember(matterId: string, payload: TeamMemberCreate): Observable<TeamMember> {
    return this.http.post<TeamMember>(`${this.api}/${matterId}/team`, payload);
  }

  updateTeamMember(matterId: string, memberId: string, payload: Partial<TeamMemberCreate>): Observable<TeamMember> {
    return this.http.patch<TeamMember>(`${this.api}/${matterId}/team/${memberId}`, payload);
  }

  /** End a stint and (optionally) start the successor's — returns both rows. */
  handover(matterId: string, memberId: string, payload: TeamHandover): Observable<TeamMember[]> {
    return this.http.post<TeamMember[]>(`${this.api}/${matterId}/team/${memberId}/handover`, payload);
  }

  removeTeamMember(matterId: string, memberId: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${matterId}/team/${memberId}`);
  }

  /** Move every active stint of one person to another (they left, etc.). */
  transfer(payload: TeamTransfer): Observable<TeamTransferResult> {
    return this.http.post<TeamTransferResult>(`${this.api}/team/transfer`, payload);
  }

  /** Was this colleague ever on the other side of this matter's parties? (advisory) */
  teamConflicts(matterId: string, userId: string): Observable<TeamConflict[]> {
    return this.http.get<TeamConflict[]>(`${this.api}/${matterId}/team/conflicts`, { params: { user_id: userId } });
  }

  /** Firm-wide intake conflict search: where do these names already appear (exactly or similarly)? */
  intakeConflicts(names: string[], excludeMatter?: string): Observable<IntakeConflict[]> {
    let params = new HttpParams();
    for (const n of names) params = params.append('name', n);
    if (excludeMatter) params = params.set('exclude_matter', excludeMatter);
    return this.http.get<IntakeConflict[]>(`${this.api}/conflicts`, { params });
  }

  /** Every open matter by stage with owner, next step and attention flags; optionally one person's. */
  board(userId?: string): Observable<MatterBoard> {
    const params: Record<string, string> = {};
    if (userId) params['user_id'] = userId;
    return this.http.get<MatterBoard>(`${this.api}/board`, { params });
  }

  /** Open matters (by role) and hearings in the next 14 days, per colleague. */
  workload(): Observable<WorkloadRow[]> {
    return this.http.get<WorkloadRow[]>(`${this.api}/team/workload`);
  }

  // ─── Fees ─────────────────────────────────────────────────────────
  addFeeArrangement(matterId: string, payload: FeeArrangementCreate): Observable<FeeArrangement> {
    return this.http.post<FeeArrangement>(`${this.api}/${matterId}/fees`, payload);
  }

  updateFeeArrangement(matterId: string, id: string, payload: Partial<FeeArrangementCreate> & { effective_to?: string | null }): Observable<FeeArrangement> {
    return this.http.patch<FeeArrangement>(`${this.api}/${matterId}/fees/${id}`, payload);
  }

  removeFeeArrangement(matterId: string, id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${matterId}/fees/${id}`);
  }

  triggerMilestone(matterId: string, milestoneId: string): Observable<FeeEvent> {
    return this.http.post<FeeEvent>(`${this.api}/${matterId}/fees/milestones/${milestoneId}/trigger`, {});
  }

  waiveMilestone(matterId: string, milestoneId: string): Observable<Milestone> {
    return this.http.post<Milestone>(`${this.api}/${matterId}/fees/milestones/${milestoneId}/waive`, {});
  }

  feeSummary(matterId: string): Observable<FeeSummary> {
    return this.http.get<FeeSummary>(`${this.api}/${matterId}/fees/summary`);
  }

  addFeeEvent(matterId: string, payload: { kind?: 'manual' | 'expense'; description: string; amount: number; occurred_on?: string | null; due_days?: number }): Observable<FeeEvent> {
    return this.http.post<FeeEvent>(`${this.api}/${matterId}/fees/events`, payload);
  }

  setFeeEventStatus(matterId: string, eventId: string, status: FeeEventStatus): Observable<FeeEvent> {
    return this.http.post<FeeEvent>(`${this.api}/${matterId}/fees/events/${eventId}/status`, {}, { params: { status } });
  }

  get(id: string): Observable<MatterDetail> {
    return this.http.get<MatterDetail>(`${this.api}/${id}`);
  }

  create(payload: MatterCreate): Observable<MatterDetail> {
    return this.http.post<MatterDetail>(this.api, payload);
  }

  update(id: string, payload: MatterUpdate): Observable<MatterDetail> {
    return this.http.patch<MatterDetail>(`${this.api}/${id}`, payload);
  }

  remove(id: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${id}`);
  }

  upcomingHearings(): Observable<Hearing[]> {
    return this.http.get<Hearing[]>(`${this.api}/hearings/upcoming`);
  }

  timeline(id: string): Observable<TimelineEntry[]> {
    return this.http.get<TimelineEntry[]>(`${this.api}/${id}/timeline`);
  }

  // ── Sub-resources ─────────────────────────────────────────────
  // ─── eCourts ──────────────────────────────────────────────────────
  /** Read-only preview of a registry case; creates nothing. */
  ecourtsLookup(payload: ECourtsLookup): Observable<ECourtsCase> {
    return this.http.post<ECourtsCase>(`${this.api}/ecourts/lookup`, payload);
  }

  ecourtsImport(payload: ECourtsImport): Observable<MatterDetail> {
    return this.http.post<MatterDetail>(`${this.api}/ecourts/import`, payload);
  }

  /** Re-pull registry fields; leaves the firm's own data alone. */
  ecourtsRefresh(matterId: string): Observable<MatterDetail> {
    return this.http.post<MatterDetail>(`${this.api}/${matterId}/ecourts/refresh`, {});
  }

  // ─── Advocates ────────────────────────────────────────────────────
  addAdvocate(matterId: string, payload: AdvocateCreate): Observable<Advocate> {
    return this.http.post<Advocate>(`${this.api}/${matterId}/advocates`, payload);
  }

  removeAdvocate(matterId: string, advocateId: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${matterId}/advocates/${advocateId}`);
  }

  /** Other matters where this counsel appeared against us. */
  opposingCounselHistory(name: string): Observable<Matter[]> {
    return this.http.get<Matter[]>(
      `${this.api}/advocates/opposing/${encodeURIComponent(name)}/history`,
    );
  }

  addParty(matterId: string, name: string, role: string, contact?: string): Observable<Party> {
    return this.http.post<Party>(`${this.api}/${matterId}/parties`, { name, role, contact });
  }

  /** Correct a party after it was saved (only what is sent changes). */
  updateParty(matterId: string, partyId: string, payload: Partial<Pick<Party, 'name' | 'role' | 'contact' | 'side'>>): Observable<Party> {
    return this.http.patch<Party>(`${this.api}/${matterId}/parties/${partyId}`, payload);
  }

  removeParty(matterId: string, partyId: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${matterId}/parties/${partyId}`);
  }

  addHearing(matterId: string, payload: Partial<Hearing> & { scheduled_on: string }): Observable<Hearing> {
    return this.http.post<Hearing>(`${this.api}/${matterId}/hearings`, payload);
  }

  updateHearing(hearingId: string, payload: Partial<Hearing>): Observable<Hearing> {
    return this.http.patch<Hearing>(`${this.api}/hearings/${hearingId}`, payload);
  }

  /** Remove a hearing entered by mistake: it leaves the diary, and "Next hearing" is worked out again. */
  removeHearing(hearingId: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/hearings/${hearingId}`);
  }

  addTask(matterId: string, title: string, due_on?: string | null): Observable<Task> {
    return this.http.post<Task>(`${this.api}/${matterId}/tasks`, { title, due_on });
  }

  setTaskDone(taskId: string, done = true): Observable<Task> {
    return this.http.post<Task>(`${this.api}/tasks/${taskId}/done`, {}, { params: { done } });
  }

  /** Correct a task. `due_on: null` takes the date off; a key that is left out is not changed. */
  updateTask(taskId: string, payload: { title?: string; due_on?: string | null; assigned_to?: string | null }): Observable<Task> {
    return this.http.patch<Task>(`${this.api}/tasks/${taskId}`, payload);
  }

  removeTask(taskId: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/tasks/${taskId}`);
  }

  addNote(matterId: string, body: string): Observable<Note> {
    return this.http.post<Note>(`${this.api}/${matterId}/notes`, { body });
  }

  updateNote(matterId: string, noteId: string, body: string): Observable<Note> {
    return this.http.patch<Note>(`${this.api}/${matterId}/notes/${noteId}`, { body });
  }

  removeNote(matterId: string, noteId: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${matterId}/notes/${noteId}`);
  }

  addAuthority(matterId: string, payload: Omit<MatterAuthority, 'id' | 'matter_id' | 'created_by' | 'created_at'>): Observable<MatterAuthority> {
    return this.http.post<MatterAuthority>(`${this.api}/${matterId}/authorities`, payload);
  }

  removeAuthority(matterId: string, authorityId: string): Observable<void> {
    return this.http.delete<void>(`${this.api}/${matterId}/authorities/${authorityId}`);
  }
}
