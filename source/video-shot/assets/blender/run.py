"""Run in the same folder as scene.py, copied there for each new shot."""
from pathlib import Path
import argparse,os,sys,time,subprocess as sp,json,math
from ctypes import CDLL,byref,c_uint,c_ulonglong,c_void_p,Structure
root=Path.cwd()
ap=argparse.ArgumentParser()
ap.add_argument('stage',choices=('draft','keys','full','label','check','compile'))
ap.add_argument('--device',choices=['CPU','OPTIX','CUDA'],default='OPTIX')
ap.add_argument('--samples',type=int,default=12)
ap.add_argument('--approved',action='store_true')
a=ap.parse_args()
if not (root/'scene.py').is_file():sys.exit('Use the shot directory as the working directory.')
if a.stage in ('compile','full') and (root/'clip.mp4').exists():
    sys.exit('Preserve the existing clip. Use a distinct working directory.')
if a.stage in ('compile','full') and not a.approved:
    sys.exit('Review labeled keys before creating a full-length video.')
raw=root/'scratch'
for f in ['keys','scratch','frames']: (root/f).mkdir(exist_ok=True)
os.environ.update(TMP=str(raw),TEMP=str(raw),BLENDER_USER_RESOURCES=str(raw/'resources'),PYTHONDONTWRITEBYTECODE='1',CUDA_CACHE_PATH=str(raw/'cuda'))
B=os.environ['VIDEO_SHOT_BLENDER']
class Mem(Structure):
    _fields_=[('total',c_ulonglong),('free',c_ulonglong),('used',c_ulonglong)]
nv=CDLL('nvml.dll')
assert nv.nvmlInit_v2()==0
dev=c_void_p()
assert nv.nvmlDeviceGetHandleByIndex_v2(c_uint(0),byref(dev))==0
def snap():
    info=Mem()
    if nv.nvmlDeviceGetMemoryInfo(dev,byref(info))!=0:raise RuntimeError('NVML unavailable')
    u=(c_uint*2)()
    nv.nvmlDeviceGetUtilizationRates(dev,byref(u))
    return round(info.used/1048576),u[0]
def call(tag,cmd):
    with open(root/(tag+'.log'),'wb') as out:
        start=time.monotonic();v=[snap()]
        child=sp.Popen(cmd,stdout=out,stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW)
        while child.poll() is None:
            time.sleep(.30);v.append(snap())
        elapsed=time.monotonic()-start
    rec={'command':sp.list2cmdline(cmd),'exit':child.returncode,'seconds':round(elapsed,3),'start_MiB':v[0][0],'peak_MiB':max(x[0] for x in v),'end_MiB':v[-1][0],'max_util':max(x[1] for x in v),'samples':len(v)}
    print(tag,rec,flush=True)
    (root/(tag+'.json')).write_text(json.dumps(rec,indent=2,ensure_ascii=False),encoding='utf8')
    if child.returncode:sys.exit(child.returncode)
if a.stage in ['draft','keys','full']:
    if a.stage=='full' and (not a.approved or len(list((root/'keys').glob('*.png')))<3):
        sys.exit('Visually review at least 3 keyframes before rendering.')
    if a.device!='CPU':
        os.environ.pop('CUDA_VISIBLE_DEVICES',None)
        if snap()[0]>4100:sys.exit('Busy GPU. Queue this job.')
    call(a.stage,[B,'-b','--factory-startup','--disable-autoexec','--offline-mode','--python-exit-code','5','-P','scene.py','--','--device',a.device,'--pass',a.stage,'--samples',str(a.samples)])

# Generate labels from actual projected locations, keeping typography in screen space.
head="""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Label,Microsoft YaHei,56,&H00F0FCF8,&H00FFFFFF,&HC0000000,&HCC000000,-1,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
def stamp(k):
    return f'0:00:{k//100:02d}.{k%100:02d}'
def written(frame,coords,static=False):
    t1,t2=(0,301) if static else ((frame-1)*100//24,frame*100//24)
    lines=[]
    def event(content,level=1):
        lines.append(f'Dialogue: {level},{stamp(t1)},{stamp(t2)},Label,,0,0,0,,{content}')
    def bgr(rgb):return rgb[4:]+rgb[2:4]+rgb[:2]
    def txt(x,y,text,size,color,font="Microsoft YaHei",pos=5):
        event(r'{\an%d\pos(%d,%d)\fs%d\1c&H%s&\fn%s}%s'%(pos,x,y,size,bgr(color),font,text),2)
    def poly(points,color,alpha='00'):
        d='m '+' '.join(str(round(q)) for q in points[0])+' l '+' '.join(str(round(q)) for xy in points[1:] for q in xy)
        event(r'{\p1\an7\pos(0,0)\1a&H%s&\1c&H%s&}%s'%(alpha,bgr(color),d))
    def line(x0,y0,x1,y1,w,color,alpha='00'):
        dx,dy=x1-x0,y1-y0
        length=math.hypot(dx,dy)
        if length==0:return
        a,b=-w*dy/(2*length),w*dx/(2*length)
        poly([(x0+a,y0+b),(x0-a,y0-b),(x1-a,y1-b),(x1+a,y1+b)],color,alpha)
    def dot(x,y,r,color):
        poly([(x+r*math.cos(i*math.pi/12),y+r*math.sin(i*math.pi/12)) for i in range(24)],color)
    mint='94F2D3';white='F7F8EE';amber='FF9867'
    line(96,55,96,114,9,mint)
    txt(125,82,'第一次加载本地模型',75,white,pos=4)
    # Orange 3D block as a key to the only animated element.
    for x in (1582,1614):
        poly([(x,74),(x+18,74),(x+19,98),(x+1,98)],'FF6240')
        poly([(x,74),(x+9,67),(x+27,67),(x+18,74)],'FFBE87')
        poly([(x+18,74),(x+27,67),(x+28,91),(x+19,98)],'D44C35')
    txt(1660,82,'模型数据',45,'FFD7BD',pos=4)
    line(92,143,1828,143,2,'4A605F','65')
    for k,(zh,en) in enumerate(zip(('固态硬盘','内存','传输通道','显存'),('SSD','RAM','PCIe','VRAM'))):
        x,y=coords[k]
        cx=(300,695,1080,1510)[k]
        color=mint if (k==0 or (k==1 and frame>=26) or (k==3 and frame>=58)) else white
        textcolor=amber if k==2 else color
        txt(cx,217,zh,62,textcolor)
        txt(cx,273,en,44,amber if k==2 else 'A2CDC7','Consolas')
        lead=amber if k==2 else mint
        top=311
        # Horizontally stable labels, flexible tracking lines to the individual chips.
        if k==3:
            p=411 if frame<31 else 398
            line(cx,top,cx,p-55,3,lead,'37')
            line(cx,p-55,x,p,3,lead,'37')
            line(x,p,x,y,3,lead,'37')
        elif k==2:
            line(cx,top,x,411,3,lead,'25')
            line(x,411,x,y,2,lead,'95' if 40<=frame<=59 else '42')
        else:
            line(cx,top,x,y,3,lead,'2C')
        dot(x,y,11,'101F22')
        dot(x,y,8,lead)
    return '\n'.join(lines)+'\n'
if a.stage in ['keys','label']:
    coords=json.loads((raw/'keys'/'tracks.json').read_text())
    for k,v in coords.items():
        ass='scratch/keys/%03d.ass'%int(k)
        Path(ass).write_text(head+written(int(k),v,True),encoding='utf8')
        call('scratch/labels%03d'%int(k),['ffmpeg','-y','-v','error','-i',f'scratch/keys/{int(k):03}.png','-vf','ass='+ass,'-frames:v','1',f'keys/{int(k):03}.png'])
if a.stage in ['full','compile']:
    if not a.approved:sys.exit('Review and approve the labeled keys before encoding.')
    coords=json.loads((raw/'full'/'tracks.json').read_text())
    assert len(coords)==72
    Path('labels.ass').write_text(head+''.join(written(int(k),v) for k,v in coords.items()),encoding='utf8')
    call('encode',['ffmpeg','-n','-v','warning','-framerate','24','-start_number','1','-i','scratch/full/%03d.png','-vf','ass=labels.ass,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p','-frames:v','72','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-c:v','libx264','-preset','fast','-threads','6','-crf','15','-an','-movflags','+faststart','clip.mp4'])
if a.stage in ['full','compile','check']:
    call('verify',['ffprobe','-v','error','-count_frames','-show_entries','format=duration:stream=codec_name,width,height,r_frame_rate,nb_read_frames','-of','json','clip.mp4'])
    rec=json.loads(Path('verify.log').read_text())
    assert len(rec['streams'])==1
    assert rec['streams'][0]==dict(codec_name='h264',width=1920,height=1080,r_frame_rate='24/1',nb_read_frames='72')
    assert float(rec['format']['duration'])==3.
    call('proof',['ffmpeg','-y','-v','error','-i','clip.mp4','-vf',r'select=eq(n\,0)+eq(n\,16)+eq(n\,30)+eq(n\,46)+eq(n\,69),scale=960:540','-fps_mode','passthrough','frames/%02d.png'])
    call('contact',['ffmpeg','-y','-v','error','-i','clip.mp4','-vf','scale=240:135,tile=8x9','-frames:v','1','scratch/strip.png'])
