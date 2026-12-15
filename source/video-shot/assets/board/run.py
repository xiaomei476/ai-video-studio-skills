"""Windows console driver for an editable GPU/VRAM cutaway. Use route.py in the project work tree."""
import argparse, hashlib, json, os, subprocess as sp, time
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parent
INK = os.environ['VIDEO_SHOT_INKSCAPE']
BL = os.environ['VIDEO_SHOT_BLENDER']
p = argparse.ArgumentParser()
p.add_argument('stage', choices=['plan','keys','render','check'])
p.add_argument('--device', choices=['OPTIX','CPU','CUDA'], default='OPTIX')
p.add_argument('--approved', action='store_true')
a = p.parse_args()
tmp = ROOT/'tmp'
env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp), INKSCAPE_PROFILE_DIR=str(tmp/'ink'),
           BLENDER_USER_CONFIG=str(tmp/'config'), PYTHONDONTWRITEBYTECODE='1')
ink = [INK, 'layout.svg', '--actions=select-all;object-stroke-to-path',
       '--export-plain-svg', '--export-filename=traces.svg']
def blender(stage):
    return [BL,'-b','--factory-startup','--disable-autoexec','--offline-mode',
            '--python-exit-code','5','-P','scene.py','--',stage,a.device]

def log(**kw):
    with (ROOT/'run.jsonl').open('a',encoding='utf8') as f:
        f.write(json.dumps(kw,ensure_ascii=False)+'\n')

def run(label, args):
    print(sp.list2cmdline(args),flush=True)
    start = time.perf_counter()
    with (ROOT/(label+'.log')).open('ab') as f:
        out = sp.run(args,cwd=ROOT,env=env,stdout=f,stderr=sp.STDOUT)
    log(command=args, exit=out.returncode, seconds=round(time.perf_counter()-start,3))
    out.check_returncode()

def check():
    from PIL import Image
    report=json.loads(Path('render.json').read_text())
    if not Path('board.blend').stat().st_size or report['tracks'] != 12 or report['pulses'] != 12:
        raise RuntimeError('Missing scene geometry')
    files=['keys/'+name+'.png' for name in ['hero','plan','macro']]+['hero.png']
    for f in files:
        with Image.open(f) as im:
            im.load()
            if im.size != ((1920,1080) if f=='hero.png' else (960,540)):
                raise ValueError((f,im.size))
            hist=im.convert('L').histogram()
            if (sum(hist[:6])+sum(hist[250:]))/sum(hist) > .35:
                raise ValueError('Check exposure: '+f)
    log(checked=files,sha256=hashlib.sha256(Path('hero.png').read_bytes()).hexdigest())
    print(report)

def main():
    if ROOT!=Path.cwd().resolve() or 'work' not in [s.lower() for s in ROOT.parts]:
        raise ValueError('Use a copied shot folder in work/')
    for name in ('keys','hero.png','board.blend','tmp','traces.svg','render.json','keys.json','run.jsonl'):
        if not (ROOT/name).resolve().is_relative_to(ROOT):
            raise ValueError(name)
    if a.stage=='plan':
        for cmd in (ink,blender('keys'),blender('render')):
            print(sp.list2cmdline(cmd))
        return
    if a.stage=='check':
        return check()
    if any(Path(f).exists() for f in ('board.blend','hero.png')):
        raise FileExistsError('Use a fresh shot folder')
    tmp.mkdir(exist_ok=True)
    if a.stage=='keys':
        Path('keys').mkdir(exist_ok=True)
        run('inkscape',ink)
        paths=ET.parse('traces.svg').findall('.//{*}path')
        if len(paths)!=12 or any(not n.attrib['d'].strip().lower().endswith('z') for n in paths):
            raise ValueError('Expected 12 closed outlines')
    elif not a.approved or not Path('preview.sha256').exists():
        raise ValueError('Use route.py after visual review')
    run(a.stage,blender(a.stage))

if __name__=='__main__':
    start=time.perf_counter()
    status=1
    try:
        main()
        status=0
    finally:
        if a.stage!='plan' and 'work' in [s.lower() for s in ROOT.parts] and (ROOT/'run.jsonl').resolve().parent==ROOT:
            log(action=a.stage,exit=status,seconds=round(time.perf_counter()-start,3))
