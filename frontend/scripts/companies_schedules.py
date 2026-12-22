"""The Schedules to the Companies Act, 2013 (as enacted) from the Gazette PDF.

Writes content/schedules/companies.json, which build-act-pages.mjs turns into
/acts/companies/schedule-i/ … /schedule-vii/. Run once:
    python3 scripts/companies_schedules.py

The bundled PDF is the Gazette of 30 August 2013: the Schedules as enacted, before
later substitutions (Schedule VII in 2014 and after, Schedule III's Divisions, and
others). The pages say so.

Text comes from `pdftotext -layout`, which keeps the columns of the tables. Runs of
lines with a column gap become "table" blocks (shown preformatted); the rest is
joined back into paragraphs, using the first-line indent the layout keeps.
"""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDF = ROOT / 'public/bare-acts/companies.pdf'
OUT = ROOT / 'content/schedules/companies.json'
FIRST_PAGE, LAST_PAGE = 236, 294

TITLES = {
    'I': 'Forms of memorandum and articles of association',
    'II': 'Useful lives to compute depreciation',
    'III': 'Balance sheet and statement of profit and loss',
    'IV': 'Code for independent directors',
    'V': 'Appointment and remuneration of managerial persons',
    'VI': 'Infrastructural projects and facilities',
    'VII': 'Corporate social responsibility activities',
}
HEAD = re.compile(r'THE GAZETTE OF INDIA|^\s*\[?PART II\W*$|^\s*SEC\. 1\]\s*$|^\s*\d{1,3}\s*$')
SCHEDULE = re.compile(r'^\s*SCHEDULE ([IVX]+)\s*$')
REF = re.compile(r'^\s*[(\[]See (sections?) (.+?)[)\]]\s*$')
IMPRINT = re.compile(r'PRINTED BY|PUBLISHED BY|CONTROLLER OF PUBLICATIONS')
END = re.compile(r'^\s*—{3,}\s*$')  # the rule before the Secretary's signature
ENUM = re.compile(r'^(\(?[0-9]{1,3}[.)]|\(?[ivxlcIVXLC]{1,6}[.)]|\([a-z]{1,3}\)|\d+(st|nd|rd|th))\s+')
OPENER = re.compile(r'^([A-Z]\.\s+[A-Z][a-z]|\(?[0-9]{1,3}[.)]\s|\(?[ivxlcIVXLC]{1,6}[.)]\s|\([a-z]{1,3}\)\s|\d+(st|nd|rd|th)\b|Note|Explanation|Provided|TABLE)')


def pages() -> list[list[str]]:
    out = []
    for n in range(FIRST_PAGE, LAST_PAGE + 1):
        text = subprocess.run(['pdftotext', '-layout', '-f', str(n), '-l', str(n), str(PDF), '-'],
                              capture_output=True, text=True, check=True).stdout
        lines = [l.rstrip() for l in text.replace('\f', '').splitlines()]
        lines = [l for l in lines if not HEAD.search(l)]
        # The body margin: the least indent of full-length lines, leaving out the printer's imprint.
        full = [len(l) - len(l.lstrip()) for l in lines if len(l.strip()) >= 50 and not IMPRINT.search(l)]
        margin = min(full, default=0)
        lines = [l[min(margin, len(l) - len(l.lstrip())):] for l in lines]
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        out.append(lines)
    return out


def tabular(line: str) -> bool:
    s = ENUM.sub('', line.strip())
    return bool(re.search(r'\S {4,}\S', s))


def two_columns(text: str) -> dict | None:
    """A table of descriptions and one figure each (Schedule II's useful lives) as rows that wrap on a phone.

    A line with a figure ends a row; a numbered line without one starts a new row (a sub-heading when no
    figure follows); any other line continues the description above it."""
    def split(line: str) -> list[str]:
        line = line.strip()
        m = ENUM.match(line)  # "1.     Towers": the gap after an item number is not a column
        if m:
            line = m.group(1) + ' ' + line[m.end():]
        return re.split(r'\s{4,}', line)
    cells = [split(l) for l in text.splitlines() if l.strip()]
    figures = [c[1] for c in cells if len(c) == 2]
    if (max(len(c) for c in cells) > 2 or len(figures) < 5
            or sum(bool(re.fullmatch(r'\d+ [Yy]ears|-do-', f)) for f in figures) < 0.9 * len(figures)):
        return None
    rows: list[list[str]] = []
    pending: list[str] | None = None
    for c in cells:
        line = c[0]
        if pending is not None and (ENUM.match(line) or re.match(r'^[IVX]+\.', line)):
            rows.append([' '.join(pending), ''])
            pending = None
        pending = (pending or []) + [line]
        if len(c) == 2:
            rows.append([' '.join(pending), c[1]])
            pending = None
    if pending:
        rows.append([' '.join(pending), ''])
    for r in rows:  # a narrower gap before the figure ("… facilities   -do-")
        m = re.fullmatch(r'(.*\S)\s{2,}(\d+ [Yy]ears|-do-)', r[0])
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
        joins = joins or (last is not None and prev and not last.get('h') and not OPENER.match(s)
                          and re.match(r'[a-z]', s) and re.search(r'[a-z,]$', prev))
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
            if cur['no'] == 'VII':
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
        'edition': 'These are the Schedules as printed in the Gazette of 30 August 2013. Several have since been '
                   'amended or substituted (Schedule VII from 2014, Schedule III into Divisions I–III, Schedule V, '
                   'among others); check the current text on India Code before relying on them.',
        'source': 'Gazette of India, Extraordinary, Part II, Section 1, 30 August 2013 (Act 18 of 2013), '
                  'transcribed from public/bare-acts/companies.pdf by scripts/companies_schedules.py.',
        'schedules': schedules,
    }
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for sc in schedules:
        print(sc['id'], sc['ref'], sc['mentioned_in'], len(sc['blocks']), 'blocks,',
              sum('table' in b for b in sc['blocks']), 'preformatted tables,', sum('rows' in b for b in sc['blocks']), 'two-column')


if __name__ == '__main__':
    main()
