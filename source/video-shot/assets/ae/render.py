"""Run from a copy of this folder. Use AE's actual local output module names."""
import os
import sys,json,time,subprocess as sp
from pathlib import Path
root=Path.cwd()
ae=Path(os.environ['VIDEO_SHOT_AE_DIR'])
def run(tag,args,limit=100):
    if Path(tag+'.json').exists():sys.exit('new working directory required')
    cmd=list(map(str,args))
    t=time.monotonic()
    def memory():return int(sp.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],creationflags=sp.CREATE_NO_WINDOW).splitlines()[0])
    peak=memory()
    p=sp.Popen(cmd,stdout=open(tag+'.log','wb'),stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW,stdin=sp.DEVNULL)
    while p.poll() is None:
        peak=max(memory(),peak)
        if time.monotonic()-t>limit:p.terminate();p.wait();break
        time.sleep(.2)
    rec=dict(command=cmd,sec=round(time.monotonic()-t,3),exit=p.returncode,peakMiB=peak)
    Path(tag+'.json').write_text(json.dumps(rec,ensure_ascii=False,indent=2),encoding='utf8');print(tag,p.returncode,rec['sec'],flush=True)
    if p.returncode:sys.exit(p.returncode)
base=[ae/'aerender.exe','-project',root/'load.aep','-comp','Load']
ff=['ffmpeg','-v','error','-nostdin','-n']
if sys.argv[1]=='keys':
    Path('keys').mkdir(exist_ok=True)
    Path('tiff').mkdir(exist_ok=True)
    preset=next(s for s in Path('templates.txt').read_text(encoding='utf-8-sig').splitlines() if 'TIFF' in s)
    run('sample',base+['-s','0','-e','68','-i','17','-OMtemplate',preset,'-output',root/'tiff/k_[#####].tif'])
    files=sorted(Path('tiff').glob('*.tif*'))
    if len(files)!=5:sys.exit('expect five snapshots')
    for i,f in enumerate(files):run('convert'+str(i),ff+['-i',f,'-frames:v','1','-update','1',f'keys/at{i}.png'])
    run('review',ff+['-framerate','1','-i','keys/at%d.png','-vf','scale=576:324,tile=2x3','-frames:v','1','-update','1','review.png'])
elif sys.argv[1]=='render':
    if '--approved' not in sys.argv or len(list(Path('keys').glob('at*.png')))!=5 or Path('clip.mp4').exists():sys.exit('review first or choose a new version')
    preset=next(s for s in Path('templates.txt').read_text(encoding='utf-8-sig').splitlines() if '40 Mbps' in s)
    run('native',base+['-OMtemplate',preset,'-output',root/'clip.mp4'])
    run('proof',ff+['-i','clip.mp4','-vf','fps=2,scale=480:270,tile=2x3','-frames:v','1','-update','1','proof.png'])
else:sys.exit('keys | render --approved')
