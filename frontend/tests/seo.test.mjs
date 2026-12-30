// Guards for search-engine basics: crawl rules, sitemap and per-page tags.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { join } from 'node:path';

const root = new URL('..', import.meta.url).pathname;
const read = (path) => readFileSync(join(root, path), 'utf8');

test('robots.txt keeps the signed-in app and private links out of search', () => {
  const robots = read('public/robots.txt');
  for (const path of ['/app/', '/api/', '/portal/', '/kyc/', '/pay/', '/esign/']) {
    assert.match(robots, new RegExp(`Disallow: ${path.replace(/\//g, '\\/')}`));
  }
  assert.match(robots, /Sitemap: https:\/\/vidhisangh\.com\/sitemap\.xml/);
});

test('sitemap lists only public, indexable pages', () => {
  const sitemap = read('public/sitemap.xml');
  assert.match(sitemap, /<loc>https:\/\/vidhisangh\.com\/<\/loc>/);
  assert.doesNotMatch(sitemap, /\/app\//);
});

test('public routes carry their own title and description', () => {
  const routes = read('src/app/app.routes.ts') + read('src/app/features/auth/auth.routes.ts');
  const seo = routes.match(/seo: \{ title:/g) ?? [];
  assert.ok(seo.length >= 7, `expected 7+ public pages with seo data, found ${seo.length}`);
});

test('index.html has structured data and no site-wide canonical', () => {
  const index = read('src/index.html');
  assert.match(index, /application\/ld\+json/);
  // A fixed canonical would mark every public page a copy of the home page.
  assert.doesNotMatch(index, /rel="canonical"/);
});

test('public pages are prerendered to static HTML in production builds', () => {
  const angular = JSON.parse(read('angular.json'));
  const build = Object.values(angular.projects)[0].architect.build.configurations;
  assert.equal(build.production.outputMode, 'static');
  assert.equal(build.mobile.server, false); // the app bundle stays client-only
  const server = read('src/app/app.routes.server.ts');
  for (const path of ["''", "'privacy'", "'terms'", "'help'", "'auth/register'"]) {
    assert.match(server, new RegExp(`path: ${path}, renderMode: RenderMode.Prerender`));
  }
});

test('bare-act pages are generated for every section of every Act', () => {
  // public/acts/ is build output (gitignored); generate it as `npm run build` does.
  execFileSync(process.execPath, [join(root, 'scripts/build-act-pages.mjs')], { cwd: root });
  const sitemap = read('public/sitemap.xml');
  const ids = readdirSync(join(root, 'content/acts')).map((f) => f.replace(/\.json$/, ''));
  assert.ok(ids.length >= 21, `expected 21+ Acts, found ${ids.length}`);
  let sections = 0, untitled = 0;
  for (const id of ids) {
    const act = JSON.parse(read(`content/acts/${id}.json`));
    assert.ok(act.title && act.short && act.source, `${id} has title, short name and source`);
    for (const sec of act.sections) {
      sections++;
      if (!sec.heading) untitled++;
      const page = read(`public/acts/${id}/section-${sec.number.toLowerCase()}/index.html`);
      assert.match(page, /<link rel="canonical" href="https:\/\/vidhisangh\.com\/acts\//);
    }
    assert.match(sitemap, new RegExp(`/acts/${id}/</loc>`));
  }
  assert.ok(untitled <= 30, `${untitled} of ${sections} sections have no heading`);
  assert.match(read('public/acts/bns/section-103/index.html'), /BNS 103\(1\)<\/b> ← <a href="\/acts\/ipc\/section-302\/">IPC 302<\/a>/);
  assert.match(read('public/acts/ipc/section-302/index.html'), /href="\/acts\/bns\/section-103\/"/);
  assert.match(read('public/acts/ipc/section-302/index.html'), /class="repealed"/);
});

test('old law to new law: every new-law section is in the BPRD table, with a page per old section', () => {
  const sizes = { bns: 358, bnss: 531, bsa: 170 };
  for (const [id, count] of Object.entries(sizes)) {
    const table = JSON.parse(read(`content/correspondence/${id}.json`));
    const covered = new Set(table.entries.map((e) => e.new.match(/^\d+/)[0]));
    assert.equal(covered.size, count, `${id}: every section is in the table`);
    assert.ok(table.entries.every((e) => !('summary' in e)), 'the compiler\'s commentary is not copied');
  }
  // One page per old section (22 Dec 2026): the IPC / Evidence Act text page answers "IPC 420 in BNS"; the
  // converter's page for it redirects there and leaves the sitemap. The CrPC (no text on the site) keeps its own.
  const p420 = read('public/acts/ipc/section-420/index.html');
  assert.match(p420, /<title>Section 420 IPC — [^<]* \| now BNS 318\(4\)<\/title>/);
  assert.match(p420, /<p class="lede">Now <a href="\/acts\/bns\/section-318\/">BNS 318\(4\)<\/a> in the new law\.<\/p>/);
  assert.match(p420, /bprd\.mha\.gov\.in/);
  const moved = read('public/acts/ipc-to-bns/section-420/index.html');
  assert.match(moved, /<link rel="canonical" href="https:\/\/vidhisangh\.com\/acts\/ipc\/section-420\/" \/>/);
  assert.match(moved, /<meta http-equiv="refresh" content="0; url=\/acts\/ipc\/section-420\/" \/>/);
  assert.match(read('public/acts/evidence-to-bsa/section-65b/index.html'), /url=\/acts\/evidence\/section-65b\//);
  assert.match(read('public/acts/evidence/section-65b/index.html'), /Now <a href="\/acts\/bsa\/section-63\/">BSA 63/);
  const p438 = read('public/acts/crpc-to-bnss/section-438/index.html');
  assert.match(p438, /CrPC Section 438 is now BNSS Section 482/);
  assert.match(p438, /<h2>The BNSS text<\/h2>/);
  // Dropped from the new law: said plainly, without claiming more than the table does.
  assert.match(read('public/acts/ipc/section-377/index.html'), /lists no BNS provision for this section/);
  // Amended IPC sections: the table's subject is shown with the new section.
  assert.match(read('public/acts/ipc/section-376a/index.html'), /persistent vegetative state/);
  const index = read('public/acts/ipc-to-bns/index.html');
  assert.match(index, /<script src="\/acts\/converter\.js" defer><\/script>/);
  assert.ok((index.match(/<tr data-q=/g) ?? []).length > 500);
  assert.match(read('public/acts/converter.js'), /convert-q/);
  const sitemap = read('public/sitemap.xml');
  for (const u of ['/acts/ipc-to-bns/', '/acts/crpc-to-bnss/section-438/', '/acts/evidence-to-bsa/']) assert.ok(sitemap.includes(`https://vidhisangh.com${u}<`), u);
  assert.ok(!sitemap.includes('/acts/ipc-to-bns/section-420/'), 'redirected pages leave the sitemap');
  assert.match(read('public/acts/index.html'), /href="\/acts\/ipc-to-bns\/"/);
});

test('the service worker leaves the static bare-act pages to the network', () => {
  const ngsw = JSON.parse(read('ngsw-config.json'));
  assert.ok(ngsw.navigationUrls.includes('!/acts/**'), 'otherwise a returning visitor gets the app shell on /acts/');
});

test('the WhatsApp number is published next to the company name (Meta display-name review)', () => {
  const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), 'utf8');
  assert.match(read('src/app/core/contact.ts'), /WHATSAPP_NUMBER = '\+91 73411 00692'/);
  // The shared site footer carries it; every public page uses that footer.
  assert.match(read('src/app/shared/public-chrome/public-chrome.component.ts'), /Simson Softwares Private Limited<\/a>\.\s*WhatsApp: <a \[href\]="whatsappLink"/);
  for (const f of ['src/app/features/landing/landing.component.ts', 'src/app/features/legal/about.component.ts',
    'src/app/features/legal/legal-page.component.ts', 'src/app/features/legal/compliance-status.component.ts',
    'src/app/features/help/help-center.component.ts']) {
    assert.match(read(f), /<vs-public-footer \/>/, f);
  }
  for (const f of ['src/app/features/legal/about.component.ts', 'src/app/features/legal/legal-page.component.ts',
    'src/app/features/legal/compliance-status.component.ts', 'src/app/features/help/help-center.component.ts']) {
    assert.match(read(f), /<vs-public-header \/>/, f);
  }
  // The footer words carry data-i18n so the Hindi switch can swap them (tests/i18n.test.mjs).
  assert.match(read('scripts/build-act-pages.mjs'), /Simson Softwares Private Limited<\/a>\. <span data-i18n>WhatsApp:<\/span> <a href="https:\/\/wa\.me\/917341100692"/);
});

test('prerendered pages never carry an error toast from the build', () => {
  const src = readFileSync(new URL('../src/app/core/interceptors/error.interceptor.ts', import.meta.url), 'utf8');
  assert.match(src, /const browser = isPlatformBrowser\(inject\(PLATFORM_ID\)\)/);
  assert.match(src, /if \(browser && err\.status !== 401/);
});

test('the in-app reader uses the full old/new tables, keeping curated notes', async () => {
  const { CORRESPONDENCE, PUBLISHED_ACTS } = await import('../src/app/features/knowledge/data/correspondence-data.ts');
  const { fullCrossReferences } = await import('../src/app/features/knowledge/data/section-intelligence.ts');
  const ipc420 = fullCrossReferences(CORRESPONDENCE, 'ipc', '420');
  assert.deepEqual(ipc420.map((r) => `${r.correspondingActId} ${r.correspondingSection}`), ['bns 318(4)']);
  const bns318 = fullCrossReferences(CORRESPONDENCE, 'bns', '318');
  assert.deepEqual(bns318.map((r) => r.correspondingSection).sort(), ['415', '417', '418', '420']);
  // Not among the curated 32, now found:
  assert.equal(fullCrossReferences(CORRESPONDENCE, 'crpc', '125')[0]?.correspondingSection, '144');
  // The curated note on IPC 304A survives.
  assert.match(fullCrossReferences(CORRESPONDENCE, 'ipc', '304A')[0].note ?? '', /106\(2\)/);
  assert.ok(PUBLISHED_ACTS.includes('bns') && !PUBLISHED_ACTS.includes('crpc'));
});

test('public legal pages carry one call to action, joining the network, and no link into the app', async () => {
  // Networking only (30 Dec 2026): the pages stay as doorways; nothing on them promises research, saving or reading in the app.
  const cta = /<aside class="cta">\s*<div><strong data-i18n>Join VidhiSangh, the free professional network of India's legal fraternity<\/strong>\s*<span data-i18n>Connect with colleagues from your court\.<\/span><\/div>\s*<div class="cta-buttons"><a class="primary" href="\/auth\/register\?utm_source=bare_acts(_section)?" rel="nofollow" data-i18n>Join free<\/a><a class="ghost" href="\/auth\/login" rel="nofollow" data-i18n>Sign in<\/a><\/div>\s*<\/aside>/;
  for (const f of ['acts/bns/section-103/index.html', 'acts/bns/index.html', 'acts/index.html', 'acts/ipc/section-420/index.html',
    'acts/crpc-to-bnss/index.html', 'acts/crpc-to-bnss/section-125/index.html', 'tools/index.html', 'tools/limitation-calculator/index.html',
    'tools/default-bail-calculator/index.html', 'tools/offence-screener/index.html']) {
    const html = read(`public/${f}`);
    assert.match(html, cta, f);
    assert.equal(html.match(/<aside/g).length, 1, `${f}: one call to action`);
    assert.doesNotMatch(html, /href="\/app\/|returnUrl=|section-actions|in the app|your library|5\.9 million/, f);
  }
  assert.doesNotMatch(read('scripts/build-act-pages.mjs'), /['"`=]\/app\/|returnUrl/);
  const { safeNext } = await import('../src/app/core/navigation/after-signup.ts');
  assert.equal(safeNext('/app/people?court=Allahabad%20High%20Court'), '/app/people?court=Allahabad%20High%20Court');
  for (const bad of ['https://evil.example/app/x', '//evil.example', '/auth/login', '/app\\x', 'javascript:alert(1)']) assert.equal(safeNext(bad), null, bad);
});

test('section and Act pages use their own share card for link previews', () => {
  const html = read('public/acts/bns/section-103/index.html');
  assert.match(html, /<meta property="og:image" content="https:\/\/vidhisangh\.com\/api\/v1\/share-cards\/acts\/bns\/103\.jpg" \/>/);
  assert.match(html, /<meta property="og:image:height" content="630" \/>/);
  assert.match(read('public/acts/bns/index.html'), /share-cards\/acts\/bns\.jpg/);
});

test('section pages: what changed and questions with FAQPage data, no case listing', () => {
  const html = read('public/acts/bns/section-103/index.html');
  // Case listing left the product on 30 Dec 2026: no judgments block and no link to a /judgments/ page.
  assert.doesNotMatch(html, /class="judgments"|href="\/judgments\/|decided under IPC 302/);
  // The bundled IPC predates 2000: no word comparison against it, and its pages say so.
  assert.doesNotMatch(html, /id="changed"/);
  assert.match(read('public/acts/ipc/section-375/index.html'), /<strong>Older edition\.<\/strong>/);
  const bsa = read('public/acts/bsa/section-63/index.html');
  assert.match(bsa, /<section class="changed" id="changed"><h2>What changed from the Evidence Act<\/h2>/);
  assert.match(bsa, /<h3><a href="\/acts\/evidence\/section-65b\/">Evidence Act 65B<\/a> → BSA 63<\/h3>/);
  assert.match(read('public/acts/evidence/section-65b/index.html'), /href="\/acts\/bsa\/section-63\/#changed">What changed in BSA 63/);
  const ld = [...html.matchAll(/<script type="application\/ld\+json">(.*?)<\/script>/gs)].map((m) => JSON.parse(m[1]));
  const faq = ld.flatMap((d) => d['@graph'] ?? [d]).find((x) => x['@type'] === 'FAQPage');
  assert.ok(faq && faq.mainEntity.some((q) => q.name === 'Which IPC section does BNS 103 replace?'));
  assert.ok(faq.mainEntity.every((q) => html.includes(q.name.replace(/&/g, '&amp;'))), 'every question is visible on the page');
  // A BNS offence: classification and compounding from the BNSS First Schedule and s. 359.
  const p318 = read('public/acts/bns/section-318/index.html');
  assert.match(p318, /Is the offence under Section 318 BNS cognizable and bailable\?/);
  assert.match(p318, /318\(4\) \(Cheating and dishonestly inducing delivery of property\): Imprisonment for 7 years and fine; cognizable; non-bailable/);
  assert.match(read('public/sitemap.xml'), /<loc>https:\/\/vidhisangh\.com\/acts\/ipc\/section-302\/<\/loc>/);
});

test('bare-act text: margins, headings and Schedules read as in the Gazette', () => {
  const acts = (id) => JSON.parse(read(`content/acts/${id}.json`));
  const sec = (id, n) => acts(id).sections.find((s) => s.number === n);
  // BSA 61's body sits left of the usual margin; its first words used to drop out.
  const s61 = sec('bsa', '61');
  assert.equal(s61.heading, 'Electronic or digital record');
  assert.match(s61.paragraphs[0], /^61\. Nothing in this Adhiniyam shall apply to deny the admissibility/);
  // Headings split by a line-end hyphen are joined, keeping real hyphens.
  assert.equal(sec('bns', '330').heading, 'House-trespass and house-breaking');
  assert.equal(sec('bns', '200').heading, 'Punishment for non-treatment of victim');
  // The Schedules are not glued onto the last section.
  assert.ok(sec('bnss', '531').paragraphs.length < 20);
  assert.ok(sec('bsa', '170').paragraphs.length < 5);
  // The BSA Schedule (the s. 63 certificate) has its own page, linked from s. 63.
  const schedule = read('public/acts/bsa/schedule/index.html');
  assert.match(schedule, /<h2>Part A<\/h2>[^]*To be filled by the Party/);
  assert.match(schedule, /<h2>Part B<\/h2>[^]*To be filled by the Expert/);
  assert.match(read('public/acts/bsa/section-63/index.html'), /href="\/acts\/bsa\/schedule\/"/);
  assert.match(read('public/sitemap.xml'), /\/acts\/bsa\/schedule\//);
  // The BNSS Second Schedule: a contents page and a page per form, each linked from the section it is used under.
  const forms = JSON.parse(read('content/schedules/bnss.json')).forms;
  assert.deepEqual(forms.map((f) => f.number), Array.from({ length: 58 }, (_, i) => i + 1));
  assert.equal(forms[1].title, 'Summons to an accused person');
  assert.deepEqual(forms[5].sections, ['84', '90', '93']);
  assert.match(read('public/acts/bnss/second-schedule/index.html'), /href="\/acts\/bnss\/second-schedule\/form-58\/"/);
  const form2 = read('public/acts/bnss/second-schedule/form-2/index.html');
  assert.match(form2, /<h1>Form No\. 2: Summons to an accused person<\/h1>/);
  assert.match(form2, /WHEREAS your attendance is necessary to answer to a charge of/);
  assert.doesNotMatch(form2, /THE GAZETTE OF INDIA|EXTRAORDINARY/);
  assert.match(read('public/acts/bnss/section-63/index.html'), /href="\/acts\/bnss\/second-schedule\/form-34\/">Form No\. 34, Summons to witness/);
  assert.match(read('public/acts/bnss/index.html'), /The Second Schedule: Forms \(58 forms\)/);
  assert.match(read('public/sitemap.xml'), /\/acts\/bnss\/second-schedule\/form-33\//);
  // The Companies Act from India Code (as amended up to 1 Sep 2026): amended text, inserted and omitted
  // sections, no footnotes or watermark in the text, and the current Schedules.
  const co = acts('companies').sections;
  assert.equal(co.length, 523);
  const csec = (n) => co.find((x) => x.number === n);
  assert.ok(csec('135').paragraphs.some((x) => x.startsWith('(9) Where the amount to be spent by a company under sub-section (5) does not exceed fifty lakh rupees')));
  assert.equal(csec('378ZA').heading, 'Annual general meetings');   // India Code prints '37ZA.'
  assert.equal(csec('378ZO').heading, 'Disputes');                  // … and '378Z-O.'
  assert.equal(csec('378A').chapter, 'CHAPTER XXIA — Producer Companies');
  assert.equal(csec('11').omitted, 'Omitted by the Companies (Amendment) Act, 2015 (21 of 2015), s. 4, with effect from 29-5-2015.');
  assert.equal(csec('195').omitted, 'Omitted by s. 65 of the Companies (Amendment) Act, 2017 (1 of 2018), with effect from 9-2-2018.');
  assert.match(csec('1').paragraphs[2], /shall come into force on such date as the Central Government may/);
  const leftovers = /\b(Subs\.|Ins\.|ibid|w\.e\.f\.|Notifn\.)|\d\s?\*\*\*|\b[A-Z] [A-Z]{2,}\b|\w- \w/;
  assert.deepEqual(co.filter((x) => x.paragraphs.some((para) => leftovers.test(para))).map((x) => x.number), []);
  const omitted = read('public/acts/companies/section-11/index.html');
  assert.match(omitted, /<title>Section 11 Companies Act \(omitted\) — Commencement of business, etc \| Companies Act, 2013<\/title>/);
  assert.match(omitted, /<strong>No longer in the Act\.<\/strong> Omitted by the Companies \(Amendment\) Act, 2015/);
  const s135 = read('public/acts/companies/section-135/index.html');
  assert.doesNotMatch(s135, /Older edition/);
  assert.match(s135, /\(India Code, as amended up to 1 September 2026\)/);
  assert.match(s135, /href="\/acts\/companies\/schedule-vii\/"/);
  const cos = JSON.parse(read('content/schedules/companies.json')).schedules;
  assert.deepEqual(cos.map((x) => x.id), ['i', 'ii', 'iii', 'iv', 'v', 'vi', 'vii'].map((n) => `schedule-${n}`));
  const lives = read('public/acts/companies/schedule-ii/index.html');
  assert.match(lives, /<td>\(ii\) End user devices, such as, desktops, laptops, etc\.<\/td><td>3 Years<\/td>/);
  assert.match(lives, /<td>\[\(b\) continuous process plant for which no special rate has been prescribed under \(ii\) below \[NESD\]\]<\/td><td>25 Years<\/td>/);
  assert.match(lives, /Text as amended up to 1 September 2026 \(India Code\)/);
  const csr = read('public/acts/companies/schedule-vii/index.html');
  assert.match(csr, /<title>Companies Act Schedule VII: Corporate social responsibility activities \(Section 135\)/);
  assert.match(csr, /\[\(xii\) disaster management, including relief, rehabilitation and reconstruction activities\.\]/);
  assert.doesNotMatch(csr, /Subs\. by|w\.e\.f\./);
  assert.match(read('public/acts/companies/schedule-iii/index.html'), /Division II/);
  // Schedule III's formats are real tables, read cell by cell from the PDF's rules (scripts/companies_tables.py).
  const iii = cos.find((x) => x.id === 'schedule-iii');
  const grids = iii.blocks.filter((b) => b.grid).map((b) => b.grid);
  assert.equal(grids.length, 66);
  assert.equal(iii.blocks.filter((b) => b.table).length, 0, 'no table of Schedule III is left preformatted');
  for (const g of grids) { // every row's cells, with their spans, fill the table's columns exactly
    const busy = new Set();
    g.rows.forEach((row, r) => {
      let col = 0;
      for (const c of row) {
        while (busy.has(`${r},${col}`)) col += 1;
        for (let dr = 0; dr < (c.rs ?? 1); dr += 1) for (let dc = 0; dc < (c.cs ?? 1); dc += 1) busy.add(`${r + dr},${col + dc}`);
        col += c.cs ?? 1;
      }
    });
    assert.equal(busy.size, g.rows.length * g.cols, `a table of ${g.cols} columns starting "${g.rows[0][0].t}"`);
  }
  const cellText = grids.flatMap((g) => g.rows.flat().map((c) => c.t));
  assert.ok(!cellText.some((t) => /Subs\.|Ins\.|w\.e\.f\.|\d \[|Compre-|Comprehen |Amor-/.test(t)), 'no footnote marks or broken words in a cell');
  const balance = grids.find((g) => g.rows.some((r) => r[0].t === 'I. EQUITY AND LIABILITIES')); // Division I: ruled across only
  assert.deepEqual(balance.rows[0].map((c) => c.t), ['Particulars', 'Note No.', 'Figures as at the end of current reporting period', 'Figures as at the end of the previous reporting period']);
  assert.ok(balance.rows.some((r) => r[0].t === '(a) Share capital' && r[0].i === 2 && r.length === 4));
  assert.ok(balance.rows.some((r) => r[0].t === 'II. ASSETS'), 'the balance sheet runs over the page as one table');
  const pl = grids.find((g) => g.rows.some((r) => r[0].t === 'I. Revenue from operations'));
  assert.deepEqual(pl.rows.find((r) => r[0].t.startsWith('XV.')).map((c) => c.t), ['XV. Profit (Loss) for the period (XI + XIV)', '', 'xxx', 'xxx']);
  const equity = grids.find((g) => g.cols === 15); // a heading in two levels
  assert.ok(equity.rows[0].some((c) => c.t === 'Reserves and Surplus' && c.cs === 4 && c.h));
  assert.ok(equity.rows[0].some((c) => c.t === 'Debt instruments through Other Comprehensive Income' && c.rs === 2));
  // The Division II balance sheet: India Code's copy garbles Equity and Liabilities; ours follows the notifications, and says so.
  const ii = grids.find((g) => g.rows.some((r) => r[1]?.t === 'Total Equity and Liabilities') && g.rows.some((r) => r[1]?.t.startsWith('ASSETS')));
  const labels = ii.rows.map((r) => r[1]?.t);
  const from = labels.indexOf('EQUITY AND LIABILITIES');
  assert.deepEqual(labels.slice(from, from + 6), ['EQUITY AND LIABILITIES', 'Equity', '(a) Equity Share capital', '(b) Other Equity', 'LIABILITIES', 'Non-current liabilities']);
  assert.equal(labels.filter((t) => t === '(ii) [Trade Payables:-').length, 2);
  assert.equal(labels.filter((t) => t === '[(ia) Lease liabilities]').length, 2);
  assert.ok(!labels.includes('(ii) Trade payables') && !labels.some((t) => /EQUITY and LIABILITIES/.test(t ?? '')));
  assert.ok(ii.rows.every((r) => r.length === 5));
  assert.match(ii.note, /G\.S\.R\. 404\(E\)[^]*1022\(E\)[^]*207\(E\)/);
  const page3 = read('public/acts/companies/schedule-iii/index.html');
  assert.equal(page3.match(/<div class="grid/g).length, 66);
  assert.ok(!page3.includes('<pre class="table"'));
  assert.match(page3, /<th colspan="4">Reserves and Surplus<\/th>/);
  assert.match(page3, /<td class="i2">\(a\) Share capital<\/td><td><\/td><td><\/td><td><\/td>/);
  assert.match(page3, /<th>\[Total Income\]<\/th><th>Rounding off<\/th>/);
  assert.match(page3, /<td>\(b\) Other Equity<\/td>/);
  assert.match(page3, /<p class="note">Corrected by VidhiSangh: in India Code’s copy of this table/);
  assert.match(read('public/acts/companies/schedule-iv/index.html'), /<p>\(1\) uphold ethical standards of integrity and probity;<\/p>/);
  assert.match(read('public/sitemap.xml'), /\/acts\/companies\/section-378zo\//);
  // The Gazette's First Schedule has no first-conviction row for theft; the page says so.
  assert.match(read('public/acts/bns/section-303/index.html'), /it has no row for a first conviction/);
});

test('word diff: carried over, added and removed words', async () => {
  const { wordDiff, diffSummary, sectionWords } = await import('../scripts/section-diff.mjs');
  const same = wordDiff(sectionWords(['302. Whoever commits murder shall be punished.']), sectionWords(['103. (1) Whoever commits murder shall be punished.']));
  assert.deepEqual(same, [['ins', '(1)'], ['same', 'Whoever commits murder shall be punished.']]);
  assert.equal(diffSummary(same, 'IPC 302', 'BNS 103').verdict, 'BNS 103 is almost word for word the same as IPC 302.');
  const cut = wordDiff('a b c d e f g h i j'.split(' '), 'a b c x'.split(' '));
  assert.equal(diffSummary(cut, 'Old 1', 'New 1').verdict, '30% of the words of Old 1 are carried over into New 1; 7 words are not in it and 1 word is new.');
  assert.equal(wordDiff(new Array(3000).fill('w'), new Array(3000).fill('w'), 1000), null);
});
