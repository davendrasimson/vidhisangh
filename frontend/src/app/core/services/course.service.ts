import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';
import { environment } from '@env/environment';
import { Course, CourseAnswer, CourseCertificate, CourseLeaderboard, Lesson } from '@core/models/course.models';

@Injectable({ providedIn: 'root' })
export class CourseService {
  private readonly http = inject(HttpClient);
  private readonly api = `${environment.apiBaseUrl}/course`;

  get(): Observable<Course> { return this.http.get<Course>(this.api); }
  enrol(): Observable<Course> { return this.http.post<Course>(`${this.api}/enrol`, {}); }
  restart(): Observable<Course> { return this.http.post<Course>(`${this.api}/restart`, {}); }
  lesson(day: number): Observable<Lesson> { return this.http.get<Lesson>(`${this.api}/lessons/${day}`); }
  answer(day: number, question: number, chosen: number): Observable<CourseAnswer> {
    return this.http.post<CourseAnswer>(`${this.api}/lessons/${day}/answers`, { question, chosen });
  }
  certificate(): Observable<CourseCertificate> { return this.http.post<CourseCertificate>(`${this.api}/certificate`, {}); }
  leaderboard(): Observable<CourseLeaderboard> { return this.http.get<CourseLeaderboard>(`${this.api}/leaderboard`); }
}
