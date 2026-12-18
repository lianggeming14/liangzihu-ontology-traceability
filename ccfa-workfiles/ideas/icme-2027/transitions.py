"""Queue old component writes on all distinct ordered share switches.

The controlled schedule does not measure the incidence of timing failures.
Requires the frozen ledger and Chrome. No server, network or model calls.
"""
import argparse
from collections import Counter
import hashlib
from itertools import permutations
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import replay
from replay import require

HERE = Path(__file__).resolve().parent
REPORT = HERE / "transitions.json"
FROZEN = "d63ef57becf1bd7a09073fe677849e33b94c2f3a21af9e9e09997f0035804a60"
STATES = ("normal", "water", "water_with_footer", "trace")

# A prior render is allowed to finish a component write in a microtask
# after the target controls have completed their synchronous redraw.
# Read back markup before asking the unmodified inspector about the result.
SCRIPT = r"""
<script>
(async function(){
 const keys=PROBES, out=[], snapshots=[];
 slider.value=8;
 function select([s,c]){
   if(menu.value!==s){menu.value=s;menu.dispatchEvent(new Event("change"))}
   byId("list").querySelector('[data-group="'+c+'"]').click();
 }
 function fields(){
   return [byId("legend"),byId("value"),byId("plot"),...byId("record").children,
           byId("trace"),byId("parts")];
 }
 function snap(){return fields().map(e=>e.innerHTML)}
 const refs=keys.map(k=>{
   select(k);
   snapshots.push(snap());
   const f=fields(), line=f[2].querySelector('polyline');
   const trace=Array.from(f[7].querySelectorAll("b"),b=>b.textContent);
   return [f[0].textContent,f[1].textContent,f[3].querySelector("b").textContent,
           f[4].textContent,f[5].textContent,f[6].textContent,trace,
           Array.from(line.points,p=>[p.x,p.y]),
           Array.from(f[2].querySelectorAll('circle'),p=>[p.cx.baseVal.value,p.cy.baseVal.value])];
 });
 const blocks=[[],[0,1,2,3,4],[0,1,2,3,4,5,6],[7]];
 for (const [i,src] of keys.entries()) for(const [j,dst] of keys.entries()){
   if(i===j)continue;
   const results=[];
   for(const ids of blocks){
     select(src);
     const before=snap();
     if(before.some((v,k)=>v!==snapshots[i][k])) throw Error('Source redraw');
     const completion=Promise.resolve().then(()=>{
       const nodes=fields();
       for(const id of ids)nodes[id].innerHTML=before[id];
     });
     select(dst);
     await completion;
     const actual=snap();
     if(actual.length!==9 || actual.some((v,k)=>v!==snapshots[ids.includes(k)?i:j][k]))
       throw Error('Wrong component delivered');
     if(menu.value!==dst[0] || byId('list').querySelector('[aria-pressed=true]').dataset.group!==dst[1]
        || slider.value!=='8') throw Error('Target selection');
     const r=inspectView(...dst,8);
     diagnose();
     if(byId('msg').classList.contains('warn')===r.full)throw Error('Alert state');
     const harvestOK=byId('trace').querySelectorAll('b')[1].textContent===refs[j][6][1];
     results.push([r.recorded && r.geometry && harvestOK,r.full]);
   }
   out.push([i,j,results]);
 }
 // One separate scope probe after all switches. Change the screen position
 // of one marker without modifying cx, cy, or any polyline coordinate.
 select(["SALE000001","C13"]);
 const dots=byId("plot").querySelectorAll("circle");
 const screenX=node=>new DOMPoint(node.cx.baseVal.value,node.cy.baseVal.value)
                      .matrixTransform(node.getScreenCTM()).x;
 const oldX=screenX(dots[8]), nextX=screenX(dots[9]);
 dots[8].setAttribute("transform","translate(47.5 0)");
 const scope={moved_one_tick:nextX>oldX && Math.abs(screenX(dots[8])-nextX)<0.001,
              accepted:inspectView("SALE000001","C13",8).full};
 document.body.innerHTML='<pre id="results"></pre>';
 byId('results').textContent=JSON.stringify([refs,out,scope]);
})().catch(e=>document.body.textContent="CHECK_FAILED "+e.stack);
</script>"""


def footer(g):
    return ['在塘登记　'+g['start'][:10]+' 至 '+g['end'][:10], '本次起捕　'+g['day']+' 14:00']


def verify_base(g, v, english):
    ident, oxygen, row = g['samples'][8]
    if english:
        base = [g['pond']+'  /  '+g['day']+'  Dissolved oxygen', f'08:00  {oxygen:.2f} mg/L',
                ident, f'water_observations.csv  row {row}',
                'Occupancy  '+g['start'][:10]+' to '+g['end'][:10], 'Harvest  '+g['day']+' 14:00']
    else:
        base = [g['pond']+' 塘　·　'+g['day']+'　溶氧', f'08:00　{oxygen:.2f} mg/L',
                ident, f'water_observations.csv　第 {row} 条', *footer(g)]
    require(v[:7] == [*base, g['trace']], 'Reference screen disagrees with SQL')
    for coords in v[7:]:
        require(len(coords) == 14 and all(abs(x - (38 + 47.5*i)) < .001 and
                abs(y - (320 - 36*g['samples'][i][1])) < .001 for i,(x,y) in enumerate(coords)),
                'SVG disagrees with SQL')


def trial(gold, page, browser):
    keys = sorted(gold)
    refs, runs, scope = replay.browser(keys, browser, script=SCRIPT, source_page=page)
    require(scope['moved_one_tick'], 'Transform did not move the marker')
    require(len(refs) == len(keys), 'Missing screens')
    for k,v in zip(keys, refs):
        verify_base(gold[k], v, page.name == 'demo.html')
    require([(i,j) for i,j,_ in runs] == list(permutations(range(len(keys)), 2)), 'Missing switches')
    stats = {state: Counter() for state in STATES}
    for i,j,out in runs:
        a,b = gold[keys[i]], gold[keys[j]]
        same = a['samples'] == b['samples']
        valid = (True, same, same and footer(a) == footer(b), a['trace'] == b['trace'])
        require(len(out) == len(STATES), 'Missing outcomes')
        for name,ok,decisions in zip(STATES, valid, out):
            stats[name]['valid' if ok else 'invalid'] += 1
            for rule,passed in zip(('water_harvest','full'), decisions):
                stats[name][rule+'_false_alarms'] += int(ok and not passed)
                stats[name][rule+'_misses'] += int(not ok and passed)
            if not ok and decisions[0]:
                require((name=='trace' and a['trace'][1]==b['trace'][1])
                        or (name=='water_with_footer' and same), 'Unexpected reduced-check miss')
            if not ok and decisions[1]:
                require(name=='water_with_footer' and same, 'Unexpected full-check miss')
    return stats, scope


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--browser', default=os.getenv('CHROME') or shutil.which('chromium')
                    or shutil.which('google-chrome') or 'C:/Program Files/Google/Chrome/Application/chrome.exe')
    args = ap.parse_args()
    gold = replay.oracle()
    page = replay.PAGE
    # Reverse the date guard and the clarified trace alert for the frozen replay.
    # Abort on any other change, including a different inspector or renderer.
    guard = """  const dates=record.children[2]?.textContent==='在塘登记　'+a.start+' 至 '+a.end &&
    record.children[3]?.textContent==='本次起捕　'+a.at.replace('T',' ');
  return {linked,recorded,geometry,path,dates,full:path && recorded && geometry && dates};"""
    tip = """    !r.dates?'在塘日期或起捕时刻与所选份额不符。请核对图下的日期。':\n"""
    old = page.read_text(encoding="utf8").replace(guard,
        "  return {linked,recorded,geometry,path,full:path && recorded && geometry};").replace(tip, "")
    old = old.replace("请核对销售单、起捕批次、鱼群和在塘登记。", "请核对起捕批次和在塘登记。")
    require(hashlib.sha256(old.encode()).hexdigest() == FROZEN, 'Cannot reproduce frozen replay')
    with TemporaryDirectory() as tmp:
        original = Path(tmp) / "original.html"
        original.write_text(old, encoding="utf8", newline="\n")
        frozen, scope = trial(gold, original, args.browser)
    corrected, new_scope = trial(gold, page, args.browser)
    english = HERE / 'paper' / 'demo.html'
    require((corrected, new_scope) == trial(gold, english, args.browser), "Language versions disagree")
    pairs = list(permutations(gold.values(), 2))
    same = [(a,b) for a,b in pairs if a['trace'][1] == b['trace'][1]]
    dates = [(a,b) for a,b in pairs if a['samples']==b['samples'] and footer(a)!=footer(b)]
    require(all(a['trace'][0] != b['trace'][0] and a['trace'][1:]==b['trace'][1:]
                and a['samples']==b['samples'] for a,b in same), "Check shared catches")
    require(all(footer(a)[1]==footer(b)[1] and a['end'][:10]==b['end'][:10]
                and a['start'][:10]!=b['start'][:10] for a,b in dates), "Check stay dates")
    report = dict(snapshot=replay.BATCH, frozen_sha256=FROZEN, hour=8, shares=len(gold),
                  corrected_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [page, english]},
                  directed_switches=len(pairs), same_harvest_switches=len(same),
                  shared_harvests=len({a['trace'][1] for a,b in same}),
                  same_water_different_entry_switches=len(dates),
                  distinct_stay_pairs=len({tuple(sorted((a['trace'][3],b['trace'][3]))) for a,b in dates}),
                  svg_transform=dict(frozen=scope, corrected_both_languages=new_scope),
                  frozen=frozen, corrected_both_languages=corrected)
    print(json.dumps(report, indent=2, sort_keys=True))
    if args.check:
        require(json.loads(REPORT.read_bytes()) == report, 'Report differs')
    else:
        REPORT.write_text(json.dumps(report, indent=2, sort_keys=True)+'\n', encoding='utf8', newline='\n')


if __name__ == '__main__':
    main()
