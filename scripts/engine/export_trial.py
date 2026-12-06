"""Export saved panel commands with the studio's PNG compositor. Runs entirely locally."""
import argparse
import base64
import json
import math
from xml.etree import ElementTree as ET
import re
import subprocess
import tempfile
import time
from pathlib import Path

from browser_runtime import browser_executable, browser_unavailable
from figures import canonical_panel_captions, render

ROOT=Path(__file__).resolve().parent


def report_art(panel, images):
    """Place archived PNGs into the evidence windows chosen by the report author."""
    art=render(panel)
    if not images:
        return art
    if panel.get('kind')!='vector':
        raise ValueError('Evidence windows require a vector report.')
    root=ET.fromstring(art)
    ns='{http://www.w3.org/2000/svg}'
    used=set()
    slots=panel.get('evidenceSlots',[])
    if isinstance(slots,dict):
        slots=[dict(bounds,key=key) for key,bounds in slots.items()]
    for slot in slots:
        key=slot['key']
        if key not in images or key in used:
            raise ValueError('Each evidence window must name one distinct supplied PNG.')
        used.add(key)
        x,y,w,h=[slot[k] for k in ('x','y','width','height')]
        if not all(type(v) in (int,float) and math.isfinite(v) for v in (x,y,w,h)):
            raise ValueError('Evidence window coordinates must be finite.')
        if min(x,y)<0 or min(w,h)<=0 or x+w>1000 or y+h>panel.get('height',600):
            raise ValueError('Evidence window lies outside the report.')
        encoded=images[key]
        if not base64.b64decode(encoded,validate=True).startswith(b'\x89PNG\r\n\x1a\n'):
            raise ValueError('Evidence must be an encoded PNG.')
        attrs={k:str(slot[k]) for k in ('x','y','width','height')}
        attrs['preserveAspectRatio']='xMidYMid meet'
        attrs['{http://www.w3.org/1999/xlink}href']='data:image/png;base64,'+encoded
        ET.SubElement(root,ns+'image',attrs)
    if used!=set(images):
        raise ValueError('The report did not place all its evidence.')
    return ET.tostring(root,encoding='unicode')


def export(report, output, first=False, *, layout=None, stroke_audit=False, placement=None):
    scene={}
    for command in report['commands']:
        if command['op']=='panel':
            scene[command['id']]=canonical_panel_captions(command)
            if first:
                break
        elif command['op']=='delete':
            scene.pop(command['id'],None)
    if not scene:
        raise ValueError('This trial has no rendered panels.')
    browser=browser_executable()
    if not browser:
        raise ValueError(browser_unavailable())
    with tempfile.TemporaryDirectory(prefix='autofig-export-') as folder:
        tmp=Path(folder)
        # Inline modules work on file URLs. Encode all generated content as data.
        specs=json.dumps([[p,report_art(p,report.get('figureImages'))] for p in scene.values()]).replace('<','\\u003c')
        code=(ROOT/'web/plates.js').read_text().replace('export class Plate','class Plate')
        code+='\nconst entries='+specs+""";
for(const [spec,art] of entries){
 if(!spec.evidenceSlots){cache(spec,art);continue;}
 // Measure report labels using the same browser fonts as the final PNG.
 const root=new DOMParser().parseFromString(art,'image/svg+xml').documentElement;
 document.body.append(root);
 const width=root.viewBox.baseVal.width;
 for(const label of root.children){
  if(label.localName!=='text'||label.hasAttribute('transform'))continue;
  const bounds=label.getBBox(),x=Number(label.getAttribute('x'));
  if(bounds.x+bounds.width>width && bounds.width<width-20)
   label.setAttribute('x',x+width-10-bounds.x-bounds.width);
  else if(bounds.x<0 && bounds.width<width-20)label.setAttribute('x',x+10-bounds.x);
 }
 root.remove();
 cache(spec,new XMLSerializer().serializeToString(root));
}
const plate=new Plate(document.querySelector('svg'));
plate.compose(entries.map(pair=>pair[0]),'Figure');
HTMLAnchorElement.prototype.click=async function(){
 const reader=new FileReader();
 reader.onload=()=>{document.body.textContent=reader.result;};
 reader.readAsDataURL(await (await fetch(this.href)).blob());
};
plate.download('figure','png');
"""
        if layout is not None:
            # Keep the diagnostic outside the plate, so it cannot change exported pixels.
            probe = re.sub(r'^export (?=function |class )', '', (ROOT/'web/label-check.js').read_text(), flags=re.M) + """
const audit = document.createElement('meta');
audit.name = 'autofig-layout';
audit.content = btoa(Array.from(new TextEncoder().encode(JSON.stringify(measureLabels(entries,AUDIT_OPTIONS))),
                               byte=>String.fromCharCode(byte)).join(''));
document.head.append(audit);
""".replace('AUDIT_OPTIONS',json.dumps({'strokes':stroke_audit}))
            code = code.replace("plate.download('figure','png');", probe + "\nplate.download('figure','png');")
        if placement is not None:
            # Where the plate put the headline and each panel, in its own units. The plate is 1000 units wide.
            probe = """
const placed = document.createElement('meta');
placed.name = 'autofig-placement';
const rows = [...document.querySelectorAll('svg > g > text')].filter(t => t.getAttribute('font-weight') === '700' &&
  Number(t.getAttribute('font-size')) >= 30 && t.getAttribute('x') === '38').map(t => t.getBBox());
placed.content = btoa(JSON.stringify({height: plate.height,
  images: [...document.querySelectorAll('svg image')].map(i => ['x','y','width','height'].map(k => Number(i.getAttribute(k)))),
  headline: rows.length ? [Math.min(...rows.map(b => b.x)), Math.min(...rows.map(b => b.y)),
                           Math.max(...rows.map(b => b.x + b.width)), Math.max(...rows.map(b => b.y + b.height))] : null}));
document.head.append(placed);
"""
            code = code.replace("plate.download('figure','png');", probe + "\nplate.download('figure','png');")
        page=tmp/'figure.html'
        page.write_text('<meta charset="utf-8"><body><svg></svg><script>'+code+'</script>')
        dom=tmp/'rendered.html'
        browser_args=[browser,'--headless','--disable-gpu','--disable-background-networking',
                '--no-first-run','--no-default-browser-check','--use-mock-keychain',
                '--disable-extensions','--disable-sync','--user-data-dir='+str(tmp/'profile'),
                '--virtual-time-budget=10000','--dump-dom',page.as_uri()]
        for attempt in range(2):
            # Chrome can finish the PNG and then spend the full timeout shutting down.
            # Check only the tail while it writes; decode the complete payload once.
            with dom.open('wb') as stdout, dom.open('rb') as monitor:
                proc=subprocess.Popen(browser_args,stdout=stdout,stderr=subprocess.DEVNULL)
                try:
                    until=time.monotonic()+45
                    while proc.poll() is None and time.monotonic()<until:
                        size=monitor.seek(0,2)
                        monitor.seek(max(0,size-128))
                        if b'</body></html>' in monitor.read():
                            try:
                                proc.wait(timeout=1)
                            except subprocess.TimeoutExpired:
                                pass
                            break
                        time.sleep(.1)
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                        try:proc.wait(timeout=2)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                            proc.wait()
            match=re.search(rb'<body>data:image/png;base64,([^<]+)</body>',dom.read_bytes())
            if match or proc.returncode:
                break
        if not match:
            if proc.returncode:
                raise ValueError(f'Headless browser exited with status {proc.returncode} before producing a PNG.')
            raise ValueError('Browser did not finish the PNG export.')
        if layout is not None:
            audit = re.search(rb'<meta name="autofig-layout" content="([A-Za-z0-9+/=]+)">',dom.read_bytes())
            if not audit:
                raise ValueError('Browser did not return label measurements.')
            layout.update(method='vector label bounds v1', panels=json.loads(base64.b64decode(audit[1])))
        if placement is not None:
            placed = re.search(rb'<meta name="autofig-placement" content="([A-Za-z0-9+/=]+)">',dom.read_bytes())
            if not placed:
                raise ValueError('Browser did not return the figure placement.')
            placement.update(json.loads(base64.b64decode(placed[1])))
        output.write_bytes(base64.b64decode(match[1],validate=True))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--first',action='store_true')
    args=parser.parse_args()
    export(json.loads(args.report.read_text()),args.output,args.first)
