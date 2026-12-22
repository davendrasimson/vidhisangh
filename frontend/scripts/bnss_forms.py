"""The BNSS Second Schedule (the 58 forms) from the Gazette plain text.

Writes content/schedules/bnss.json, which build-act-pages.mjs turns into
/acts/bnss/second-schedule/ and one page per form. Run once after the text
changes:  python3 scripts/bnss_forms.py
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT = ROOT / 'public/bare-acts/text/bnss.txt'
OUT = ROOT / 'content/schedules/bnss.json'

# Gazette running heads, page rules and the closing signature block.
NOISE = re.compile(r'^(THE GAZETTE OF INDIA|EXTRAORDINARY|\[Part II—|Sec\. 1\]|—+|\d+)$')
FORM = re.compile(r'^FORM No\. ?(\d+)$')
REF = re.compile(r'^[(\[]\s*See (sections?) (.+?)[)\]]$')
# A line that starts a new paragraph, whatever the length of the line before it.
OPENER = re.compile(r'^(\(\w{1,4}\)|\d+\.\s|[IVX]+\.\s|WHEREAS|Whereas|Dated|To[ ,.]|To$|or$|Or$|\(Seal|\(Signature|'
                    r'Signature|Secondly|Thirdly|Fourthly|First—|\[To be|Countersigned|Serial No|'
                    r'Name and|Witness|Note|Schedule|Particulars|Place|Date)')
# Words kept capitalised when a title is put in sentence case.
PROPER = {'india': 'India', 'magistrate': 'Magistrate', "magistrate's": "Magistrate's", 'court': 'Court',
          'government': 'Government', 'sessions': 'Sessions', 'session': 'Session', 'high': 'High',
          'president': 'President', 'governor': 'Governor'}
WRAP = 68  # a line at least this long was wrapped by the printer, not ended by the drafter


def sentence(title: str) -> str:
    words = title.lower().split()
    out = [PROPER.get(w, w) for w in words]
    out[0] = out[0][:1].upper() + out[0][1:]
    return (' '.join(out).replace('district Magistrate or collector', 'District Magistrate or Collector')
            .replace('public prosecutor', 'Public Prosecutor'))


def paragraphs(lines: list[str]) -> list[str]:
    """Join the printer's line breaks back into the drafter's paragraphs."""
    paras: list[str] = []
    prev = ''
    for line in lines:
        # A printed line ran to the margin, or stopped mid-sentence on a word (an indented first line).
        wrapped = len(prev) >= WRAP or (len(prev) >= 30 and re.search(r'[a-z,]$', prev))
        if paras and wrapped and not OPENER.match(line):
            # A line-end hyphen or slash joins as printed ("FIR/Case", "house-breaking"); so do dot leaders.
            paras[-1] += ('' if paras[-1].endswith(('-', '/', '...')) else ' ') + line
        else:
            paras.append(line)
        prev = line
    return paras


def main() -> None:
    lines = TEXT.read_text(encoding='utf-8').splitlines()
    start = lines.index('THE SECOND SCHEDULE')
    end = next(i for i in range(start, len(lines)) if lines[i].startswith('DIWAKAR SINGH'))
    body = [l.strip() for l in lines[start:end]]
    body = [l for l in body if l and not NOISE.match(l)]
    forms, cur = [], None
    for line in body:
        m = FORM.match(line)
        if m:
            cur = {'number': int(m.group(1)), 'title_lines': [], 'ref': None, 'lines': []}
            forms.append(cur)
        elif cur is None:
            continue
        elif cur['ref'] is None and REF.match(line):
            cur['ref'] = line[1:-1].strip()
        elif cur['ref'] is None:
            cur['title_lines'].append(line)
        else:
            cur['lines'].append(line)
    assert [f['number'] for f in forms] == list(range(1, 59)), [f['number'] for f in forms]
    out = []
    for f in forms:
        assert f['ref'], f['number']
        title = sentence(' '.join(f['title_lines']))
        cited = re.findall(r'\d+', re.sub(r'\(\d+\)|\([a-z]+\)', '', REF.match(f'({f["ref"]})').group(2)))
        out.append({'number': f['number'], 'title': title, 'ref': f['ref'],
                    'sections': list(dict.fromkeys(cited)), 'paragraphs': paragraphs(f['lines'])})
    doc = {
        'act': 'bnss', 'id': 'second-schedule', 'title': 'The Second Schedule: Forms', 'ref': 'See section 522',
        'source': 'Gazette of India, Extraordinary, Part II, Section 1, 25 December 2023 (Act 46 of 2023), '
                  'transcribed from public/bare-acts/bnss.pdf by scripts/bnss_forms.py. Blanks are shown as printed.',
        'mentioned_in': ['522'], 'forms': out,
    }
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{len(out)} forms -> {OUT.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
