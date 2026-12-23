"""The Schedules to the Companies Act, 2013, from India Code's consolidated text (as on 1 September 2026).

Writes content/schedules/companies.json, which build-act-pages.mjs turns into
/acts/companies/schedule-i/ … /schedule-vii/. Run once after the PDF changes:
    python3 scripts/companies_schedules.py

Text comes from `pdftotext -layout`, which keeps the columns of the tables. Runs of
lines with a column gap become "table" blocks (shown preformatted); the rest is
joined back into paragraphs, using the first-line indent the layout keeps. India
Code's page furniture is removed: the diagonal "India Code" watermark, page numbers,
the amendment footnotes at the foot of each page and the footnote marks in the text
("1[", "2 ***"); the square brackets India Code puts round amended words stay.
(Until 22 Dec 2026 the bundled PDF was the 2013 Gazette, as enacted.)
"""
import json
import re
import subprocess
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
OPENER = re.compile(r'^([A-Z]\.\s+[A-Z][a-z]|\(?[0-9]{1,3}[.)]\s|\(?[ivxlcIVXLC]{1,6}[.)]\s|\([a-z]{1,3}\)\s|\d+(st|nd|rd|th)\b|Note|Explanation|Provided|TABLE)')


def pages() -> list[list[str]]:
    """The pages from the first Schedule to the Statement of Objects and Reasons, furniture removed."""
    text = subprocess.run(['pdftotext', '-layout', str(PDF), '-'], capture_output=True, text=True, check=True).stdout
    sheets = text.split('\f')
    first = next(i for i, p in enumerate(sheets) if i > 100 and re.search(r'^\s*SCHEDULE I\s*$', p, re.M))
    last = next(i for i, p in enumerate(sheets) if i > first and re.search(r'^\s*STATEMENT OF OBJECTS AND REASONS', p, re.M))
    out = []
    for sheet in sheets[first:last + 1]:
        # The watermark's letters: at a line's end, or inside a table between wide gaps (blanked, so columns stay).
        lines = [re.sub(r'(?<=   )(od|aC|di)(?=   |$)', lambda m: ' ' * len(m.group(0)), WATERMARK_TAIL.sub('', l.rstrip()))
                 for l in sheet.splitlines()]
        # Footnotes: from the first footnote line in the lower part of the page to its end.
        body_end = next((k for k, l in enumerate(lines) if k > len(lines) * 0.3 and FOOTNOTE.match(l)), len(lines))
        lines = [MARK.sub('', l) for l in lines[:body_end] if not HEAD.search(l)]
        # The body margin: the least indent of full-length lines.
        full = [len(l) - len(l.lstrip()) for l in lines if len(l.strip()) >= 50 and not IMPRINT.search(l)]
        margin = min(full, default=0)
        lines = [l[min(margin, len(l) - len(l.lstrip())):] for l in lines]
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        out.append(lines)
    return out


FIGURE = r'\[?\d+ [Yy]ears\]?|-do-'


def tabular(line: str) -> bool:
    s = ENUM.sub('', line.strip())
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


def blocks(lines: list[str]) -> list[dict]:
    """Table runs as preformatted blocks; the rest as paragraphs."""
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
        if joins:
            last['p'] += ('' if last['p'].endswith(('-', '/')) else ' ') + s
        elif heading and last is not None and last.get('h') and prev:
            last['p'] += ' ' + s  # a heading printed on two lines
        else:
            out.append({'p': s, '_indent': indent, **({'h': True} if heading else {})})
        prev, prev_indent = s, indent
    for b in out:
        b.pop('_indent', None)
    return out


def main() -> None:
    lines = [l for page in pages() for l in page]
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
            'mentioned_in': list(dict.fromkeys(cited)), 'blocks': blocks(s['lines']),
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
              sum('table' in b for b in sc['blocks']), 'preformatted tables,', sum('rows' in b for b in sc['blocks']), 'two-column')


if __name__ == '__main__':
    main()
