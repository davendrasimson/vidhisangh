/**
 * Text for a new post from something shared by another app: subject, text and link, one per line, without
 * repeating a part that another already contains (apps often put the link inside the text as well).
 */
export function sharedText(subject?: string | null, text?: string | null, url?: string | null): string {
  const parts = [subject, text, url].map((p) => (p ?? '').trim()).filter(Boolean);
  const unique = parts.filter((p, i) => parts.indexOf(p) === i);
  return unique.filter((p) => !unique.some((q) => q !== p && q.includes(p))).join('\n');
}
