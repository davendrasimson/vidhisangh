// "What changed": a word-by-word comparison of an old-law section with the new-law section that replaced
// it (IPC → BNS, Evidence Act → BSA), computed here from the two official texts. BPRD's comparison
// commentary is the compiler's copyright and is not used (22 Dec 2026).

const norm = (w) => w.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');

/** The section's own words, without its leading number ("302. Whoever…" → "Whoever…"). */
export function sectionWords(paragraphs) {
  return paragraphs.join(' ').replace(/^\s*\d+[A-Z]*\.\s*/, '').replace(/[[\]]/g, '').split(/\s+/).filter(Boolean);
}

/**
 * Words of `a` and `b` as runs: [['same' | 'del' | 'ins', 'word word …'], …], from the longest common
 * subsequence of the normalised words (case and punctuation ignored). Null when the texts are too long
 * to compare cheaply (more than `limit` word pairs).
 */
export function wordDiff(a, b, limit = 4_000_000) {
  const n = a.length, m = b.length;
  if (n * m > limit) return null;
  const A = a.map(norm), B = b.map(norm);
  const w = m + 1;
  const L = new Uint32Array((n + 1) * w);
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      L[i * w + j] = A[i] === B[j] ? L[(i + 1) * w + j + 1] + 1 : Math.max(L[(i + 1) * w + j], L[i * w + j + 1]);
    }
  }
  const runs = [];
  const push = (op, word) => {
    if (runs.length && runs.at(-1)[0] === op) runs.at(-1)[1].push(word);
    else runs.push([op, [word]]);
  };
  let i = 0, j = 0;
  while (i < n && j < m) {
    if (A[i] === B[j]) { push('same', b[j]); i++; j++; }
    else if (L[(i + 1) * w + j] >= L[i * w + j + 1]) push('del', a[i++]);
    else push('ins', b[j++]);
  }
  while (i < n) push('del', a[i++]);
  while (j < m) push('ins', b[j++]);
  return runs.map(([op, words]) => [op, words.join(' ')]);
}

/**
 * Counts and a plain verdict, from the old section's side: how much of it is carried over and how much the
 * new section adds. A new section often combines several old ones (BNS 318 holds IPC 415–420), so
 * "added" words may come from elsewhere in the old law, and removed words may have moved to another section.
 */
export function diffSummary(runs, oldLabel, newLabel) {
  const count = (op) => runs.filter((r) => r[0] === op).reduce((t, r) => t + r[1].split(' ').length, 0);
  const same = count('same'), removed = count('del'), added = count('ins');
  const kept = Math.round((100 * same) / Math.max(1, same + removed));
  const words = (n) => `${n.toLocaleString('en-IN')} word${n === 1 ? '' : 's'}`;
  let verdict;
  if (!removed && !added) verdict = `${newLabel} is word for word the same as ${oldLabel}.`;
  else if (kept >= 95 && added <= Math.max(3, same * 0.05)) verdict = `${newLabel} is almost word for word the same as ${oldLabel}.`;
  else if (kept >= 95) verdict = `${oldLabel} is carried over ${removed ? 'almost ' : ''}in full; ${newLabel} adds ${words(added)}.`;
  else verdict = `${kept}% of the words of ${oldLabel} are carried over into ${newLabel}; ${words(removed)} ${removed === 1 ? 'is' : 'are'} not in it${added ? ` and ${words(added)} ${added === 1 ? 'is' : 'are'} new` : ''}.`;
  return { same, removed, added, kept, verdict };
}
