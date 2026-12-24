"""Check the local anonymous manuscript and make its two-file supplement.

Run after build.py --note and record_demo.py. No upload, CMT access or raw
publication data needed. --check only inspects the current delivery files.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
from io import BytesIO
from itertools import permutations
import json
from pathlib import Path
import re
import shutil
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

import fitz
from build import check_photos, check_source

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MOVIE = "walkthrough.mp4"
NOTE = "note.pdf"
MAIN = "from-sale-to-pond.pdf"
TITLE = "From Sale to Pond: Auditing Visual Component Reuse in Aquaculture Digital Twins"
REVIEW = "Anonymous ICME Submission"
# A targeted local check, not a substitute for visual review.
PRIVATE = re.compile(r"[\w.-]+@[\w.-]+\.\w+|https?://|github|localhost|127\.0\.0\.1|"
                     r"[a-z]:[/\\]users[/\\]|/home/|liangzihu|[\u4e00-\u9fff]|"
                     r"\b[0-9a-f]{64}\b|\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", re.I)


def require(ok, what):
    if not ok:
        raise ValueError(what)


def pdf_checks(filename, pages):
    with fitz.open(HERE / filename) as doc:
        require(not doc.needs_pass and not doc.is_encrypted and len(doc)==pages, filename)
        require(doc.metadata['author']=='Author names withheld for review', 'SPS author metadata')
        check_photos(doc, filename==MAIN)
        require(not doc.embfile_names() and not doc.is_form_pdf, 'Unexpected attachment or form')
        fonts=set()
        for page in doc:
            require(tuple(page.rect)==(0,0,612,792), 'Page dimensions')
            if page.get_images(full=True):
                require('Compare keys' in page.get_text(), 'Photos outside framework page')
            require(not any(link.get('uri') or link.get('file') for link in page.get_links()), 'External link')
            require(not list(page.annots() or []), 'Review annotations')
            fonts.update(f[0] for f in page.get_fonts())
        require(fonts and all(doc.extract_font(f)[-1] for f in fonts), 'Missing font program')
        text='\n'.join(page.get_text() for page in doc)
        require(text.count(REVIEW)==1 and 'Author names and affiliations withheld for review' in text
                and '\ufffd' not in text and '??' not in text, 'PDF text or labels')
        require(all(str(n) in text.splitlines() for n in range(1, 31)), 'Missing review line numbers')
        require(not PRIVATE.search(text+str(doc.metadata)+doc.get_xml_metadata()), 'Review anonymity')
        print(filename, pages, 'pages, embedded fonts',len(fonts))
        if filename==MAIN:
            require(doc.metadata['title']==TITLE and ' '.join(text.split(REVIEW)[0].split())==TITLE,'Title')
            raw=text.split('Abstract\n')[1].split('1. Introduction')[0]
            abstract=' '.join(row for row in raw.splitlines() if not row.isdecimal())
            tex=(HERE/'main.tex').read_text(encoding='utf8')
            source=tex.split(r'\begin{abstract}')[1].split(r'\end{abstract}')[0].strip()
            require(abstract==source and 100<=len(source.split())<=150,'Source/PDF abstract mismatch')
            db = (HERE/'refs.bib').read_text(encoding='utf8')
            cited=re.findall(r'\\cite\{(\w+)\}',tex)
            require(len(set(cited))==12 and cited==re.findall(r'@\w+\{(\w+),',db)
                    and r'\bibliography{refs}' in tex and r'\bibliographystyle{IEEEtran}' in tex,
                    'Check BibTeX keys and style')
            require('acknowledg' not in text.lower() and 'References' in text, 'Review end matter')
            # A line number can sit between the two halves of a hyphenated word.
            body = re.sub(r'-\n(?:\d+\n)?(?=[a-z])', '', text)
            body = ' '.join(re.sub(r'\n\d+\n', ' ', body).split())
            require('supplemental video' in body and 'supplemental note' in body,'Supplement references')
            print('Abstract matches PDF and source, words',len(source.split()))
            return TITLE+'\n\n'+abstract+'\n'


def verify_rules(data):
    """Recount Table 2 and the four routes in Fig. 1 from the ledger extract."""
    states = {}
    for sale, invoice in data['sales'].items():
        for cohort, g in invoice['groups'].items():
            samples = data['water'][g['at'][:10]+g['pond']]
            refs = tuple((obs, row) for obs, _, row in samples)
            states[sale, cohort] = {
                'Reading': float(samples[8][1]), 'Citation': refs[8],
                'Harvest': g['harvest'], 'Water panel': (refs, 8),
                'Trace bar': (sale, g['harvest'], cohort, g['stay']),
                'Dates': (g['start'], g['end'], g['at']), 'pond': g['pond']
            }
    target = states['SALE000001', 'C13']
    for key, expected in [(('SALE000001', 'C03'), (True, False)),
                          (('SALE000001', 'C14'), (False, True)),
                          (('SALE000001', 'C05'), (False, False)),
                          (('SALE000002', 'C13'), (True, True))]:
        old = states[key]
        require(old['Reading'] == target['Reading'] == 6.01 and
                tuple(old[k] == target[k] for k in ('Water panel', 'Dates')) == expected and
                old['Trace bar'] != target['Trace bar'], 'Introduction examples')
    tex = (HERE/'main.tex').read_text(encoding='utf8')
    tab = tex.split(r'\label{tab:rules}')[1].split(r'\bottomrule')[0]
    rows = [line[:-2].split(' & ') for line in tab.split(r'\midrule')[1].splitlines() if line.strip()]
    pairs = list(permutations(states.values(), 2))
    rules = [('Reading', 'Citation'), ('Harvest', 'Water panel'), ('Harvest', 'Trace bar'),
             ('Water panel', 'Dates'), ('Dates', 'Water panel')]
    require(len(pairs) == 3080 and [(b, c) for b, c, *_ in rows] == rules, 'Rule coverage')
    for b, c, *printed in rows:
        counts = Counter((x[b] == y[b], x[c] == y[c]) for x, y in pairs)
        values = [counts[True, True], counts[True, False], counts[False, True]]
        require(values == list(map(int, printed)), f'Wrong counts for {b} -> {c}')
        groups = Counter(x[b] for x in states.values())
        subgroups = Counter((x[b], x[c]) for x in states.values())
        require(sum(n*(groups[k]-n) for (k,_), n in subgroups.items()) == values[1],
                'Counterexample formula')
    require(all({x['pond'], y['pond']} == {'P02', 'P03'} for x, y in pairs
                if x['Reading'] == y['Reading'] and x['Citation'] != y['Citation']), 'Pond pair')
    require(sum((x['Water panel'] == y['Water panel']) != (x['Dates'] == y['Dates'])
                for x, y in pairs) == 1040, 'Single-component reuse count')
    print('Verified the four opening examples and all five rules by grouping and enumeration.')


def verify_note():
    """Compute the table rows from the UI payload without the browser classifier."""
    html=(HERE/'demo.html').read_text(encoding='utf8')
    data=json.loads(html.split('id="evidence">')[1].split('</script>')[0])
    verify_rules(data)
    days=defaultdict(Counter)
    catches=Counter()
    occupants=defaultdict(set)
    for sale in data['sales'].values():
        for cohort,share in sale['groups'].items():
            require(share['end']=='2025-11-20' and share['at'][10:]=='T14:00','Stay assumption')
            occupants[share['pond'],share['start']].add((cohort,share['stay']))
            days[share['at'][:10],share['pond']][share['start']]+=1
            catches[share['harvest']]+=1
    require(len(days)==12 and len(catches)==28 and set(catches.values())=={2},'Coverage')
    for pond,jan,jun in [('P02',{'C03','C04'},'C13'),('P03',{'C05','C06'},'C14')]:
        for date,cohorts in [('2025-01-10',jan),('2025-06-15',{jun})]:
            expected={(c,'OCC'+c[1:].zfill(6)) for c in cohorts}
            require(occupants[pond,date]==expected,'Stay pairs')
            for c in cohorts:
                uses=Counter(s['groups'][c]['at'][:10] for s in data['sales'].values() if c in s['groups'])
                require(uses=={'2025-09-15':2,'2025-11-20':2},'Per-cohort multiplicity')
    series=[tuple(tuple(obs) for obs in data['water'][d+q]) for d,q in days]
    require(len(set(series))==12 and all(len(seq)==14 for seq in series),'Water keys')
    require(len({tuple(i[0] for i in seq) for seq in series})==12,'Reference IDs')
    src=(HERE/'note.tex').read_text(encoding='utf8')
    rows=re.findall(r'^(P0[1-6]|Total) & (.*)\\\\$',src,re.M)
    rows=[(key,tuple(int(x.replace(',','')) for x in val.split(' & '))) for key,val in rows]
    require(len(rows)==14,'Missing note rows')
    for i in (0,7):
        require(rows[i+6]==('Total',tuple(map(sum,zip(*(r[1] for r in rows[i:i+6]))))),'Total')
    live=json.loads((ROOT/'pond_views.json').read_bytes())['live']
    f=lambda n:n*(n-1)
    for i,pond in enumerate(sorted(live)):
        for day in ['2025-09-15','2025-11-20']:
            x=days[day,pond]
            a,b=x['2025-01-10'],x['2025-06-15']
            require(a+b==sum(x.values()) and rows[i]==(pond,(a,b,a+b,f(a+b),f(a)+f(b))),'Stay group')
        ref=live[pond]
        n,m=ref['previous'],ref['current']
        j=(n-1)//12
        require(rows[i+7]==(pond,(n,m-n,m,len(ref['current_chunks']),(m-1)//12-j+1,m-j*12)),
                'Page range')
        require(rows[i+7][1][-2:]==(ref['tail_pages'],ref['tail_positions']), 'Tail check')
    result=json.loads((ROOT/'transitions.json').read_bytes())
    require(result['corrected_sha256']['demo.html']==hashlib.sha256(html.encode()).hexdigest(),'Page digest')
    require(result['directed_switches']==f(sum(catches.values()))==3080,'Switch count')
    for key,k in [('water',3),('water_with_footer',4)]:
        require(result['frozen'][key]['valid']==rows[6][1][k]*2,'Valid count')
    date_count = sum(f(sum(groups[entry] for (date, _), groups in days.items() if date == catch))
                     for catch in {d for d, _ in days} for entry in ('2025-01-10','2025-06-15'))
    require(date_count==1128 and date_count-rows[6][1][4]*2==976, 'Date-only calculation')
    counts=json.loads((ROOT/'entry_days.json').read_bytes())
    view=json.loads((ROOT/'entry_checks.json').read_bytes())
    audit=view['occupancy_strip']
    require(view['sale_switch_recount_at_08']['dates_only']==976, 'Date-only count in replay')
    require((audit['valid'],audit['invalid'],audit['clean_redraw_agreements'])==(16,8,24),
            'Strip exchanges')
    for key in ('valid','invalid','excess_hours','missing_hours'):
        require(audit[key]==counts['counts'][key], 'Browser and register counts')
    require(counts['sensitivity']['counts']['invalid']==8, 'Allocation time sensitivity')
    print('Verified both note tables, date-only count and entry-day diagnostics.')


def check_movie(tool):
    if not tool:
        import imageio_ffmpeg
        tool=imageio_ffmpeg.get_ffmpeg_exe()
    cmd=[tool,'-hide_banner','-nostats','-xerror','-i',str(HERE/MOVIE),'-f','null','-']
    r=subprocess.run(cmd,check=True,capture_output=True)
    info=r.stderr.decode('utf8',errors='replace').split('Stream mapping:')[0]
    require(all(x in info for x in ('00:01:23.00','1920x1080','Video: h264','25 fps')), 'Video stream')
    meta=info.split('Metadata:',1)[1]
    require('Audio:' not in info and 'Subtitle:' not in info and not PRIVATE.search(meta),'Movie metadata')
    require(not re.search(r'\b(author|artist|location|comment|copyright)\s*:',meta,re.I),'Movie tags')
    print('Decoded 83 s of captioned 1080p video.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--ffmpeg', default=shutil.which('ffmpeg'))
    args=parser.parse_args()
    check_source(HERE)
    text=pdf_checks(MAIN,6)
    pdf_checks(NOTE,1)
    verify_note()
    check_movie(args.ffmpeg)
    cmt,archive=HERE/'cmt.txt',HERE/'supplement.zip'
    media={name:(HERE/name).read_bytes() for name in (NOTE,MOVIE)}
    if not args.check:
        stream=BytesIO()
        with ZipFile(stream,'w') as z:
            for name,body in media.items():
                item=ZipInfo(name)
                item.compress_type=ZIP_DEFLATED
                z.writestr(item,body)
        require(stream.tell()<20_000_000,'Size limit')
        archive.write_bytes(stream.getvalue())
        cmt.write_text(text,encoding='utf8',newline='\n')
    require(cmt.read_text(encoding='utf8')==text,'Stale CMT fields')
    require(archive.stat().st_size<20_000_000,'Size limit')
    with ZipFile(archive) as z:
        require(z.namelist()==list(media) and not z.comment and z.testzip() is None,'ZIP structure')
        for item in z.infolist():
            require(not item.extra and not item.comment and z.read(item)==media[item.filename],'ZIP content')
    print('Local checks passed. No submission made.')
    for f in (HERE/MAIN,archive):
        print(f.name,f.stat().st_size,hashlib.sha256(f.read_bytes()).hexdigest())


if __name__=='__main__':
    main()
