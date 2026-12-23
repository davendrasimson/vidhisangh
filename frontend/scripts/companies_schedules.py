"""The Schedules to the Companies Act, 2013, from India Code's consolidated text (as on 1 September 2026).

Writes content/schedules/companies.json, which build-act-pages.mjs turns into
/acts/companies/schedule-i/ … /schedule-vii/. Run once after the PDF changes:
    python3 scripts/companies_schedules.py

Text comes from `pdftotext -layout`, which keeps the columns of the tables. Runs of
lines with a column gap become "table" blocks (shown preformatted); the rest is
joined back into paragraphs, using the first-line indent the layout keeps.

Schedule III is mostly ruled tables (the formats of the balance sheet and the statement
of profit and loss, the notes' schedules): those are read cell by cell by
companies_tables.py (needs `pip install pdfplumber`) and become "grid" blocks, shown as
real tables; the text between them still comes from `pdftotext`, a strip of the page at a
time. India
Code's page furniture is removed: the diagonal "India Code" watermark, page numbers,
the amendment footnotes at the foot of each page and the footnote marks in the text
("1[", "2 ***"); the square brackets India Code puts round amended words stay.
(Until 22 Dec 2026 the bundled PDF was the 2013 Gazette, as enacted.)
"""
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / 'public/bare-acts/companies.pdf'
OUT = ROOT / 'content/schedules/companies.json'
EDITION = 'As on 1 September 2026'

TITLES = {
    'I': 'Forms of memorandum and articles of association',
    'II': 'Useful lives to compute depreciation',
    'III': 'Financial statements (balance sheet and statement of profit and loss)',
    'IV': 'Code for independent directors',
    'V': 'Appointment and remuneration of managerial persons',
    'VI': 'Infrastructural projects and facilities',
    'VII': 'Corporate social responsibility activities',
}
HEAD = re.compile(r'^\s*\d{1,3}\s*$|^\s*(e|od|aC|di|In)\s*$')  # page numbers, footnote marks on their own line, watermark
SCHEDULE = re.compile(r'^\s*SCHEDULE ([IVX]+)\s*$')
REF = re.compile(r'^\s*[(\[]See (sections?) (.+?)[)\]]\s*$')
IMPRINT = re.compile(r'PRINTED BY|PUBLISHED BY|CONTROLLER OF PUBLICATIONS')
END = re.compile(r'^\s*STATEMENT OF OBJECTS AND REASONS')  # what follows the last Schedule
WATERMARK_TAIL = re.compile(r'\s{3,}(e|od|aC|di|In)\s*$')
# The first amendment footnote at the foot of a page: '1. Subs. by Notifn. No. G.S.R. 627(E) …', '2. Paragraph 5 omitted by …'.
FOOTNOTE = re.compile(r'^\s*\d{1,3}\.\s?\S.*\b(Notifn\.|ibid|w\.e\.f\.|by Act\b|by s\.\s?\d|omitted by|Subs\.|Ins\.|G\.S\.R\.)')
MARK = re.compile(r'(?<![\w.(])\d{1,2}\s?(?=\[)|(?<![\w.(])\d{1,2}\s?(?=\*\s?\*\s?\*)')
ENUM = re.compile(r'^(\(?[0-9]{1,3}[.)]|\(?[ivxlcIVXLC]{1,6}[.)]|\([a-z]{1,3}\)|\d+(st|nd|rd|th))\s+')
OPENER = re.compile(r'^([A-Z]\.\s+[A-Z][a-z]|\(?[0-9]{1,3}[.)]\s|\(?[ivxlcIVXLC]{1,6}[.)]\s|\([a-z]{1,3}\)\s|\([a-z]{1,4}\)(?=[A-Z])|\([A-Z]{1,2}\)\s'
                    r'|\d+(st|nd|rd|th)\b|\d{1,2}\s+[A-Z][a-z]|•|Note|Explanation|Provided|TABLE)')


TABLE = '\x00TABLE '  # a line that stands for a ruled table: TABLE + its index in the list pages() returns


def clean(sheet: str, footnotes: bool = True) -> list[str]:
    """A page's (or a strip of a page's) lines, furniture removed."""
    # The watermark's letters: at a line's end, or inside a table between wide gaps (blanked, so columns stay).
    lines = [re.sub(r'(?<=   )(od|aC|di)(?=   |$)', lambda m: ' ' * len(m.group(0)), WATERMARK_TAIL.sub('', l.rstrip()))
             for l in sheet.splitlines()]
    # Footnotes: from the first footnote line in the lower part of the page to its end.
    body_end = next((k for k, l in enumerate(lines) if k > len(lines) * 0.3 and FOOTNOTE.match(l)), len(lines)) if footnotes else len(lines)
    lines = [MARK.sub('', l) for l in lines[:body_end] if not HEAD.search(l)]
    # The body margin: the least indent of full-length lines.
    full = [len(l) - len(l.lstrip()) for l in lines if len(l.strip()) >= 50 and not IMPRINT.search(l)]
    margin = min(full, default=0)
    lines = [l[min(margin, len(l) - len(l.lstrip())):] for l in lines]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def strip_of(sheet_no: int, top: float, bottom: float, width: float) -> str:
    """The text of a page between two heights (points from its top), laid out as `pdftotext -layout` does."""
    if bottom - top < 4:
        return ''
    return subprocess.run(['pdftotext', '-layout', '-f', str(sheet_no + 1), '-l', str(sheet_no + 1), '-x', '0', '-y', str(round(top)),
                           '-W', str(round(width)), '-H', str(round(bottom - top)), str(PDF), '-'],
                          capture_output=True, text=True, check=True).stdout.replace('\f', '')


def without_tables(sheet: str, sheet_no: int, found: dict, page, first: int) -> str:
    """The page's text as `pdftotext -layout` gives it whole (so its paragraphs are laid out as on any
    other page), with each ruled table's lines replaced by one TABLE line and the footnotes dropped.

    Which lines are a table's: the page is also read in strips (above, each table, between, below, the
    footnotes) and the whole page's lines are matched to the strips' lines, in order."""
    cuts = [0.0]
    for raw in found['tables']:
        cuts += [raw['top'] - 1, raw['bottom'] + 1]
    cuts += [found['foot'], page.height]
    key = lambda l: re.sub(r'\s', '', l)
    strips = [(key(l), k) for k, (a, b) in enumerate(zip(cuts, cuts[1:]))
              for l in strip_of(sheet_no, a, b, page.width).splitlines() if l.strip()]
    lines = sheet.splitlines()
    full = [n for n, l in enumerate(lines) if l.strip()]
    where: dict[int, int] = {}
    matcher = difflib.SequenceMatcher(None, [key(lines[n]) for n in full], [k for k, _ in strips], autojunk=False)
    for a, b, size in matcher.get_matching_blocks():
        for d in range(size):
            where[full[a + d]] = strips[b + d][1]
    # A line the strips word differently (a watermark letter at its end, a heading's cells in another order)
    # goes with the matched line before or after it, whichever strip has more of its words.
    text = {k: ''.join(key_ for key_, at in strips if at == k) for k in range(len(cuts) - 1)}
    for pos, n in enumerate(full):
        if n in where:
            continue
        before = where.get(full[pos - 1], 0) if pos else 0
        after = next((where[m] for m in full[pos + 1:] if m in where), before)
        share = lambda k: sum(w in text[k] for w in lines[n].split())
        where[n] = after if share(after) > share(before) else before
    out, done = [], set()
    for n, line in enumerate(lines):
        if not line.strip():
            out.append('')
            continue
        last = where[n]
        if last == len(cuts) - 2:
            continue  # footnotes, the page number
        if last % 2 == 0:
            out.append(line)
        elif last not in done:
            done.add(last)
            out += ['', f'{TABLE}{first + last // 2}', '']
    return '\n'.join(out)


def pages() -> tuple[list[list[str]], list[dict]]:
    """The pages from the first Schedule to the Statement of Objects and Reasons, furniture removed,
    and Schedule III's ruled tables (each stands in its page as a TABLE line)."""
    import pdfplumber  # pip install pdfplumber
    import companies_tables
    text = subprocess.run(['pdftotext', '-layout', str(PDF), '-'], capture_output=True, text=True, check=True).stdout
    sheets = text.split('\f')
    first = next(i for i, p in enumerate(sheets) if i > 100 and re.search(r'^\s*SCHEDULE I\s*$', p, re.M))
    last = next(i for i, p in enumerate(sheets) if i > first and re.search(r'^\s*STATEMENT OF OBJECTS AND REASONS', p, re.M))
    ruled = range(next(i for i, p in enumerate(sheets) if i > first and re.search(r'^\s*SCHEDULE III\s*$', p, re.M)),
                  next(i for i, p in enumerate(sheets) if i > first and re.search(r'^\s*SCHEDULE IV\s*$', p, re.M)))
    out, tables = [], []
    carried = False
    with pdfplumber.open(PDF) as pdf:
        for i in range(first, last + 1):
            found = companies_tables.page_tables(pdf.pages[i], carried) if i in ruled else {'tables': []}
            if not found['tables']:
                out.append(clean(sheets[i]))
                carried = False
                continue
            out.append(clean(without_tables(sheets[i], i, found, pdf.pages[i], len(tables))))
            for k, raw in enumerate(found['tables']):
                tables.append({'raw': raw, 'sheet': i, 'leads': k == 0 and found['lead'],
                               'trails': k == len(found['tables']) - 1 and found['trail']})
            carried = found['tables'][-1]['open'] and found['tables'][-1]['runs_on']
    return out, tables


def grids(tables: list[dict], vocabulary: set[str]) -> list[dict | None]:
    """The ruled tables built into rows; None for one that was joined to the table before it
    (the rest of a table that runs over the page)."""
    import companies_tables
    joiner = companies_tables.Joiner(vocabulary)
    out: list[dict | None] = []
    owner: list[int] = []  # the table each one ended up in
    for k, t in enumerate(tables):
        prev = tables[k - 1] if k else None
        follows = bool(prev) and t['leads'] and prev['trails'] and t['sheet'] == prev['sheet'] + 1
        runs_on = follows and companies_tables.same_columns(prev['raw'], t['raw'])
        table = companies_tables.build(t['raw'], joiner, continuation=runs_on)
        if runs_on and table and out[owner[-1]]:
            companies_tables.join(out[owner[-1]], table)
            out.append(None)
            owner.append(owner[-1])
            continue
        over = companies_tables.heading_over(prev['raw'], t['raw'], joiner) if follows and table else None
        if over:  # the first level of the heading is all the page before had of this table
            table['rows'] = over['rows'] + table['rows']
            out[k - 1] = None
        out.append(table)
        owner.append(k)
    return [companies_tables.finish(t) if t else None for t in out]


FIGURE = r'\[?\d+ [Yy]ears\]?|-do-'


# Other things a paragraph may open with, a wide gap after them: a bullet, "G.", "[JA.", "(A)", "5".
OPENS = re.compile(r'^(•|\[?[A-Z]{1,2}\.|\([A-Z]\)|\d{1,2})\s+')


def tabular(line: str) -> bool:
    s = OPENS.sub('', ENUM.sub('', line.strip()))
    # ... or a useful life printed on a line of its own, far to the right.
    return bool(re.search(r'\S {4,}\S', s)) or bool(re.fullmatch(rf'\s{{30,}}({FIGURE})\s*', line))


def two_columns(text: str) -> dict | None:
    """A table of descriptions and one figure each (Schedule II's useful lives) as rows that wrap on a phone.

    A line with a figure ends a row; a numbered line without one starts a new row (a sub-heading when no
    figure follows); any other line continues the description above it."""
    def split(line: str) -> list[str]:
        line = line.strip()
        m = ENUM.match(line)  # "1.     Towers": the gap after an item number is not a column
        if m:
            line = m.group(1) + ' ' + line[m.end():]
        parts = re.split(r'\s{4,}', line)
        if len(parts) > 2 and re.fullmatch(FIGURE, parts[-1]):  # a justified description with wide word gaps
            parts = [' '.join(parts[:-1]), parts[-1]]
        return parts
    cells = [split(l) for l in text.splitlines() if l.strip()]
    figures = [c[1] for c in cells if len(c) == 2]
    if (max(len(c) for c in cells) > 2 or len(figures) < 5
            or sum(bool(re.fullmatch(FIGURE, f)) for f in figures) < 0.9 * len(figures)):
        return None
    rows: list[list[str]] = []
    pending: list[str] | None = None
    carry = ''  # a figure printed just above the row it belongs to
    for c in cells:
        line = c[0]
        if len(c) == 1 and re.fullmatch(FIGURE, line):
            if pending is not None:
                rows.append([' '.join(pending), ''])
                pending = None
            carry = line
            continue
        starts = bool(ENUM.match(line) or re.match(r'^\[?[IVX]+\.', line) or re.match(r'^\[\(', line))
        if pending is not None and starts:
            rows.append([' '.join(pending), carry])
            pending, carry = None, ''
        # The figure can sit on a row's first line, the rest of the description wrapping below it.
        if pending is None and not starts and len(c) == 1 and rows and rows[-1][1] and len(rows) > 1:
            rows[-1][0] += ' ' + line
            continue
        pending = (pending or []) + [line]
        if len(c) == 2:
            rows.append([' '.join(pending), c[1]])
            pending = None
    if pending:
        rows.append([' '.join(pending), carry])
    for r in rows:  # '[(b) … 25 Years]': the amendment bracket closes after the figure
        if r[1].endswith(']') and not r[1].startswith('['):
            r[:] = [r[0] + ']', r[1][:-1]]
    for r in rows:  # a narrower gap before the figure ("… facilities   -do-")
        m = re.fullmatch(rf'(.*\S)\s{{2,}}({FIGURE})', r[0])
        if m and not r[1]:
            r[:] = [m.group(1), m.group(2)]
    return {'rows': rows}


def side_by_side(text: str) -> dict | None:
    """A table the print sets as two columns of text with no rules (Schedule III's "rounding off"):
    the same {'grid': …} a ruled table gives. None when the lines do not share one gap."""
    lines = [l for l in text.splitlines() if l.strip()]
    width = max(len(l) for l in lines)
    # The gap: the widest run of positions that are blank in every line.
    blank = [all(len(l) <= k or l[k] == ' ' for l in lines) for k in range(width)]
    runs, start = [], None
    for k, b in enumerate(blank + [False]):
        if b and start is None:
            start = k
        elif not b and start is not None:
            if start > 0:
                runs.append((k - start, start, k))
            start = None
    if not runs or max(runs)[0] < 3:
        return None
    _, a, b = max(runs)
    rows: list[list[str]] = []
    for l in lines:
        left, right = l[:a].strip(), l[b:].strip()
        if left or not rows:
            rows.append([left, right])
        else:
            rows[-1][1] += ' ' + right
    if len(rows) < 2 or not all(l and r for l, r in rows):
        return None
    return {'grid': {'cols': 2, 'rows': [[{'t': MARK.sub('', c), **({'h': 1} if k == 0 else {})} for c in row] for k, row in enumerate(rows)]}}


# India Code's PDF (as on 1 September 2026) garbles one table: in the Division II balance sheet the rows from
# "EQUITY AND LIABILITIES" to the total are out of order. The "Equity" items are not printed at all, the
# Trade Payables entry substituted in 2018 is printed once at the head of the column and once in place, and
# "(ii) Trade payables" under Current liabilities is left unsubstituted. These rows are therefore set from
# the notifications themselves (checked 23 Dec 2026): G.S.R. 404(E) of 6 April 2016 (the table), G.S.R. 1022(E)
# of 11 October 2018 ("Trade payables" substituted "at both the places where they occur") and G.S.R. 207(E)
# of 24 March 2021 ("(ia) Lease liabilities" inserted after (i) in both). Square brackets as India Code uses them.
TRADE_PAYABLES = [('(ii) [Trade Payables:-', 1), ('(A) total outstanding dues of micro enterprises and small enterprises; and', 2),
                  ('(B) total outstanding dues of creditors other than micro enterprises and small enterprises.]', 2)]
DIVISION_II_LIABILITIES = [
    ('', 'EQUITY AND LIABILITIES', 'b'), ('', 'Equity', 'b'), ('', '(a) Equity Share capital', 0), ('', '(b) Other Equity', 0),
    ('', 'LIABILITIES', 'b'),
    ('(1)', 'Non-current liabilities', 'b'), ('', '(a) Financial Liabilities', 0), ('', '(i) Borrowings', 1), ('', '[(ia) Lease liabilities]', 1),
    *[('', t, i) for t, i in TRADE_PAYABLES],
    ('', '(iii) Other financial liabilities (other than those specified in item (b), to be specified)', 1),
    ('', '(b) Provisions', 0), ('', '(c) Deferred tax liabilities (Net)', 0), ('', '(d) Other non-current liabilities', 0),
    ('(2)', 'Current liabilities', 'b'), ('', '(a) Financial Liabilities', 0), ('', '(i) Borrowings', 1), ('', '[(ia) Lease liabilities]', 1),
    *[('', t, i) for t, i in TRADE_PAYABLES],
    ('', '(iii) Other financial liabilities (other than those specified in item (c)', 1),
    ('', '(b) Other current liabilities', 0), ('', '(c) Provisions', 0), ('', '(d) Current Tax Liabilities (Net)', 0),
]
DIVISION_II_NOTE = ('Corrected by VidhiSangh: in India Code’s copy of this table the rows from “EQUITY AND LIABILITIES” to the total are '
                    'out of order (the Equity items are not printed and the Trade Payables entry is misplaced). Those rows are given here '
                    'as notified: G.S.R. 404(E) of 6 April 2016, as amended by G.S.R. 1022(E) of 11 October 2018 (Trade Payables) and '
                    'G.S.R. 207(E) of 24 March 2021 (Lease liabilities).')


def correct_division_ii(tables: list[dict | None]) -> None:
    """Sets the Equity and Liabilities rows of the Division II balance sheet from the notifications (see above).
    Stops if India Code's copy no longer reads as it did when this was checked: then the correction needs a fresh look."""
    table = next(t for t in tables if t and any(len(r) > 1 and r[1]['t'] == 'Total Equity and Liabilities' for r in t['rows'])
                 and any(len(r) > 1 and r[1]['t'].startswith('ASSETS') for r in t['rows']))
    label = [r[1]['t'] if len(r) > 1 else '' for r in table['rows']]
    a, b = label.index('Total Assets') + 1, label.index('Total Equity and Liabilities')
    printed = ' / '.join(label[a:b])
    if '(a) EQUITY and LIABILITIES' not in printed or 'Other Equity' in printed or printed.count('[Trade Payables') != 2:
        raise SystemExit('The Division II balance sheet no longer reads as it did on 23 Dec 2026: review correct_division_ii().\n' + printed)
    rows = []
    for number, text, style in DIVISION_II_LIABILITIES:
        cell = {'t': text, **({'b': 1} if style == 'b' else {'i': style} if style else {})}
        rows.append([{'t': number}, cell] + [{'t': ''} for _ in range(table['cols'] - 2)])
    table['rows'][a:b] = rows
    table['note'] = DIVISION_II_NOTE


def blocks(lines: list[str], tables: list[dict | None] | None = None) -> list[dict]:
    """Table runs as preformatted blocks; the rest as paragraphs; a TABLE line as its ruled table."""
    if any(l.startswith(TABLE) for l in lines):
        out, run = [], []
        for l in lines + [TABLE]:
            if not l.startswith(TABLE):
                run.append(l)
                continue
            out += [side_by_side(b['table']) or b if 'table' in b else b for b in blocks(run)]
            run = []
            table = tables[int(l[len(TABLE):])] if l != TABLE else None
            if table:
                out.append({'grid': table})
        return out
    # Mark table rows; a table run spans up to 3 untabular lines between rows (wrapped cells, sub-heads).
    idx = [i for i, l in enumerate(lines) if l.strip() and tabular(l)]
    runs, start = [], None
    for k, i in enumerate(idx):
        if start is None:
            start = i
            # The row's first line may have no gap yet (a wrapped first cell): take it in, back to a sentence end.
            while start > 0 and lines[start - 1].strip() and not re.search(r'[.:;—]$', lines[start - 1].strip()):
                start -= 1
        nxt = idx[k + 1] if k + 1 < len(idx) else None
        if nxt is None or sum(1 for l in lines[i + 1:nxt] if l.strip()) > 6:
            # The last cell may wrap on to lines of its own, set under it.
            under = len(lines[i]) - len(re.split(r'\s{4,}', lines[i])[-1])
            while (i + 1 < len(lines) and lines[i + 1].strip() and under > 30
                   and abs(len(lines[i + 1]) - len(lines[i + 1].lstrip()) - under) <= 2):
                i += 1
            runs.append((start, i))
            start = None
    in_table = {}
    for a, b in runs:
        # A lone row with a gap is usually a justified heading, not a table.
        if sum(1 for l in lines[a:b + 1] if l.strip() and tabular(l)) >= 2:
            for i in range(a, b + 1):
                in_table[i] = (a, b)
    out: list[dict] = []
    i = 0
    prev, prev_indent = '', 0
    while i < len(lines):
        if i in in_table:
            a, b = in_table[i]
            rows = lines[a:b + 1]
            cut = min(len(r) - len(r.lstrip()) for r in rows if r.strip())
            text = '\n'.join(r[cut:] for r in rows).strip('\n')
            out.append(two_columns(text) or {'table': text})
            i = b + 1
            prev = ''
            continue
        line = lines[i]
        s = line.strip()
        i += 1
        if not s:
            prev = ''
            continue
        if re.fullmatch(r'[\d\s]+', s):  # a table's column numbers repeated at the top of a page
            continue
        indent = len(line) - len(line.lstrip())
        heading = s.isupper() and len(s) < 90 and not ENUM.match(s)
        last = out[-1] if out and 'p' in out[-1] else None
        # A continuation sits left of an indented first line, or hangs right of an item's number.
        joins = (last is not None and prev and not heading and not last.get('h')
                 and not OPENER.match(s) and indent != last['_indent']
                 and prev_indent <= 15  # nothing runs on after a centred line
                 and not (len(prev) < 40 and s[:1].isupper())  # nor a new sentence after a short heading line
                 and (len(prev) >= 60 or re.search(r'[a-z,]$', prev)))
        # A lowercase start after a line that stopped mid-sentence is always a run-on, at any indent.
        # (Blank lines left by the watermark or a page break do not stop it.)
        joins = joins or (last is not None and not last.get('h') and not OPENER.match(s)
                          and re.match(r'[a-z]', s) and re.search(r'[a-z,]$', last['p']))
        # … and so is any line after a full line that stops on a word no sentence ends with.
        joins = joins or (last is not None and bool(prev) and not heading and not last.get('h') and not OPENER.match(s)
                          and ((len(prev) >= 70 and bool(re.search(r'\b(section|of|the|and|or|to|in|for|by|with|Further)$', prev)))
                               or (len(prev) >= 95 and prev[-1].isalnum() and prev_indent <= 15 and s.split()[0] != prev.split()[0])))  # … or one set to the full measure
        if joins:
            last['p'] += ('' if last['p'].endswith(('-', '/')) else ' ') + s
        elif heading and last is not None and last.get('h') and prev:
            last['p'] += ' ' + s  # a heading printed on two lines
        else:
            out.append({'p': s, '_indent': indent, **({'h': True} if heading else {})})
        prev, prev_indent = s, indent
    for b in out:
        b.pop('_indent', None)
        if 'p' in b:
            b['p'] = re.sub(r'\s{2,}', ' ', b['p'])  # the gap the layout leaves after "(a)"
    return out


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sheets, tables = pages()
    lines = [l for page in sheets for l in page]
    # Whole words, to close up the ones a narrow column broke: the Act's sections and the Schedules' own text.
    words = ' '.join(l for l in lines if not l.startswith(TABLE))
    words += ' '.join(p for s in json.loads((ROOT / 'content/acts/companies.json').read_text(encoding='utf-8'))['sections'] for p in s['paragraphs'])
    built = grids(tables, {w.lower().strip('.,;:()[]*') for w in words.split()})
    correct_division_ii(built)
    found, cur = [], None
    for line in lines:
        m = SCHEDULE.match(line)
        if m:
            cur = {'no': m.group(1), 'ref': None, 'lines': []}
            found.append(cur)
        elif cur is None:
            continue
        elif END.match(line):
            break
        elif cur['ref'] is None and REF.match(line):
            cur['ref'] = line.strip()[1:-1].strip()
        else:
            cur['lines'].append(line)
    assert [s['no'] for s in found] == list(TITLES), [s['no'] for s in found]
    schedules = []
    for s in found:
        cited = re.findall(r'\d+', re.sub(r'\(\d+\)', '', REF.match(f'({s["ref"]})').group(2)))
        schedules.append({
            'id': f'schedule-{s["no"].lower()}', 'number': s['no'],
            'title': f'Schedule {s["no"]}: {TITLES[s["no"]]}', 'ref': s['ref'],
            'mentioned_in': list(dict.fromkeys(cited)), 'blocks': blocks(s['lines'], built),
        })
    doc = {
        'act': 'companies',
        'as_on': 'as amended up to 1 September 2026',
        'source': f'India Code, the Companies Act, 2013 (18 of 2013) {EDITION.lower()}, '
                  'transcribed from public/bare-acts/companies.pdf by scripts/companies_schedules.py.',
        'schedules': schedules,
    }
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for sc in schedules:
        print(sc['id'], sc['ref'], sc['mentioned_in'], len(sc['blocks']), 'blocks,',
              sum('table' in b for b in sc['blocks']), 'preformatted tables,', sum('rows' in b for b in sc['blocks']), 'two-column,',
              sum('grid' in b for b in sc['blocks']), 'ruled')


if __name__ == '__main__':
    main()
