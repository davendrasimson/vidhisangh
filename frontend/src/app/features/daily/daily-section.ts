/**
 * One section out of a bare-act text file (/bare-acts/text/<act>.txt), for the Daily reading view
 * (20 Dec 2026). The files keep the Gazette's layout: blocks separated by blank lines, hard-wrapped
 * lines, the margin note (the section's title) as its own block of short lines, and running page
 * headers. This returns the section's own text, re-flowed into clauses, and its title.
 */
export interface ActSection {
  number: string;
  title: string;
  paragraphs: string[];
}

const PAGE_HEADER = /^(THE GAZETTE OF INDIA|SEC\.?\s*\d|\[Part\s|EXTRAORDINARY)/i;
const NEW_PART = /^(CHAPTER|PART|SCHEDULE|APPENDIX)\b/i;
const SECTION_START = /^(\d+[A-Z]{0,2})\.\s/;

function isMarginNote(block: string): boolean {
  const lines = block.split('\n').map((l) => l.trim()).filter(Boolean);
  return lines.length >= 1 && lines.every((l) => l.length <= 26) && !SECTION_START.test(lines[0]) && !/^\(/.test(lines[0]);
}

function isHeading(block: string): boolean {
  return block.length < 130 && block === block.toUpperCase() && /[A-Z]/.test(block);
}

/** "365" → the section's blocks until the next section, chapter or heading. Null when it is not in the text. */
export function extractSection(text: string, ref: string): ActSection | null {
  const wanted = ref.trim().toUpperCase().replace(/^SECTION\s*/, '').replace(/\(.*/, '').replace(/[–-].*/, '');
  if (!wanted) return null;
  const blocks = text.split(/\n{2,}/).map((b) => b.trim()).filter(Boolean);
  const start = blocks.findIndex((b) => SECTION_START.exec(b)?.[1].toUpperCase() === wanted);
  if (start < 0) return null;

  const body: string[] = [];
  const joinNote = (b: string) => b.split('\n').map((l) => l.trim()).join(' ').replace(/\s+/g, ' ').replace(/\.$/, '');
  // Some Acts print the margin note just before the section, others beside its first lines (after it in the text).
  let before = start - 1;
  while (before >= 0 && PAGE_HEADER.test(blocks[before])) before--;
  let title = before >= 0 && isMarginNote(blocks[before]) ? joinNote(blocks[before]) : '';
  const noteBefore = !!title;
  for (let i = start; i < blocks.length; i++) {
    const block = blocks[i];
    if (i > start && (SECTION_START.test(block) || NEW_PART.test(block))) break;
    if (PAGE_HEADER.test(block)) continue;
    if (i > start && isHeading(block)) break;
    if (isMarginNote(block)) {
      if (!title && !noteBefore) title = joinNote(block);
      continue;
    }
    body.push(block);
  }

  const flowed = body.join('\n').replace(/-\n(?=[a-z])/g, '').replace(/\s*\n\s*/g, ' ').replace(/\s+/g, ' ').trim()
    .replace(new RegExp(`^${wanted}\\.\\s*`, 'i'), '');
  const paragraphs = flowed
    .split(/(?<=[.:;—])\s+(?=\((?:\d+[A-Z]?|[a-z]{1,4})\)\s|Provided\b|Explanation\b|Illustrations?\b)/)
    .map((p) => p.trim())
    .filter(Boolean);
  return { number: wanted, title, paragraphs };
}
