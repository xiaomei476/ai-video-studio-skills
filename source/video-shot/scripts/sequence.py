"""Review Wan's 49 PNGs before making a silent 3s 16 fps insert."""
import sys, json, time, subprocess as sp, hashlib, shutil, ctypes as ct
from pathlib import Path
root=Path.cwd()
record=json.loads(Path("receipt.json").read_text(encoding="utf8"))
if record['status']!='ok':sys.exit('Wan job incomplete')
names=record['results'][0]['images']
frames=sorted(Path("output").glob("*.png"))
if len(names)!=49 or sorted(names)!=[f.name for f in frames]:sys.exit("Need all 49 images from this run")
prefix=frames[0].name.removesuffix("00001_.png")
if any(p.name!=f'{prefix}{i:05d}_.png' for i,p in enumerate(frames,1)):sys.exit('Unexpected sequence')
src=['-framerate','16','-start_number','1','-i',f'output/{prefix}%05d_.png']
nv=ct.CDLL('nvml.dll');dev=ct.c_void_p()
if nv.nvmlInit_v2() or nv.nvmlDeviceGetHandleByIndex_v2(0,ct.byref(dev)):sys.exit('NVML failure')
def run(name,argv):
    t=time.monotonic(); peak=0
    with open(name+'.log','wb') as log:
        p=sp.Popen(argv,stdout=log,stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW)
        while True:
            mem=(ct.c_ulonglong*3)()
            if nv.nvmlDeviceGetMemoryInfo(dev,ct.byref(mem))==0:peak=max(peak,round(mem[2]/1048576))
            if p.poll()!=None:break
            time.sleep(.12)
    data=dict(args=argv,seconds=round(time.monotonic()-t,3),exit=p.returncode,peakMiB=peak)
    Path(name+'.json').write_text(json.dumps(data,indent=2));print(data)
    if p.returncode:sys.exit(p.returncode)
ff=['ffmpeg','-v','error','-nostdin','-n']
keys=Path('keys')
if sys.argv[1]=='keys':
    keys.mkdir(exist_ok=True)
    for i in (0,12,24,36,48):shutil.copyfile(frames[i],keys/f'{i:02d}.png')
    run('contact',ff+src+['-vf','scale=240:132,tile=7x7','-frames:v','1','-update','1','all.png'])
elif sys.argv[1]=='encode':
    if '--approved' not in sys.argv or not Path('all.png').exists():sys.exit('Inspect keys and all.png first')
    for i in (0,12,24,36,48):
        if (keys/f'{i:02d}.png').read_bytes()!=frames[i].read_bytes():sys.exit('stale keys')
    run('encode',ff+src+['-vf','scale=1964:1080:flags=lanczos,crop=1920:1080,setsar=1,format=yuv420p','-frames:v','48','-an','-c:v','libx264','-threads','6','-crf','15','-movflags','+faststart','clip.mp4'])
    run('decoded',['ffprobe','-v','error','-count_frames','-show_entries','stream=width,height,nb_read_frames,r_frame_rate,duration','-of','json','clip.mp4'])
    s=json.loads(Path('decoded.log').read_text())['streams'][0]
    if (s['width'],s['height'],s['r_frame_rate'],s['nb_read_frames'],float(s['duration']))!=(1920,1080,'16/1','48',3.0):sys.exit('Unexpected output')
    run('proof',ff+['-i','clip.mp4','-vf','fps=2,scale=480:270,tile=2x3','-frames:v','1','-update','1','proof.png'])
else:sys.exit('keys | encode --approved')
