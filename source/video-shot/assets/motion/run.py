"""Rebuild from within the motion folder. Run keys, look at them, then encode."""
from pathlib import Path
import os, subprocess as sp, time, json, sys, csv
root=Path(__file__).resolve().parent
os.chdir(root)
(root/'tmp').mkdir(exist_ok=True)
(root/'qa').mkdir(exist_ok=True)
os.environ.update(TEMP=str(root/'tmp'),TMP=str(root/'tmp'),NODE_DISABLE_COMPILE_CACHE='1')
s=os.environ['MOTION_SCRIPTS']
node=os.environ['VIDEO_SHOT_NODE']
def run(label, cmd):
    t=time.perf_counter()
    name=root/'qa'/label
    with open(str(name)+'.csv','w',newline='',encoding='utf8') as data, open(str(name)+'.log','w',encoding='utf8') as log:
        observer=sp.Popen(['nvidia-smi','--query-gpu=timestamp,memory.used,utilization.gpu','--format=csv,noheader,nounits','-lms','300'],stdout=data,stderr=sp.DEVNULL,creationflags=sp.CREATE_NO_WINDOW)
        try: p=sp.run(cmd,stdout=log,stderr=sp.STDOUT,timeout=300,creationflags=sp.CREATE_NO_WINDOW)
        finally:
            observer.terminate()
            observer.wait()
        elapsed=time.perf_counter()-t
    rows=list(csv.reader(open(str(name)+'.csv',encoding='utf8')))
    vram=[int(row[1]) for row in rows if len(row)==3 and row[1].strip().isdigit()]
    rec=dict(stage=label,command=sp.list2cmdline(cmd),seconds=round(elapsed,3),exit_code=p.returncode,samples=len(vram),vram_peak_mib=max(vram,default=None),vram_base_mib=vram[0] if vram else None)
    (name.with_suffix('.json')).write_text(json.dumps(rec,ensure_ascii=False,indent=2),encoding='utf8')
    print(rec,flush=True)
    print(name.with_suffix('.log').read_text(encoding='utf8',errors='replace')[-800:],flush=True)
    p.check_returncode()
cmd=[node,'cpu.mjs','site','--size','1920x1080','--fps','24']
if sys.argv[1]=='keys':
    run('keys',cmd+['--still','0.00,0.87,1.31,2.12,3.95','--out','keys'])
    run('determinism',cmd+['--determinism'])
    run('text',cmd+['--text-check','--every','0.125','--safe','10,20,200,20','--out','qa/framing'])
elif sys.argv[1]=='encode':
    assert len(list(Path('keys').glob('*.png')))>=3
    assert not Path('clip.mp4').exists(), 'Choose a new output file.'
    run('encode',cmd+['--workers','2','--png','--crf','16','--out','clip.mp4'])
elif sys.argv[1]=='check':
    run('qa_win',[node,'inspect-win.mjs','qa','clip.mp4','--out','qa/final','--expect-size','1920x1080','--expect-fps','24','--expect-duration','4','--audio','none'])
    run('checkframes',['ffmpeg','-v','error','-i','clip.mp4','-vf','fps=4,scale=480:-1,tile=4x4','-frames:v','1','-y','qa/sequence.png'])
    run('verify',['ffprobe','-v','error','-show_entries','stream=codec_name,width,height,r_frame_rate,nb_frames,duration','-of','json','clip.mp4'])
else: raise SystemExit('keys | encode | check')
