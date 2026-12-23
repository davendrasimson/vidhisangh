"""The ruled tables of Schedule III to the Companies Act, read cell by cell from India Code's PDF.

Used by companies_schedules.py. `pdftotext -layout` keeps a table's columns only as spaces, which is
why Schedule III's formats used to be shown preformatted. Here the cells come from the rules the PDF
draws (pdfplumber: `pip install pdfplumber`, needed by this script only):

  * a fully ruled grid: pdfplumber's cells, with the row and column spans of merged cells;
  * a statement format ruled across only (the Division I balance sheet and statement of profit and
    loss, the consolidated-statements table): the columns are where the rules are broken, the rows
    are the items of the first column.

A tall cell that lists many items (a balance sheet's "Particulars") is split into one row an item,
with the item's indent kept. `page_tables()` finds a page's tables, `build()` turns one into rows and
`join()` adds the part of a table that runs on to the next page.

A table is a dict: {'cols': n, 'rows': [[cell, …], …]}; a cell is {'t': text} plus, when they
apply, 'cs'/'rs' (spans), 'h' (heading cell), 'b' (bold) and 'i' (indent level). Lines inside a cell
are separated by a newline. 'lab' is the column that carries the items (the widest on a page).
"""
import re
from statistics import median

WATERMARK = 'Helvetica-Bold'  # the diagonal "IndiaCode"
ITEM = re.compile(r'^\[?(\((?:[a-z]{1,2}|[A-Z]{1,2}|[ivxl]{1,5}|[IVX]{1,5}|\d{1,2})\)|[IVX]{1,5}\.|[A-Z]\.|\d{1,2}\.)(\s|$|(?=[A-Z]))')
MARK = re.compile(r'(?<![\w.(])\d{1,2}\s?(?=\[)|(?<![\w.(])\d{1,2}\s?(?=\*\s?\*\s?\*)')
NUMBERS = re.compile(r'\(?\d{1,2}\)?(\s*=.*)?')
# Syllables India Code's PDF prints twice where a narrow column broke a word.
MISPRINTS = {'Invest-vest- ments': 'Investments', 'Invest-vest-ments': 'Investments',
             'Impair- pair-ment': 'Impairment', 'Impair-pair-ment': 'Impairment'}
CLIPPED = {'ent': 'Parent'}  # a cell whose first letters the print cut off
# Whole words that Schedule III uses only inside its tables, where a narrow column may break them.
TABLE_WORDS = {'amortised'}


def _near(values: list[float], tol: float = 2.5) -> list[float]:
    """Sorted values with those closer than `tol` merged."""
    out: list[float] = []
    for v in sorted(values):
        if out and v - out[-1] <= tol:
            continue
        out.append(v)
    return out


def _index(edges: list[float], v: float) -> int:
    return min(range(len(edges)), key=lambda k: abs(edges[k] - v))


def _text(words: list[dict]) -> str:
    out = ''
    for k, w in enumerate(words):
        prev = words[k - 1] if k else None
        # Small capitals ("T" + "OTAL") are two runs of type, not two words.
        small_caps = (prev is not None and re.fullmatch(r'[A-Z]', prev['text']) and w['text'].isupper()
                      and w['size'] < 0.92 * prev['size'])
        out += ('' if small_caps or not out else ' ') + w['text']
    return re.sub(r'\(\s?([A-Za-z0-9]{1,4})\s?\)', r'(\1)', out)  # an italic "( a )"


def _lines(chars: list[dict]) -> list[dict]:
    """The characters of one cell as lines of words. (Done here, not by pdfplumber: in a table set
    in small type the lines of neighbouring cells sit closer than its line tolerance.)"""
    rows: list[list[dict]] = []
    for c in sorted(chars, key=lambda c: (c['bottom'], c['x0'])):
        if rows and abs(c['bottom'] - rows[-1][0]['bottom']) <= 0.3 * max(c['size'], 5):
            rows[-1].append(c)
        else:
            rows.append([c])
    lines = []
    for row in rows:
        row.sort(key=lambda c: c['x0'])
        words: list[dict] = []
        cur = None
        for c in row:
            if c['text'].isspace():
                cur = None
                continue
            if cur is None or c['x0'] - cur['x1'] > 0.22 * c['size']:
                cur = {'text': '', 'x0': c['x0'], 'x1': c['x1'], 'top': c['top'], 'bottom': c['bottom'],
                       'size': c['size'], 'bold': 0, 'n': 0}
                words.append(cur)
            cur['text'] += c['text']
            cur['x1'] = max(cur['x1'], c['x1'])
            cur['top'], cur['bottom'] = min(cur['top'], c['top']), max(cur['bottom'], c['bottom'])
            cur['bold'] += 'Bold' in c['fontname']
            cur['n'] += 1
        if words:
            lines.append({'words': words})
    for l in lines:
        _measure(l)
    lines = [l for l in lines if l['text']]
    # A footnote mark is raised: a small figure that sits in the upper part of the line it belongs to.
    marks = [a for a in lines if re.fullmatch(r'\d{1,2}', a['text'])
             and any(b is not a and b['top'] < a['bottom'] < b['bottom'] - 1 and a['size'] < 0.9 * b['size'] for b in lines)]
    return [l for l in lines if not any(l is m for m in marks)]


def _measure(l: dict) -> None:
    ws = l['words']
    l['text'] = _text(ws)
    if not ws:
        return
    l['top'], l['bottom'] = min(w['top'] for w in ws), max(w['bottom'] for w in ws)
    l['x0'], l['x1'] = ws[0]['x0'], ws[-1]['x1']
    l['size'] = max(w['size'] for w in ws)
    l['bold'] = sum(w['bold'] for w in ws) > sum(w['n'] for w in ws) / 2


def _caps(s: str) -> bool:
    letters = re.sub(r'[^A-Za-z]', '', re.sub(r'\b(and|of|the|or)\b', '', ITEM.sub('', s)))
    return len(letters) >= 4 and letters.isupper()


DASHES = ('-', '–', '—')
# Labels the print breaks after their first word although the next word had room.
TOGETHER = re.compile(r'(Minority|Non-controlling|Joint)$')
# … and the labels of the consolidated-statements tables, each a line of its own.
LABEL = re.compile(r'(Parent|Subsidiaries|Associates|Joint Ventures|Indian|Foreign|Total)\b')


class Joiner:
    """Joins the lines a cell's text was wrapped onto, closing up words the PDF broke in two."""

    def __init__(self, vocabulary: set[str]):
        self.words = vocabulary | TABLE_WORDS

    def known(self, w: str) -> bool:
        return w.lower().strip('.,;:()[]*') in self.words

    def join(self, lines: list[str]) -> str:
        out = ''
        for s in lines:
            s = s.strip()
            if not s:
                continue
            if not out:
                out = s
                continue
            a, b = out.split()[-1], s.split()[0]
            if a.endswith('-') and len(a) > 1 and b[:1].islower():
                # "Compre-" + "hensive" is one word; "Non-" + "current" keeps its hyphen.
                out = out[:-1] + s if self.known(a[:-1] + b) and not self.known(a + b) else out + s
            elif (b[:1].islower() and a[-1:].isalpha() and self.known(a + b)
                  and (not self.known(a) or not self.known(b) or len(b.strip('.,;:)')) == 1)):
                out += s  # "Comprehen" + "sive", "instrument" + "s": a narrow column broke the word
            else:
                out += ' ' + s
        out = MARK.sub('', re.sub(r'\s+', ' ', out)).strip()
        for wrong, right in MISPRINTS.items():
            out = out.replace(wrong, right)
        # A word broken inside a line ("securi- ties", "Comprehensiv e").
        out = re.sub(r'\b([A-Za-z]{3,})- ([a-z]{2,})\b',
                     lambda m: m.group(1) + m.group(2) if self.known(m.group(1) + m.group(2)) and not self.known(m.group(2)) else m.group(0), out)
        out = re.sub(r'\b([A-Za-z]{3,}) ([a-z]{1,6})\b',
                     lambda m: m.group(1) + m.group(2) if self.known(m.group(1) + m.group(2)) and not self.known(m.group(1)) else m.group(0), out)
        return out


def _chars(page) -> list[dict]:
    return [c for c in page.chars if c['fontname'].split('+')[-1] != WATERMARK and c.get('upright', True)]


def _grid_cells(table) -> tuple[list[float], list[float], list[dict]]:
    """A ruled grid's column edges, row edges and cells (with spans)."""
    boxes = [c for c in table.cells if c]
    xs = _near([b[0] for b in boxes] + [b[2] for b in boxes])
    ys = _near([b[1] for b in boxes] + [b[3] for b in boxes])
    cells = []
    for x0, top, x1, bottom in boxes:
        c0, c1, r0, r1 = _index(xs, x0), _index(xs, x1), _index(ys, top), _index(ys, bottom)
        if c1 > c0 and r1 > r0:
            cells.append({'r': r0, 'c': c0, 'rs': r1 - r0, 'cs': c1 - c0, 'box': (x0, top, x1, bottom)})
    return xs, ys, cells


def _rules(page, taken: list[tuple]) -> list[dict]:
    """Rules across the page that belong to no ruled grid: [{'y', 'xs': the breaks along it}]."""
    by_y: dict[int, list[tuple[float, float]]] = {}
    for r in page.rects:
        if r['bottom'] - r['top'] > 1.5 or any(b[1] - 3 <= r['top'] <= b[3] + 3 for b in taken):
            continue
        by_y.setdefault(round(r['top']), []).append((r['x0'], r['x1']))
    out: list[dict] = []
    for y, segs in sorted(by_y.items()):
        if max(b for _, b in segs) - min(a for a, _ in segs) < 300 or len(segs) < 3:
            continue  # the footnote rule, an underline
        if out and y - out[-1]['y'] <= 2:
            continue
        out.append({'y': float(y), 'xs': _near([a for a, _ in segs] + [b for _, b in segs], 3)})
    # A break that only one rule has is a slip of the drawing, not a column.
    for r in out:
        r['xs'] = [x for x in r['xs'] if len(out) < 2 or sum(any(abs(x - o) <= 3 for o in q['xs']) for q in out) > 1]
    return out


def _open_cells(rules: list[dict], chars: list[dict], top: float | None, bottom: float | None):
    """Cells of a format ruled across only. `top`/`bottom`: where its body runs to when the page
    cuts it (no rule closes it there). Returns the edges, the cells and the number of heading rows."""
    xs = max((r['xs'] for r in rules), key=len)
    ys: list[float] = []
    cells: list[dict] = []
    bands = [(a['y'], b['y'], a['xs'], b['xs']) for a, b in zip(rules, rules[1:])]
    if top is not None:
        bands.insert(0, (top, rules[0]['y'], rules[0]['xs'], rules[0]['xs']))
    if bottom is not None:
        bands.append((rules[-1]['y'], bottom, rules[-1]['xs'], rules[-1]['xs']))
    head = None
    for y0, y1, upper, lower in bands:
        inside = [c for c in chars if y0 - 1 <= (c['top'] + c['bottom']) / 2 <= y1 + 1 and xs[0] - 8 <= c['x0'] <= xs[-1] + 8
                  and not c['text'].isspace()]
        if not inside:
            continue  # the gap the printer left between a table's two parts
        if head is None and all(c['text'].isdigit() for c in inside):
            head = len(_near(ys, 1)) - 1 if ys else 0  # the row of column numbers ends the heading
        split = None
        if len(upper) < len(lower):
            # A heading in two levels: the upper rule is broken into fewer columns than the lower one.
            groups = [(a, b) for a, b in zip(upper, upper[1:]) if sum(a + 3 < x < b - 3 for x in lower)]
            tops = sorted({round(l['top']) for a, b in groups
                           for l in _lines([c for c in inside if a <= (c['x0'] + c['x1']) / 2 <= b])})
            gaps = [(q - p, (p + q) / 2 + 5) for p, q in zip(tops, tops[1:])]
            split = max(gaps)[1] if gaps else None
        if split:
            ys += [y0, split, y1]
            for a, b in zip(upper, upper[1:]):
                subs = [x for x in lower if a - 3 <= x <= b + 3]
                if len(subs) <= 2:
                    cells.append({'box': (a, y0, b, y1)})
                else:
                    cells.append({'box': (a, y0, b, split)})
                    cells += [{'box': (p, split, q, y1)} for p, q in zip(subs, subs[1:])]
        else:
            ys += [y0, y1]
            cells += [{'box': (a, y0, b, y1)} for a, b in zip(lower, lower[1:])]
    ys = _near(ys, 1)
    for c in cells:
        x0, y0, x1, y1 = c['box']
        c.update(r=_index(ys, y0), c=_index(xs, x0))
        c.update(rs=_index(ys, y1) - c['r'], cs=_index(xs, x1) - c['c'])
    return xs, ys, [c for c in cells if c['rs'] > 0 and c['cs'] > 0], head


def page_tables(page, carried: bool) -> dict:
    """The page's tables, top to bottom, not yet built into rows. `carried`: the page before ended
    inside a format ruled across only, which goes on from the top of this one.

    Returns {'tables': [raw, …], 'lead': the page opens with a table, 'trail': it ends with one,
    'foot': where the body ends (the footnote rule, or the page number)}."""
    chars = _chars(page)
    # The body ends at the footnote rule; with no footnotes, at the page number (the last line, three figures).
    lowest = max((c['bottom'] for c in chars if not c['text'].isspace()), default=page.height)
    number = [c for c in chars if not c['text'].isspace() and c['bottom'] > lowest - 3]
    foot = min((r['top'] for r in page.rects if r['bottom'] - r['top'] < 1.5 and 130 < r['x1'] - r['x0'] < 160 and r['x0'] < 60 and r['top'] > 300),
               default=min(c['top'] for c in number) - 1 if number and len(number) <= 3 and all(c['text'].isdigit() for c in number) else page.height)
    body = [c for c in chars if c['bottom'] < foot and not c['text'].isspace()]
    out = []
    found = page.find_tables()
    for t in found:
        xs, ys, cells = _grid_cells(t)
        if len(xs) < 3:
            continue  # a boxed paragraph
        for c in cells:
            x0, y0, x1, y1 = c['box']
            c['lines'] = _lines([ch for ch in chars if x0 - 0.5 <= (ch['x0'] + ch['x1']) / 2 <= x1 + 0.5
                                 and y0 - 0.5 <= (ch['top'] + ch['bottom']) / 2 <= y1 + 0.5])
        per_row: dict[int, int] = {}
        for c in cells:
            per_row[c['r']] = per_row.get(c['r'], 0) + 1
        if max(per_row.values(), default=0) < 2 or not any(c['lines'] for c in cells):
            continue  # a paragraph in a frame: one cell a row
        out.append({'top': t.bbox[1], 'bottom': t.bbox[3], 'xs': xs, 'ys': ys, 'cells': cells, 'head': None, 'open': False, 'runs_on': False})
    if out:
        # Words a cell of the last row had no room for are in the PDF below the table's last rule
        # (the print clips them): they belong to that cell.
        last = out[-1]
        under = [c for c in body if (c['top'] + c['bottom']) / 2 > last['bottom'] + 0.5]
        for k in range(len(last['xs']) - 1):
            a, b = last['xs'][k], last['xs'][k + 1]
            cell = next((c for c in last['cells'] if c['c'] == k and c['cs'] == 1 and c['r'] + c['rs'] == len(last['ys']) - 1), None)
            if under and cell and b - a < 200 and all(a - 2 <= c['x0'] and c['x1'] <= b + 2 for c in under) \
                    and min(c['top'] for c in under) - last['bottom'] < 40:
                x0, y0, x1, _ = cell['box']
                cell['box'] = (x0, y0, x1, max(c['bottom'] for c in under) + 1)
                cell['lines'] += _lines(under)
                last['bottom'] = cell['box'][3]
                break
        else:
            # … or a word each from several cells (a heading cut by the foot of the page).
            foot_row = [c for c in last['cells'] if c['r'] + c['rs'] == len(last['ys']) - 1]
            home = lambda ch: next((c for c in foot_row if c['box'][0] <= (ch['x0'] + ch['x1']) / 2 <= c['box'][2]), None)
            homes = [home(ch) for ch in under]
            if (under and len(under) < 60 and all(homes) and len({id(h) for h in homes}) > 1
                    and max(sum(h is c for h in homes) for c in foot_row) <= 25 and min(c['top'] for c in under) - last['bottom'] < 40):
                for cell in foot_row:
                    mine = [ch for ch in under if home(ch) is cell]
                    if mine:
                        cell['lines'] += _lines(mine)
                last['bottom'] = max(c['bottom'] for c in under) + 1
    rules = _rules(page, [t.bbox for t in found])
    if rules:
        above = [c for c in body if c['bottom'] < rules[0]['y'] - 1]
        top = min(c['top'] for c in above) - 2 if carried and above else None
        # The format is open at the foot of the page when its last rule is the one under the column numbers.
        last_band = [c['text'] for c in body if len(rules) > 1 and rules[-2]['y'] < (c['top'] + c['bottom']) / 2 < rules[-1]['y']]
        below = [c for c in body if c['top'] > rules[-1]['y'] and rules[-1]['xs'][0] - 8 <= c['x0'] <= rules[-1]['xs'][-1] + 8]
        runs_on = bool(below) and bool(last_band) and all(t.isdigit() for t in last_band)
        bottom = max(c['bottom'] for c in below) + 2 if runs_on else None
        xs, ys, cells, head = _open_cells(rules, body, top, bottom)
        for c in cells:
            x0, y0, x1, y1 = c['box']
            c['lines'] = _lines([ch for ch in body if x0 - 1 <= (ch['x0'] + ch['x1']) / 2 <= x1 + 1
                                 and y0 - 1 <= (ch['top'] + ch['bottom']) / 2 <= y1 + 1])
        if any(c['lines'] for c in cells):
            out.append({'top': ys[0], 'bottom': ys[-1], 'xs': xs, 'ys': ys, 'cells': cells, 'head': head, 'open': True, 'runs_on': runs_on})
    for t in out:  # letters that hang over a table's first or last rule are still the table's
        inside = [l for c in t['cells'] for l in c['lines']]
        t['top'] = min([t['top']] + [l['top'] for l in inside])
        t['bottom'] = max([t['bottom']] + [l['bottom'] for l in inside])
    out.sort(key=lambda t: t['top'])
    lead = bool(out) and not [c for c in body if c['bottom'] < out[0]['top'] - 1]
    trail = bool(out) and not [c for c in body if c['top'] > out[-1]['bottom'] + 1]
    return {'tables': out, 'lead': lead, 'trail': trail, 'foot': foot}


def same_columns(a: dict, b: dict) -> bool:
    return len(a['xs']) == len(b['xs']) and all(abs(p - q) < 12 for p, q in zip(a['xs'], b['xs']))


def _starts(lines: list[dict], box: tuple | None = None) -> list[int]:
    """Indexes of the lines that begin an item of a list, as against a wrapped line's next line."""
    if not lines:
        return []
    width = max(l['x1'] - l['x0'] for l in lines)
    right = max(l['x1'] for l in lines)
    if box and len({round(l['x0'] / 2) for l in lines}) <= 3:
        # Set flush left: a line could run to the cell's edge, whatever the longest line here.
        right = max(right, box[2] - 4)
        width = max(width, box[2] - 4 - min(l['x0'] for l in lines))
    out = [0]
    # Inside a numbered item ("(ii) Undisputed Trade" …) a spaced line that had no room above is its
    # next line; after a line ending in a colon ("IV. Expenses:") the items are not numbered.
    numbered = bool(ITEM.match(MARK.sub('', lines[0]['text']))) and not lines[0]['text'].endswith(':')
    for k in range(1, len(lines)):
        l, prev = lines[k], lines[k - 1]
        text = MARK.sub('', l['text'])
        first = l['words'][0]
        need = 0.25 * l['size'] + first['x1'] - first['x0']
        # The line's first word had room on the line above: it was not wrapped here.
        fits = prev['x1'] + need < right - 1 and (prev['x1'] - prev['x0']) + need < width - 1
        gap = l['top'] - prev['bottom'] > 0.55 * l['size']
        again = len(first['text']) >= 4 and first['text'][:1].isupper() and first['text'] == prev['words'][0]['text']
        if ITEM.match(text) or re.match(r'\[[A-Z(]', text):
            out.append(k)
            numbered = not text.endswith(':')
        elif TOGETHER.search(prev['text']):
            continue
        elif LABEL.match(text) and not prev['text'].endswith((',', '-')):
            out.append(k)
            numbered = False
        elif _caps(text) != _caps(prev['text']) or l['bold'] != prev['bold'] or again:
            out.append(k)
            numbered = False
        elif (re.match(r'[a-z(]', text) or text in DASHES or prev['text'].count('(') > prev['text'].count(')')
              or (prev['text'] not in DASHES and re.search(r'(-|–|/|\b(and|of|the|in|to|or|for))$', prev['text']))):
            continue  # runs on from the line above, however it is spaced
        elif fits or (gap and not numbered):
            out.append(k)
            numbered = False
    return out


def build(raw: dict, joiner: Joiner, continuation: bool = False) -> dict | None:
    """A table's rows. `continuation`: it is the rest of the table on the page before (no heading)."""
    xs, ys, cells = raw['xs'], raw['ys'], raw['cells']
    for c in cells:
        sizes = [w['size'] for l in c['lines'] for w in l['words']]
        if sizes:  # footnote marks: a raised figure much smaller than the cell's type
            body = median(sizes)
            for l in c['lines']:
                l['words'] = [w for w in l['words'] if not (w['size'] < 0.75 * body and re.fullmatch(r'\d{1,2}', w['text']))]
                _measure(l)
            c['lines'] = [l for l in c['lines'] if l['text']]
    n_rows, n_cols = len(ys) - 1, len(xs) - 1
    if continuation:
        head = 0
    elif raw['head'] is not None:
        head = raw['head']
    else:
        head = max((c['r'] + c['rs'] for c in cells if c['r'] == 0), default=1)
        while any(c['r'] < head < c['r'] + c['rs'] for c in cells):  # a heading in steps
            head = max(c['r'] + c['rs'] for c in cells if c['r'] < head)
    rows: list[list[dict]] = []
    at: dict[tuple[int, int], dict] = {}  # the built cell that covers (row of the print, column)
    for r in range(n_rows):
        here = sorted((c for c in cells if c['r'] == r), key=lambda c: c['c'])
        single = [c for c in here if c['rs'] == 1 and c['cs'] == 1]
        lister = max(single, key=lambda c: len(_starts(c['lines'], c['box'])), default=None) if r >= head else None
        cuts = _starts(lister['lines'], lister['box']) if lister else []
        if len(cuts) < 3:
            row = [_cell(c, c['lines'], joiner, r < head) for c in here]
            for c in here:
                at[(r, c['c'])] = c['_cell']
            rows.append(row)
            continue
        # A tall cell listing many items: one row an item, the other cells' lines going to the item beside them.
        left = min(l['x0'] for l in lister['lines'])
        tops = [lister['lines'][k]['top'] for k in cuts]
        for c in here:  # a heading's last words can spill under the rule into the cell below it
            if c is not lister and c['rs'] == 1 and r == head and (r - 1, c['c']) in at:
                spill = [l for l in c['lines'] if l['bottom'] < tops[0] - 2]
                if spill:
                    above = at[(r - 1, c['c'])]
                    above['t'] = joiner.join([above['t']] + [l['text'] for l in spill])
                    c['lines'] = [l for l in c['lines'] if l not in spill]

        def beside(l: dict) -> int:
            """The item a line of another cell stands beside."""
            n = max((k for k, t in enumerate(tops) if t - 3 <= l['top']), default=0)
            # A number centred on a tall block sits nearer the next item's first line than its own.
            if n + 1 < len(tops) and tops[n + 1] - l['top'] < 12 and tops[n + 1] - l['top'] < 0.5 * (l['top'] - tops[n]):
                n += 1
            return n

        for n, k in enumerate(cuts):
            end = cuts[n + 1] if n + 1 < len(cuts) else len(lister['lines'])
            row = []
            for c in here:
                if c is lister:
                    part = lister['lines'][k:end]
                    cell = _cell(c, part, joiner, False)
                    indent = round((part[0]['x0'] - left) / 11)
                    if indent > 0 and not re.match(r'\[?[IVX]+\.', part[0]['text']):  # a Roman number is set flush right
                        cell['i'] = min(indent, 4)
                elif c['rs'] > 1:
                    cell = _cell(c, c['lines'], joiner, False) if n == 0 else None
                else:
                    cell = _cell(c, [l for l in c['lines'] if beside(l) == n], joiner, False)
                if cell is not None:
                    row.append(cell)
            rows.append(row)
        extra = len(cuts) - 1
        for c in cells:  # cells that span this row now span its new rows too
            if c['rs'] > 1 and c['r'] <= r < c['r'] + c['rs']:
                c['_cell']['rs'] = c['_cell'].get('rs', 1) + extra
    # Rows of empty cells (the blank lines of a form) say nothing on a screen.
    rows = [row for row in rows if row and (any(c['t'] for c in row) or any('rs' in c for c in row)
                                            or sum(c.get('cs', 1) for c in row) < n_cols)]
    if not any(c['t'] for row in rows for c in row):
        return None
    return {'cols': n_cols, 'rows': rows}


def _cell(c: dict, lines: list[dict], joiner: Joiner, heading: bool) -> dict:
    # Within one cell, the items of a list stay on lines of their own.
    starts = set(_starts(lines, c['box'])) if not heading else {0}
    parts: list[list[str]] = []
    for k, l in enumerate(lines):
        if k in starts or not parts:
            parts.append([])
        parts[-1].append(l['text'])
    texts = [t for t in (joiner.join(p) for p in parts) if t and t.strip('_ ')]
    cell: dict = {'t': CLIPPED.get('\n'.join(texts), '\n'.join(texts))}
    if c['cs'] > 1:
        cell['cs'] = c['cs']
    if c['rs'] > 1:
        cell['rs'] = c['rs']
    if heading:
        cell['h'] = 1
    elif lines and all(l['bold'] for l in lines):
        cell['b'] = 1
    c['_cell'] = cell
    return cell


def _layout(table: dict) -> list[list[tuple[int, dict]]]:
    """Each row's cells with the column they start in."""
    busy: dict[tuple[int, int], bool] = {}
    out = []
    for r, row in enumerate(table['rows']):
        col, placed = 0, []
        for cell in row:
            while busy.get((r, col)):
                col += 1
            placed.append((col, cell))
            for dr in range(cell.get('rs', 1)):
                for dc in range(cell.get('cs', 1)):
                    busy[(r + dr, col + dc)] = True
            col += cell.get('cs', 1)
        out.append(placed)
    return out


def finish(table: dict) -> dict:
    """Drops the slivers a doubled rule leaves between two columns (no cell of theirs has text), and
    the row of column numbers where the print repeats it part-way down."""
    seen: list[list[str]] = []
    rows = []
    for row in table['rows']:
        numbers = any(c['t'] for c in row) and all(NUMBERS.fullmatch(c['t']) for c in row if c['t'])
        if numbers and _key(row) in seen and not any('rs' in c for c in row):
            continue
        seen.append(_key(row))
        rows.append(row)
    # A label the print carried on to a ruled line of its own ("Less: Impairment" / "loss allowance").
    merged: list[list[dict]] = []
    for row in rows:
        prev = merged[-1] if merged else None
        plain = lambda r: not any('rs' in c or 'cs' in c or 'h' in c for c in r) and not any(c['t'] for c in r[1:])
        if (prev and len(row) == len(prev) and plain(row) and plain(prev) and row[0]['t'] and prev[0]['t']
                and not ITEM.match(row[0]['t']) and not row[0]['t'].startswith('[')
                and (re.match(r'[a-z]', row[0]['t']) or re.search(r'(-|–|\b(and|of|the|in|to|or|for))$', prev[0]['t']))):
            prev[0]['t'] += ' ' + row[0]['t']
            continue
        if prev and len(row) == len(prev) and not any('rs' in c or 'cs' in c or 'h' in c for c in row + prev):
            for k in range(1, len(row)):  # … and a note's last word, set beside the next item
                if re.match(r'[a-z]', row[k]['t']) and prev[k]['t'] and not row[k]['t'].startswith('xxx'):
                    prev[k]['t'] += ' ' + row[k]['t']
                    row[k]['t'] = ''
        merged.append(row)
    table = {'cols': table['cols'], 'rows': merged}
    layout = _layout(table)
    used = set()
    for placed in layout:
        for col, cell in placed:
            if cell['t'] and cell.get('cs', 1) == 1:
                used.add(col)
    for placed in layout:  # a spanning cell keeps at least one of its columns
        for col, cell in placed:
            span = range(col, col + cell.get('cs', 1))
            if cell['t'] and not used.intersection(span):
                used.add(col)
    drop = [c for c in range(table['cols']) if c not in used]
    if not drop or len(used) < 2:
        return _labelled(table)
    rows = []
    for placed in layout:
        row = []
        for col, cell in placed:
            span = [c for c in range(col, col + cell.get('cs', 1)) if c in used]
            if not span:
                continue
            cell.pop('cs', None)
            if len(span) > 1:
                cell['cs'] = len(span)
            row.append(cell)
        rows.append(row)
    return _labelled({'cols': len(used), 'rows': rows})


def _labelled(table: dict) -> dict:
    """Notes the column that carries the items ('lab'), so a page can give it the room."""
    text: dict[int, int] = {}
    for placed in _layout(table):
        for col, cell in placed:
            if 'h' not in cell and cell.get('cs', 1) == 1:
                text[col] = text.get(col, 0) + len(cell['t'])
    if table['cols'] > 2 and text and max(text.values()) > 0:
        table['lab'] = max(text, key=text.get)
    return table


def _key(row: list[dict]) -> list[str]:
    return [re.sub(r'\W', '', c['t']).lower() for c in row]


def join(first: dict, more: dict) -> None:
    """Appends a table's continuation from the next page."""
    rows = list(more['rows'])
    seen = [_key(r) for r in first['rows']]
    # The heading rows and the row of column numbers are printed again at the top of the new page.
    while rows and (_key(rows[0]) in seen[:4] or
                    (any(c['t'] for c in rows[0]) and all(NUMBERS.fullmatch(c['t']) for c in rows[0] if c['t']) and _key(rows[0]) in seen)):
        rows.pop(0)
    first['rows'] += rows
    first['cols'] = max(first['cols'], more['cols'])


def heading_over(first: dict, more: dict, joiner: Joiner) -> dict | None:
    """A heading whose first level is at the foot of one page and the rest, with the body, on the next
    (the grid on the first page has fewer columns): the first level as a row of spanning cells."""
    if abs(first['xs'][0] - more['xs'][0]) > 12 or abs(first['xs'][-1] - more['xs'][-1]) > 30 or len(first['xs']) >= len(more['xs']):
        return None
    top = sorted((c for c in first['cells'] if c['r'] == 0), key=lambda c: c['c'])
    row = []
    for c in top:
        x0, _, x1, _ = c['box']
        lines = sorted((l for o in first['cells'] if x0 - 2 <= (o['box'][0] + o['box'][2]) / 2 <= x1 + 2 for l in o['lines']),
                       key=lambda l: l['top'])
        span = sum(x0 - 6 <= (a + b) / 2 <= x1 + 6 for a, b in zip(more['xs'], more['xs'][1:]))
        cell = {'t': joiner.join([l['text'] for l in lines]), 'h': 1}
        if span > 1:
            cell['cs'] = span
        if span:
            row.append(cell)
    return {'cols': len(more['xs']) - 1, 'rows': [row]} if sum(c.get('cs', 1) for c in row) == len(more['xs']) - 1 else None
