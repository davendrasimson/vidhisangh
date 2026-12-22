/** backend app/modules/course/schemas.py — New Criminal Laws in 30 Days. */
export interface CourseCertificate { code: string; name: string; issued_at: string; url: string; }

export interface CourseLessonSummary {
  day: number; act: string; section: string; title: string;
  unlocked: boolean; done: boolean; right: number;
}

export interface Course {
  title: string;
  open: boolean;
  can_enrol: boolean;
  days: number;
  questions: number;
  pass_mark: number;
  enrolled: boolean;
  enrolments: number;
  started_on: string | null;
  /** The last day open to the member. */
  today: number | null;
  attempt: number | null;
  answered: number;
  right: number;
  completed: boolean;
  passed: boolean;
  certificate: CourseCertificate | null;
  lessons: CourseLessonSummary[];
}

export interface LessonJudgment { id: string; title: string; date: string | null; path: string; summary: string | null; under: string | null; }

export interface LessonQuestion {
  index: number; question: string; options: string[];
  /** Set only once this member has answered. */
  chosen: number | null; answer: number | null; correct: boolean | null; explanation: string | null;
}

export interface Lesson {
  day: number; days: number; act: string; section: string; title: string;
  old: { act: string; section: string }[];
  what_it_says: string; what_changed: string[]; remember: string;
  judgments: LessonJudgment[]; link: string; questions: LessonQuestion[];
}

export interface CourseAnswer { day: number; index: number; chosen: number; answer: number; correct: boolean; explanation: string; completed: boolean; }

export interface CourseLeaderboard {
  court: string | null;
  members: { rank: number; name: string; me: boolean; days_done: number; right: number }[];
  courts: { name: string; enrolled: number }[];
}

export const ACT_SHORT: Record<string, string> = { bns: 'BNS', bnss: 'BNSS', bsa: 'BSA', ipc: 'IPC', crpc: 'CrPC', evidence: 'Evidence Act' };
