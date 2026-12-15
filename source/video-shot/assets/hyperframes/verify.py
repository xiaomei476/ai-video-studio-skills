from pathlib import Path
import sys,os,time,subprocess as sp,json
base=Path(__file__).resolve().parent
os.chdir(base)
tmp=base/'tmp'
tmp.mkdir(exist_ok=True)
(base/'logs').mkdir(exist_ok=True)
rt=Path(os.environ['VIDEO_SHOT_HYPERFRAMES'])
cli=rt/'node_modules/hyperframes/bin/hyperframes.mjs'
node=Path(os.environ['VIDEO_SHOT_NODE'])
chrome=Path(os.environ['VIDEO_SHOT_CHROME'])
env=os.environ.copy()
env.update(dict(CI='1',HYPERFRAMES_NO_TELEMETRY='1',HYPERFRAMES_NO_UPDATE_CHECK='1',HYPERFRAMES_SKIP_SKILLS='1',HYPERFRAMES_CACHE_DIR=str(tmp/'hf-cache'),HYPERFRAMES_FONT_CACHE_DIR=str(tmp/'fonts'),HYPERFRAMES_EXTRACT_CACHE_DIR=str(tmp/'extract'),HYPERFRAMES_BROWSER_PATH=str(chrome),HYPERFRAMES_PREVIEW_BROWSER_GPU_MODE='software',NODE_DISABLE_COMPILE_CACHE='1',TMP=str(tmp),TEMP=str(tmp),USERPROFILE=str(tmp),HOME=str(tmp),npm_config_offline='true',npm_config_cache=str(tmp/'npm'),PRODUCER_BROWSER_GPU_MODE='software',PRODUCER_DISABLE_GPU='1',PRODUCER_RESTRICT_PAGE_NETWORK='true'))
jobs={'version':['--version'],'lint':['lint','site','--json'],'validate':['validate','site','--json'],'inspect':['inspect','site','--at','0.25,0.78,1.48,2.12,2.78,3.83','--json'],'check':['check','site','--at','0.25,0.78,1.48,2.12,2.78,3.83','--json'],'map':['keyframes','site','--json'],'keys':['snapshot','site','--at','0.25,0.83,1.54,2.12,3.74','--no-end','--output','keys','--keep','--no-browser-gpu'],'render':['render','site','--fps','24','--quality','delivery','--workers','1','--no-browser-gpu','--output','clip.mp4','--strict']}
def run(tag,args):
  stamp=round(time.time()*1000)
  stem=base/'logs'/f'{stamp}-{tag}'
  start=time.perf_counter()
  stats=[]
  with stem.with_suffix('.log').open('wb') as out:
    proc=sp.Popen(args,env=env,stdout=out,stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW)
    while True:
      try:
        v=sp.check_output(['nvidia-smi','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],timeout=2,creationflags=sp.CREATE_NO_WINDOW).decode().strip().split(',')
        stats.append([round(time.perf_counter()-start,3),*map(int,v)])
      except Exception as e: print('nvidia-smi',type(e).__name__)
      if proc.poll() is not None:break
      time.sleep(.33)
  d={'tag':tag,'command':sp.list2cmdline([str(x) for x in args]),'seconds':round(time.perf_counter()-start,3),'rc':proc.returncode,'gpu_peak_board_mib':max([s[1] for s in stats],default=None),'log':stem.with_suffix('.log').name}
  print(d,flush=True)
  stem.with_suffix('.json').write_text(json.dumps({**d,'board_samples':stats},ensure_ascii=False,indent=2),encoding='utf8')
  if proc.returncode:
    print(stem.with_suffix('.log').read_text(encoding='utf8',errors='replace')[-800:],flush=True)
  return proc.returncode
fail=0
for tag in sys.argv[1:]:
 if tag=='render':
  assert len(list((base/'keys').glob('*.png')))>=3
  assert (base/'review.md').is_file() and not (base/'clip.mp4').exists()
 if tag=='verify':
  rc=run('probe',['ffprobe','-v','error','-show_entries','format=duration:stream=codec_name,width,height,r_frame_rate,nb_frames','-of','json','clip.mp4'])
  rc|=run('decode',['ffmpeg','-v','error','-xerror','-i','clip.mp4','-f','null','-'])
  rc|=run('proof',['ffmpeg','-v','error','-i','clip.mp4','-vf',"select='eq(n,0)+eq(n,19)+eq(n,38)+eq(n,55)+eq(n,75)+eq(n,95)',scale=640:-1,tile=2x3",'-frames:v','1','-update','1','-y','proof.png'])
 else:
  rc=run(tag,[node,cli,*jobs[tag]])
 fail=max(fail,rc)
sys.exit(fail)
