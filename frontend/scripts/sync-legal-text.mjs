// Copies docs/TERMS.md and docs/PRIVACY_NOTICE.md into the constants the public /terms and /privacy
// pages render (src/app/features/legal/legal-text.ts). Run from frontend/: node scripts/sync-legal-text.mjs
// The documents are the source; tests/legal-text.test.mjs fails when the two drift apart.
import { readFileSync, writeFileSync } from 'node:fs';

const TARGET = new URL('../src/app/features/legal/legal-text.ts', import.meta.url);
const doc = (name) => readFileSync(new URL(`../../docs/${name}`, import.meta.url), 'utf8').replace(/\r\n/g, '\n').trim();
const literal = (md) => md.replace(/\\/g, '\\\\').replace(/`/g, '\\`').replace(/\$\{/g, '\\${');
const version = (md, name) => {
  const m = /^\*\*Version (\d{4}-\d{2}-\d{2}) /m.exec(md);
  if (!m) throw new Error(`${name}: no "**Version yyyy-mm-dd" line`);
  return m[1];
};

const terms = doc('TERMS.md');
const notice = doc('PRIVACY_NOTICE.md');
let ts = readFileSync(TARGET, 'utf8');
const put = (constant, md) => {
  const re = new RegExp(`(export const ${constant} = \`)[\\s\\S]*?(\n\`;\n)`);
  if (!re.test(ts)) throw new Error(`${constant} not found in legal-text.ts`);
  ts = ts.replace(re, (_m, open, close) => open + literal(md) + close);
};
put('PRIVACY_NOTICE_MD', notice);
put('TERMS_MD', terms);
ts = ts.replace(/export const LEGAL_VERSION = '[^']*';/, `export const LEGAL_VERSION = '${version(terms, 'TERMS.md')}';`);
writeFileSync(TARGET, ts);
console.log(`legal-text.ts: Terms ${version(terms, 'TERMS.md')}, Notice ${version(notice, 'PRIVACY_NOTICE.md')}`);
