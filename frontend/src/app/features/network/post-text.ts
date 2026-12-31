/**
 * What a post card works out from a post's plain text and dates (31 Dec 2026). No Angular here, so
 * `tests/post-text.test.mjs` loads this file as it is.
 */

export type TextPart = { kind: 'text' | 'url' | 'tag'; value: string };

/** A web address, or a hashtag at the start of a word (letters of any script, so Hindi tags count). */
const TOKEN = /(https?:\/\/[^\s<>"']+)|(^|[^\p{L}\p{N}_&/])(#[\p{L}\p{M}\p{N}_]{1,60})/giu;

/** Split a post's plain text into running text, links and hashtags, in order. */
export function textParts(text: string): TextPart[] {
  const parts: TextPart[] = [];
  const push = (kind: TextPart['kind'], value: string) => {
    if (!value) return;
    const last = parts[parts.length - 1];
    if (kind === 'text' && last?.kind === 'text') last.value += value;
    else parts.push({ kind, value });
  };
  let at = 0;
  for (const m of text.matchAll(TOKEN)) {
    const start = m.index ?? 0;
    push('text', text.slice(at, start));
    if (m[1]) {
      // A full stop, comma or bracket that ends the sentence is not part of the address.
      const url = m[1].replace(/[),.;:!?\]]+$/, '');
      push('url', url);
      push('text', m[1].slice(url.length));
    } else {
      push('text', m[2]);
      push('tag', m[3]);
    }
    at = start + m[0].length;
  }
  push('text', text.slice(at));
  return parts;
}

/**
 * The same for a formatted post, whose body is HTML the server has already cleaned: in its text (never inside
 * a tag, nor inside a link) hashtags are wrapped in a span and a bare web address becomes a link. The text is
 * already escaped, so the pieces go back as they are. Nothing else is touched.
 */
export function tagHtml(html: string): string {
  let inLink = 0;
  return html.split(/(<[^>]*>)/).map((piece) => {
    if (piece.startsWith('<')) {
      if (/^<a[\s>]/i.test(piece)) inLink += 1;
      else if (/^<\/a\s*>/i.test(piece)) inLink = Math.max(0, inLink - 1);
      return piece;
    }
    if (inLink || !(piece.includes('#') || piece.includes('://'))) return piece;
    return piece.replace(TOKEN, (whole: string, url: string | undefined, before: string | undefined, tag: string | undefined, at: number) => {
      // "&amp;#x27;" is a member's literal "&#x27;", not a tag (the plain-text rule: no tag after "&").
      if (url) {
        const address = url.replace(/[),.:!?\]]+$/, '');
        return `<a href="${address}" target="_blank" rel="noopener noreferrer nofollow">${linkLabel(address)}</a>${url.slice(address.length)}`;
      }
      if (piece.slice(0, at + (before?.length ?? 0)).endsWith('&amp;')) return whole;
      return `${before ?? ''}<span class="vs-post__tag">${tag}</span>`;
    });
  }).join('');
}

/** A link's text on the card: the address without its scheme, shortened in the middle of a long path. */
export function linkLabel(url: string): string {
  const bare = url.replace(/^https?:\/\/(www\.)?/i, '').replace(/\/$/, '');
  return bare.length > 48 ? `${bare.slice(0, 45)}…` : bare;
}

/** The post's tags that its text does not already show (the row under a post repeats nothing). */
export function extraTags(tags: readonly string[], text: string): string[] {
  const shown = new Set(textParts(text).filter((p) => p.kind === 'tag').map((p) => p.value.slice(1).toLowerCase()));
  const seen = new Set<string>();
  return tags.filter((t) => {
    const key = t.toLowerCase();
    if (shown.has(key) || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

/**
 * How long ago, the way a feed says it: "Just now", "12 min", "3 h", "2 d"; after a week the date
 * (dd/mm/yyyy, the app's format). The full date and time go in the element's title.
 */
export function timeAgo(iso: string, now: Date = new Date()): string {
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return '';
  const seconds = Math.max(0, Math.round((now.getTime() - then.getTime()) / 1000));
  if (seconds < 60) return 'Just now';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} h`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days} d`;
  const two = (n: number) => String(n).padStart(2, '0');
  return `${two(then.getDate())}/${two(then.getMonth() + 1)}/${then.getFullYear()}`;
}

/** "1 comment", "3 comments". */
export function countLabel(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** How a post's photos are laid out: one large; two side by side; three with the first across; four in a square. */
export function photoLayout(count: number): 'one' | 'two' | 'three' | 'four' {
  return count <= 1 ? 'one' : count === 2 ? 'two' : count === 3 ? 'three' : 'four';
}
