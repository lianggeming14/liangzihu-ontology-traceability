"""Record the English replay in isolated Chrome, with visible test labels.

Requires Python 3.10+, websocket-client, Chrome and FFmpeg with libx264
(imageio-ffmpeg is sufficient). The side notes and focus outlines are overlays.
No server, real-time network experiment, external links, speech or model calls.
"""
import argparse
import base64
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import localize
from verify_links import session, check

# Keep the original controls, render functions, compact CSS, bindings and checks.
# Only the unframed page is displayed. The source hash and local links stay hidden.
STYLE = r"""
body{overflow:hidden;background:#f5f6f2;font-family:"Segoe UI",sans-serif}
main{width:1090px;position:absolute;left:412px;top:103px}
#mast,#band,#side{position:absolute;left:50px;right:50px}
#mast{top:29px;height:62px;display:flex;align-items:baseline;justify-content:space-between;
border-bottom:1px solid #a1b5ae}
#mast strong{font:normal 37px Georgia,serif;letter-spacing:-1.2px;color:#113936}
#mast span,#stamp,#footnote{font-weight:650;letter-spacing:2.4px;font-size:15px}
#mast span{color:#466963}
#side{top:150px;width:338px;right:auto}
#stamp{color:#007367;margin-bottom:25px}
#side h1{font:normal 43px/1.1 Georgia,serif;letter-spacing:-1.4px;margin:0 0 29px}
#side p{font:23px/1.46 "Segoe UI",sans-serif;color:#284c49}
#side big{display:block;font:normal 33px/1.2 Georgia,serif;letter-spacing:-.6px;
border-top:1px solid #c7d5cc;padding-top:18px;margin-top:32px;color:#006d5e}
#side small{display:block;font-size:18px;margin-top:8px}
#band{bottom:24px;display:flex;align-items:center;justify-content:space-between;
border-top:1px solid #a1b5ae;padding-top:17px}
#footnote{letter-spacing:1.6px}
#band span{color:#48615e;font-size:18px}
#band b{font-size:18px;font-weight:500}
#focus{position:absolute;border:3px solid #d57212;border-radius:6px;z-index:5;pointer-events:none}
#pointer{position:absolute;z-index:8;width:30px;height:38px;pointer-events:none;
filter:drop-shadow(0 1px 2px rgba(0,0,0,.28))}
#summary{position:absolute;top:142px;left:435px;right:54px;color:#193d3e}
#summary h2{font:normal 33px Georgia,serif;margin-bottom:20px}
#summary table{width:100%;border-collapse:collapse;font-size:22px}
#summary th,#summary td{text-align:right;padding:17px 10px;border-bottom:1px solid #baccc4}
#summary th:first-child,#summary td:first-child{text-align:left}
#summary th{font-size:18px;color:#315e59;font-weight:600;border-top:3px solid #0d4947}
#summary td:last-child{font-weight:650;color:#00685c}
#summary p{margin-top:25px;font-size:22px;line-height:1.5;color:#2c524d}
"""
NOTES = """
<div id="mast"><strong>From Sale to Pond</strong><span>AQUACULTURE &nbsp; / &nbsp; SIMULATED FARM</span></div>
<div id="side"><div id="stamp"></div><h1></h1><p></p><big></big><small></small></div>
<div id="band"><b id="footnote"></b><span id="step"></span></div>
<div id="focus" hidden></div>
<div id="pointer" hidden><svg viewBox="0 0 30 38">
<path d="M3 2 L3 31 L10 24 L16 36 L22 33 L16 21 L27 21 Z"
fill="#143b3b" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg></div>
<div hidden id="summary"></div>
"""

# Use actual button and range input handlers. The two delayed writes use the
# same queue ordering and component boundaries as transitions.py.
CONTROL = r"""
const el=q=>document.querySelector(q);
function hour(h){slider.value=h;slider.dispatchEvent(new Event('input'))}
function group(id){el('[data-group="'+id+'"]').click()}
function sale(id){menu.value=id;menu.dispatchEvent(new Event('change'))}
async function late(target,ids){
  const fields=()=>[byId("legend"),byId("value"),byId("plot"),...byId("record").children,byId("trace")];
  const old=fields().map(e=>e.innerHTML);
  const write=Promise.resolve().then(()=>{const dst=fields();for(const i of ids)dst[i].innerHTML=old[i]});
  target();await write;diagnose();
}
function focus(q){
  const f=byId('focus'); f.hidden=!q;
  if(!q)return;
  const r=el(q).getBoundingClientRect();
  Object.assign(f.style,{left:r.left-4+'px',top:r.top-4+'px',width:r.width+8+'px',height:r.height+8+'px'});
}
function note([chapter,title,body,detail,label,status,step,q]){
  const box=byId("side");
  Array.from(box.children).forEach((e,i)=>e.textContent=[chapter,title,body,detail,label][i]);
  byId('footnote').textContent=status;
  byId('footnote').style.color=/INJECTED/.test(status)?'#a64a12':'#0a655b';
  byId("step").textContent=step;
  focus(q);
  byId("pointer").hidden=true;
  return visible();
}
function visible(){
  const r=inspectView(menu.value,active,+slider.value),f=byId('focus');
  const state=[r.path,r.recorded,r.geometry,r.dates].map(Number).join('');
  if(r.full===byId("msg").classList.contains("warn"))throw Error('Unexpected alert');
  const shown=document.body.innerText;
  if(/github|localhost|127\.0\.|\\Users\\|batch sha|@|[\u4e00-\u9fff]|[a-f0-9]{32}/i.test(shown))
    throw Error('Check anonymity and language');
  const panel=byId("summary").hidden?el('main'):byId('summary');
  for(const item of [byId('side'),panel,f]){
    if(!item.hidden && item.getBoundingClientRect().bottom>byId("band").getBoundingClientRect().top-4)
      throw Error('Footnote overlap '+item.id+' '+item.getBoundingClientRect().bottom);
  }
  return [state,active,menu.value,byId('record').querySelector('b').textContent,
          byId('record').children[2].textContent,byId('trace').querySelector('b').textContent];
}
function point(q,amount){
  const r=el(q).getBoundingClientRect(), pen=byId("pointer");
  pen.hidden=false;
  const x=r.left+r.width*(q==='#hour'?(+slider.value===8?6:8)/13:.72), y=r.top+r.height*.54;
  pen.style.left=x+68*(1-amount)+'px'; pen.style.top=y+28*(1-amount)+'px';
}
hour(8)
"""

def run_js(b, expr):
    r=b.call('Runtime.evaluate', expression=expr, returnByValue=True, awaitPromise=True)
    if 'exceptionDetails' in r:
        raise ValueError(str(r['exceptionDetails'].get("exception",{}).get('description','Script error'))[:450])
    return r['result'].get('value')


def prepare(b):
    html=(HERE/'demo.html').read_text(encoding='utf8')
    check(html==localize.build(),'Rebuild the English replay first')
    b.call("Emulation.setDeviceMetricsOverride",width=1536,height=864,deviceScaleFactor=1.25,mobile=False)
    frame=b.call("Page.getFrameTree")['frameTree']['frame']['id']
    html=html.replace('</head>', '<style>'+localize.COMPACT+STYLE+'</style></head>')
    b.call("Page.setDocumentContent",frameId=frame,html=html.replace('</body>',NOTES+'</body>'))
    run_js(b,CONTROL)
    run_js(b,'document.fonts.ready.then(()=>true)')


def shot(b):
    img=b.call("Page.captureScreenshot",format='png',fromSurface=True)['data']
    return base64.b64decode(img)


def summaries():
    """Build two result screens from the saved observations, separate from the UI."""
    runs=json.loads((HERE.parent/'transitions.json').read_bytes())
    saved=json.loads((HERE.parent/'pond_views.json').read_bytes())['live']
    check(runs['directed_switches']==3080 and runs['distinct_stay_pairs']==4, 'Recheck captions')
    first=['<h2>Which updates can stay on screen?</h2><table><tr><th>Previous content</th>'
           '<th>Valid</th><th>Invalid</th><th>Missed before</th><th>Missed after</th></tr>']
    for k,title in [('normal','Normal redraw'),('water','Water panel'),('water_with_footer','Water and dates'),
                    ('trace','Trace bar')]:
        a=runs['frozen'][k]
        b=runs['corrected_both_languages'][k]
        first.append(f"<tr><td>{title}</td><td>{a.get('valid',0):,}</td><td>{a.get('invalid',0):,}</td>"
                     f"<td>{a['full_misses']}</td><td>{b['full_misses']}</td></tr>")
    first.append('</table><p>The original inspector checked the stay ID. Adding the displayed dates '
                 'caught all 64 misses when we repeated the same switches. Those switches involve '
                 'four distinct pairs of stays.</p>')
    second=['<h2>Which pond views still open?</h2><table><tr><th>Published data and reader</th>'
            '<th>Source records</th><th>Relationship views</th></tr>']
    for k,title in [('before','Before import'),('after','After import'),
                    ('isolated_reader','After import, isolated reader'),('restored','Original reader restored')]:
        n,m=[sum(x[k][t] for x in saved.values()) for t in ('evidence','relations')]
        second.append(f'<tr><td>{title}</td><td>{n} / 6</td><td>{m} / 6</td></tr>')
    second.append('</table><p>The isolated reader used actual block lengths to locate records. '
                  'Restoring the original reader reproduced the failures. The server and its data stayed unchanged.</p>')
    return ''.join(first),''.join(second)


def scenes():
    # Seconds, action, pointer target before action, expected inspector state,
    # then visible narrative. Date and trace mismatches are injected only in
    # the scenes explicitly marked as controlled or injected.
    a='01  /  POND STAY'
    b='02  /  OBSERVATION'
    c='03  /  SALES ALLOCATION'
    d='04  /  AUDIT RESULTS'
    return [
        (6,'','', '1111',
         [a,'One pond, two entry dates','C13 entered pond P02 in June. The chart covers the morning of the September harvest.',
          '15 June','C13 entered P02','NORMAL SELECTION','Select C13 in the first sale.','#record small']),
        (5,"group('C03')",'[data-group="C03"]','1111',
         [a,'The same water','C03 lived in P02 on the same morning. All fourteen water readings still apply.',
          '10 January','C03 entered P02','NORMAL SELECTION','Switch to C03 and compare the entry date.','#record small']),
        (6,"await late(()=>group('C13'),[0,1,2,3,4])",'[data-group="C13"]','1111',
         [a,'A valid update','C03’s water panel arrives after C13 is selected. The chart and its citations still belong here.',
          '15 June','The C13 dates stay in place','CONTROLLED LATE UPDATE','Reuse the water panel alone.','#msg']),
        (7,"group('C03');await late(()=>group('C13'),[0,1,2,3,4,5,6])",'[data-group="C13"]','1110',
         [a,'A stale date','Repeat the switch with the dates attached. Now C13 appears to have entered in January.',
          '10 January','This date belongs to C03','INJECTED LATE UPDATE','C13 is selected. The curve is valid but the entry date is wrong.','#record small']),
        (4,"byId('restore').click()",'#restore','1111',
         [a,'Restore the stay','Reset rebuilds the display from the sale and cohort. The curve stays in place.',
          '15 June','C13’s entry date is back','NORMAL RESET','Return to the original allocation.','#record small']),
        (5,"hour(6)",'#hour','1111',
         [b,'Two ponds','C13 and C14 each supply 92.410 kg. At 06:00 the ponds have different oxygen readings.',
          '5.34 mg/L','P02 at 06:00','NORMAL SELECTION','Inspect the reading for C13.','#value']),
        (6,"hour(8)",'#hour','1111',
         [b,'A shared value','At 08:00 both ponds read 6.01 mg/L. C13 needs the observation from P02.',
          'Row 14,937','Observation O2_257_08','NORMAL SELECTION','Move to 08:00. The citation identifies the source.','#record div']),
        (7,"byId('refOnly').click()",'#refOnly','1011',
         [b,'A wrong source','The citation now points to C14’s pond. The curve and number have not changed.',
          'Row 23,697','Observation O3_257_08','INJECTED CITATION','Swap only the source reference.','#record div']),
        (6,"byId('restore').click()",'#restore','1111',
         [c,'One catch, two sales','The two grade allocations for C13 belong to the same catch. Note the sale and harvest IDs.',
          '92.410 kg','C13 in sale 1','NORMAL RESET','The first invoice receives part of harvest HAR000013.','#parts']),
        (7,"await late(()=>sale('SALE000002'),[7])",'#sale','0111',
         [c,'A stale invoice','The second sale also uses HAR000013. A late trace bar still names the first sale.',
          '61.607 kg','C13 in sale 2','INJECTED LATE UPDATE','Compare the selected sale with the first ID in the trace bar.','#trace div']),
        (5,"byId('restore').click()",'#restore','1111',
         [c,'The right invoice','The sale ID changes to match the selector. The catch and water history still apply.',
          'SALE000002','Harvest HAR000013','NORMAL RESET','Reset the trace for the second sale.','#trace div']),
        (9,"summary(0)",'','1111',
         [d,'All ordered switches','We tested all 56 shares against every other share at 08:00. Each row uses the same switches.',
          '3,080 switches','56 choices × 55 alternatives','CONTROLLED REPLAY','Table 3    /    Before and after adding the date check.','']),
        (10,"summary(1)",'','1111',
         [d,'One import, six ponds','After a transaction import the graph retained every original resolved edge, but six relationship views failed.',
          '10 agent runs','No other destination was linked','RELEASE AUDIT','Table 4    /    Browser results for the same six ponds. No injected failure.','']),
    ]


def record(work):
    frames=[]
    def hold(b,n):
        name=f'capture{len(frames):04d}.png'
        (work/name).write_bytes(shot(b))
        frames.append((name,n))
    with session() as b:
        prepare(b)
        run_js(b, 'const cards='+json.dumps(summaries())+
               ";function summary(i){el('main').hidden=true;byId('summary').hidden=false;byId('summary').innerHTML=cards[i]}")
        for i,(seconds,action,q,expected,labels) in enumerate(scenes()):
            if q:
                for n in range(8):
                    run_js(b, f'point({json.dumps(q)},{1-(1-n/7)**2})')
                    hold(b, 2 if n<7 else 5)
            state=run_js(b,'(async()=>{'+action+';return note('+json.dumps(labels)+')})()')
            check(state[0]==expected, f'Scene {i+1} has the wrong inspector outcome')
            if i in (2,3,4):
                check(state[1]=='C13' and ('01-10' if i==3 else '06-15') in state[4], 'Wrong date')
            if i in (5,6,7):
                check(state[3]==['O2_257_06','O2_257_08','O3_257_08'][i-5], 'Wrong citation')
                check(run_js(b,"byId('value').textContent.includes('"+('5.34' if i==5 else '6.01')+" mg/L')"), 'Oxygen')
            if i in (9,10):
                check(state[2]=='SALE000002' and state[5]==('SALE000001' if i==9 else 'SALE000002'),
                      'Wrong invoice')
            print('Scene', i+1, labels[1], state[0],flush=True)
            hold(b,25*seconds-(19 if q else 0))
    # Still frames preserve the time needed to read the captions. The browser
    # is stepped deterministically, not sampled for latency measurements.
    items=['ffconcat version 1.0']
    for name,n in frames:
        items.extend([f'file {name}', f'duration {n/25:.2f}'])
    items.append('file '+frames[-1][0])
    (work/'frames.txt').write_text('\n'.join(items)+'\n',encoding='utf8',newline='\n')
    return sum(n for _,n in frames)


def render(ffmpeg):
    with TemporaryDirectory(prefix="sale-replay-") as folder:
        work=Path(folder)
        total=record(work)
        video=work/'walkthrough.mp4'
        subprocess.run([ffmpeg,'-hide_banner','-loglevel','error','-f','concat','-safe','1','-i','frames.txt',
                        '-an','-map_metadata','-1','-c:v','libx264','-crf','17','-preset','medium',
                        '-threads','4','-g','250','-pix_fmt','yuv420p','-r','25','-frames:v',str(total),
                        '-movflags','+faststart',video.name],cwd=work,check=True)
        subprocess.run([ffmpeg,'-v','error','-xerror','-i',str(video),'-f','null','-'],check=True)
        print('Duration',total/25, 'seconds. Bytes',video.stat().st_size)
        return video.read_bytes()


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--ffmpeg', default=shutil.which('ffmpeg'))
    args=ap.parse_args()
    if not args.ffmpeg:
        import imageio_ffmpeg
        args.ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
    (HERE/'walkthrough.mp4').write_bytes(render(args.ffmpeg))
