"""Rebuild the offline entry-day page and compare strip reuse in Chrome.

The page gets readings and stay times only. Python keeps the list of eligible
hours from the frozen ledger and scores the browser's output independently.
The separate cross-tabulation is a recount of the existing catch-day switches.
"""
import argparse
from collections import Counter
import itertools
import json
import os
from pathlib import Path
import re
import shutil

from replay import browser, require

HERE = Path(__file__).resolve().parent
PAGE = HERE / "entry_view.html"
SUMMARY = HERE / "entry_checks.json"
TEST = """
<script>
try {
  const results=[];
  for(const [i,from,to] of PROBES){
    day.selectedIndex=i; chooseDay();
    source.value=from; chooseSource(); target.value=to; draw();
    if(source.value!==from || target.value!==to)throw Error('selection');
    el('swap').click();
    const donor=el('strip').innerHTML;
    const line=()=>el('view').querySelector('polyline').outerHTML;
    const before=line();
    el('swap').click();
    const clean=el('strip').innerHTML;
    const control=inspect();
    if(before!==line() || source.value!==from || target.value!==to)throw Error('switch');
    el('apply').click();
    const actual=el('strip').innerHTML;
    if(actual!==donor || before!==line())throw Error('copy');
    const copied=inspect();
    const alert=el('status').classList.contains('bad');
    el('reset').click();
    if(clean!==el('strip').innerHTML || el('status').classList.contains('bad'))throw Error('reset');
    results.push([i,from,to,control,copied,actual===clean,alert]);
  }
  document.body.innerHTML='<pre id="results"></pre>';
  const byResult=document.getElementById('results');
  byResult.textContent=JSON.stringify(results);
} catch(e){document.body.textContent=String(e.stack)}
</script>"""


def verify_entry(days, executable, check):
    compact = [dict(day=d['day'], pond=d['pond'], oxygen=d['oxygen'],
                    stays=[{k:s[k] for k in ('cohort', 'entered', 'left')} for s in d['stays']])
               for d in days]
    payload = json.dumps(compact, separators=(',', ':'), allow_nan=False)
    require('<' not in payload and all(len(d['oxygen'])==24 for d in days), 'Unexpected inputs')
    src = PAGE.read_text(encoding='utf8')
    populated, n = re.subn(r'(?<=id="inputs">)[^\n]+?(?=</script>)', lambda _:payload, src)
    require(n==1, 'Missing input block')
    if not check and populated!=src:
        PAGE.write_text(populated, encoding='utf8', newline='\n')
    require(PAGE.read_text(encoding='utf8')==populated, 'Stale entry-day data')
    expected = [{s['cohort']:s['hours'] for s in d['stays']} for d in days]
    probes = [[i,a,b] for i,x in enumerate(expected) for a,b in itertools.permutations(x,2)]
    responses = browser(probes, executable, source_page=PAGE, script=TEST)
    require([x[:3] for x in responses]==probes, 'Missing switches')
    info = Counter()
    for i,src,dest,control,result,equal,alert in responses:
        left, right = expected[i][src], expected[i][dest]
        same = left==right
        require(control['valid'] and control['hours']==right and result['hours']==left,
                'Unexpected strip contents')
        require(result['extra']==sorted(set(left)-set(right)) and
                result['missing']==sorted(set(right)-set(left)), 'Unexpected hour difference')
        require(result['pondDay'] and result['valid']==equal==same and alert!=same,
                'Unexpected guard or redraw result')
        info['valid' if same else 'invalid'] += 1
        info['excess_hours'] += len(result['extra'])
        info['missing_hours'] += len(result['missing'])
        info['pond_day_misses'] += int(result['pondDay'] and not same)
        info['strip_misses'] += int(result['valid'] and not same)
        info['strip_false_alarms'] += int(not result['valid'] and same)
        info['clean_redraw_agreements'] += int(same==equal)
    require(len(probes)==24 and (info['valid'],info['invalid'])==(16,8), 'Check day groups')
    return dict(info)


def recount_sales():
    page = (HERE/'paper'/'demo.html').read_text(encoding='utf8')
    data = json.loads(page.split('id="evidence">')[1].split('</script>')[0])
    shares = []
    for sale,s in data['sales'].items():
        for cohort,g in s['groups'].items():
            legend = g['pond'],g['at'][:10]
            water = data['water'][legend[1]+legend[0]]
            dates = g['start'],g['end'],g['at']
            trace = sale,g['harvest'],cohort,g['stay']
            shares.append((legend,water,dates,trace))
    counts = Counter()
    for (a,b,c,d),(x,y,z,t) in itertools.permutations(shares,2):
        require((a==x)==(b==y) and (d[:2]==t[:2])==(d==t), 'Coarse rule differs')
        counts[('neither','dates_only','water_only','both')[2*(b==y)+(c==z)]] += 1
        counts['same_harvest'] += int(d[1]==t[1])
        counts['same_harvest_and_both'] += int(d[1]==t[1] and b==y and c==z)
    frozen = json.loads((HERE/'transitions.json').read_bytes())
    cases = frozen['frozen']
    require(len(shares)==56 and counts['both']==cases['water_with_footer']['valid'] and
            counts['both']+counts['water_only']==cases['water']['valid'] and
            counts['same_harvest']==counts['same_harvest_and_both']==56 and
            counts['dates_only']+counts['neither']==cases['water']['invalid'], 'Switch counts')
    return dict(counts)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', default=(os.getenv('CHROME') or shutil.which('chromium')
                        or shutil.which('google-chrome') or 'C:/Program Files/Google/Chrome/Application/chrome.exe'))
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    days = json.loads((HERE/'entry_days.json').read_bytes())['days']
    report = dict(occupancy_strip=verify_entry(days,args.browser,args.check),
                  sale_switch_recount_at_08=recount_sales())
    text = json.dumps(report, indent=2, sort_keys=True)+'\n'
    print(text, end='')
    if args.check:
        require(report==json.loads(SUMMARY.read_bytes()), 'Stale entry checks')
    else:
        SUMMARY.write_text(text, encoding='utf8', newline='\n')
