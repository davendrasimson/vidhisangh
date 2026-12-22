import { Course, CourseCertificate } from '@core/models/course.models';

/** The first open day with questions left (catching up comes first), else null. */
export function nextDay(c: Course): { day: number; title: string } | null {
  if (!c.enrolled || c.completed) return null;
  const l = c.lessons.find((x) => x.unlocked && !x.done);
  return l ? { day: l.day, title: l.title } : null;
}

/** The date a day opens: the start date (yyyy-mm-dd, India) plus day − 1. */
export function opensOn(startedOn: string | null, day: number): Date | null {
  if (!startedOn) return null;
  const [y, m, d] = startedOn.split('-').map(Number);
  return new Date(y, m - 1, d + day - 1);
}

/** LinkedIn's "Add licence or certification" form, filled in. */
export function linkedInCertificationUrl(title: string, cert: CourseCertificate, origin: string): string {
  const issued = new Date(cert.issued_at);
  const q = new URLSearchParams({
    startTask: 'CERTIFICATION_NAME', name: title, organizationName: 'VidhiSangh',
    issueYear: String(issued.getFullYear()), issueMonth: String(issued.getMonth() + 1),
    certUrl: `${origin}${cert.url}`, certId: cert.code,
  });
  return `https://www.linkedin.com/profile/add?${q.toString()}`;
}
