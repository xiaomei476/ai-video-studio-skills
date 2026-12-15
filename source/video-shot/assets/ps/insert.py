from pathlib import Path
import sys,subprocess as sp,time,json
if '--approved' not in sys.argv or len(list(Path('keys').glob('k*.png')))!=5:sys.exit('Review five images')
def run(name,cmd):
    t=time.monotonic()
    def sample():return int(sp.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],creationflags=sp.CREATE_NO_WINDOW).splitlines()[0])
    peak=sample()
    p=sp.Popen(cmd,stdout=open(name+'.log','wb'),stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW)
    while p.poll() is None:
        peak=max(peak,sample());time.sleep(.12)
    d=dict(sec=round(time.monotonic()-t,3),peakMiB=peak,exit=p.returncode,command=cmd)
    Path(name+'.json').write_text(json.dumps(d,indent=2))
    if p.returncode:sys.exit(p.returncode)
ff=['ffmpeg','-v','error','-nostdin','-n']
run('overlay',ff+['-i',Path('plate.txt').read_text(encoding='utf8'),'-framerate','5/3','-i','keys/k%d.png','-filter_complex','[0:v]fps=24[b];[1:v]scale=1040:-2[p];[b][p]overlay=0:-274:format=auto,format=yuv420p','-t','3','-an','-c:v','libx264','-crf','15','-threads','6','insert.mp4'])
run('proof-final',ff+['-i','insert.mp4','-vf','fps=2,scale=400:224,tile=2x3','-frames:v','1','-update','1','final.png'])
