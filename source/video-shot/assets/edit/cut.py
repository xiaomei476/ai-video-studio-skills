"""24 fps video-only EDL + voice, music, cues. Run in the edit folder."""
from pathlib import Path
import json,os,sys,subprocess as sp,time,re,ctypes as c
from datetime import datetime
root=Path.cwd()
vu=Path(os.environ['VIDEO_SHOT_VIDEO_USE'])
edl=json.loads(Path('cut.json').read_text(encoding='utf8'))
mode=sys.argv[1]
assert mode in ('keys','render','sound','verify')
log=root/'run.jsonl'
lib=c.CDLL('nvml.dll')
assert lib.nvmlInit_v2()==0
dev=c.c_void_p()
assert lib.nvmlDeviceGetHandleByIndex_v2(0,c.byref(dev))==0
def vram():
    a=(c.c_ulonglong*3)()
    assert lib.nvmlDeviceGetMemoryInfo(dev,c.byref(a))==0
    return round(a[2]/1048576)
def call(label,cmd):
    cmd=list(map(str,cmd)); start=time.monotonic();samples=[vram()]
    with open(label+'.log','wb') as out:
        p=sp.Popen(cmd,stdout=out,stderr=sp.STDOUT,env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1'),creationflags=sp.CREATE_NO_WINDOW)
        while p.poll() is None:
            samples.append(vram());time.sleep(.15)
    rec=dict(stage=mode,name=label,args=cmd,exit=p.returncode,seconds=round(time.monotonic()-start,3),peakMiB=max(samples))
    with log.open('a',encoding='utf8') as f:print(json.dumps(rec,ensure_ascii=False),file=f)
    print(label,p.returncode,rec['seconds'],flush=True)
    if p.returncode:sys.exit(p.returncode)
ff=['ffmpeg','-hide_banner','-nostdin','-n']
if mode=='sound':
    call('mix',ff+['-i','speech.wav','-i','bed.wav','-i','cues.wav','-filter_complex',
        '[0:a]asplit=2[voice][ctrl];[1:a][ctrl]sidechaincompress=threshold=0.024:ratio=6:attack=18:release=320:makeup=1[bg];[voice][bg][2:a]amix=inputs=3:normalize=0,loudnorm=I=-15:TP=-1.8:LRA=7:print_format=summary,aresample=48000','-c:a','pcm_s16le','sound.wav'])
times=[0.23,2.35,4.86,6.37,8.29]
if mode=='keys':
    Path('keys').mkdir(exist_ok=True)
    for i,t in enumerate(times):
        sec=t
        for r in edl['ranges']:
            length=r['end']-r['start']
            if sec<length:break
            sec-=length
        call('key'+str(i),ff+['-ss',str(r['start']+sec),'-i',edl['sources'][r['source']],'-vf',f'scale=1920:1080,setsar=1,setpts=PTS-STARTPTS+{t}/TB,ass=sub.ass,setpts=PTS-STARTPTS','-frames:v','1',f'keys/{i}.png'])
if mode=='render':
    if not all(Path(f'keys/{i}.png').is_file() for i in range(5)) or '--approved' not in sys.argv:sys.exit('Review five images first')
    if Path('clip.mp4').exists():sys.exit('Choose a new version')
    if not Path('picture.mp4').exists():
        call('edl',[vu/'Runtime/Scripts/python.exe','-B',vu/'source/video-use/helpers/render.py','cut.json','--no-subtitles','--no-loudnorm','--fps','24','-o','picture.mp4'])
    call('nvenc',ff+['-i','picture.mp4','-i','sound.wav','-map','0:v:0','-map','1:a:0','-vf','fps=24,tpad=stop_mode=clone:stop_duration=2,trim=end_frame=234,ass=sub.ass,format=yuv420p','-c:v','h264_nvenc','-preset','p6','-rc','vbr','-cq','16','-b:v','0','-c:a','aac','-b:a','224k','-ar','48000','-movflags','+faststart','clip.mp4'])
if mode=='verify':
    call('proof',ff+['-i','clip.mp4','-vf','fps=2,scale=416:234,tile=4x5','-frames:v','1','proof.png'])
    call('qa',[sys.executable,'-B','qa.py','clip.mp4'])
