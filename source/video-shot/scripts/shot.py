"""One isolated local ComfyUI instance per job. Never contacts or unloads Qwen."""
from pathlib import Path
import sys, os, time, json, argparse, socket, subprocess as sp, threading, shutil
import psutil, requests, cv2, numpy as np
studio=Path(os.environ['VIDEO_SHOT_WORKFLOW_ROOT'])
wf=studio/'source/workflows'
app=Path(os.environ['VIDEO_SHOT_COMFY_APP'])
sys.path.insert(0,str(studio/'source'))
import cherry_comic_mcp as guard

def read(f):
    return json.loads(f.read_text(encoding='utf-8-sig'))
def write(f,d):
    f.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
def convert():
    ui=read(wf/'moss-canny.json')
    links={i:[str(n),slot] for i,n,slot,*_ in ui['links']}
    keys={'LoadImage':['image'],'UNETLoader':['unet_name','weight_dtype'],
          'LoraLoaderModelOnly':['lora_name','strength_model'],'CLIPLoader':['clip_name','type','device'],
          'VAELoader':['vae_name'],'TextEncodeMOSSImageEdit':['prompt','edit_format','image_strength'],
          'EmptyLatentImage':[None,None,'batch_size'],'KSampler':['seed',None,'steps','cfg','sampler_name','scheduler','denoise'],
          'GetImageSize':[],'VAEDecode':[]}
    graph={}
    for n in ui['nodes']:
        t=n['type']
        inputs={x['name']:links[x['link']] for x in n.get('inputs',[]) if x.get('link') is not None}
        if t=='PreviewImage':
            if inputs['images'][0]=='1':continue
            t='SaveImage'
            inputs['filename_prefix']='frame'
        else:
            for k,v in zip(keys[t],n.get('widgets_values',[])):
                if k:inputs[k]=v
        graph[str(n['id'])]=dict(class_type=t,inputs=inputs)
    graph['8']['inputs']['prompt']='雨夜书房的电脑和暖色台灯'
    return graph

def vram():
    v=sp.check_output(['nvidia-smi','--query-gpu=memory.used,memory.free','--format=csv,noheader,nounits'],creationflags=sp.CREATE_NO_WINDOW,timeout=8)
    return list(map(int,v.splitlines()[0].split(b',')))
def run():
    a=argparse.ArgumentParser()
    a.add_argument('model',choices=['h3','moss','canny','wan'])
    a.add_argument('folder',type=Path)
    a.add_argument('--text',required=True)
    a.add_argument('--seed',required=True,type=int)
    a.add_argument('--input',type=Path)
    a.add_argument('--drafts',action='store_true')
    a.add_argument('--plan',action='store_true')
    opt=a.parse_args()
    path=opt.folder.resolve()
    if not path.is_relative_to(Path.cwd().resolve()) or path.exists():a.error('use a fresh subfolder of cwd')
    mode=opt.model
    if mode in ('wan','canny') and not opt.input:a.error('image required')
    if mode=='wan' and opt.drafts:a.error('inspect stills first')
    if not 0<=opt.seed<2**53-3:a.error('seed out of range')
    path.mkdir(parents=True)
    for n in ['input','output','temp','user','custom_nodes']:(path/n).mkdir()
    width,height=(768,448) if opt.drafts else (1024,576)
    if opt.input:
        img=cv2.imdecode(np.fromfile(opt.input,dtype=np.uint8),cv2.IMREAD_COLOR)
        if img is None:raise ValueError('invalid source image')
        if mode=='canny':
            img=cv2.resize(img,(width,height),interpolation=cv2.INTER_AREA)
            cv2.imencode('.png',cv2.Canny(img,100,200))[1].tofile(path/'input/edge.png')
        else:cv2.imencode('.png',img)[1].tofile(path/'input/first.png')
    if mode=='canny':g=convert()
    else:g=read(wf/({'h3':'minimax-h3-t2i','moss':'moss-t2i','wan':'wan2.2-i2v-a14b-fp8'}[mode]+'.api.json'))
    def setn(i,**kw):g[str(i)]['inputs'].update(kw)
    if mode=='h3':
        setn(4,width=width,height=height,prompt=opt.text)

    if mode=='moss':setn(4,text=opt.text);setn(6,width=width,height=height)
    if mode=='canny':setn(8,prompt=opt.text)
    if mode=='canny':
        sources=[k for k,v in g.items() if v['class_type']=='LoadImage']
        if sources!=['1']:raise ValueError('unexpected UI graph input')
        setn(1,image='edge.png')
    if mode=='wan':
        setn(7,text=opt.text);setn(8,text='cut, zoom, jitter, warped face, extra fingers, altered clothing, captions, letters, distorted hands')
        setn(9,image='first.png');setn(10,width=640,height=352)
    output=next(k for k,n in g.items() if n['class_type']=='SaveImage')
    graphs=[]
    for i in range(3 if opt.drafts else 1):
        seed=opt.seed+i
        hits=[]
        for key,node in g.items():
            field={'KSampler':'seed','KSamplerAdvanced':'noise_seed'}.get(node['class_type'])
            if field:
                node['inputs'][field]=seed
                hits.append([key,field,seed])
        if len(hits)!=(2 if mode=='wan' else 1):raise ValueError('unexpected sampler layout')
        setn(output,filename_prefix='s'+str(seed))
        write(path/f'{seed}.api.json',g)
        graphs.append(json.loads(json.dumps(g)))
    port=18199
    cmd=[str(app/'python_embeded/python.exe'),'-B','-s',str(wf/'comfy_bootstrap.py'),'--listen','127.0.0.1','--port',str(port),'--disable-auto-launch','--offline','--disable-all-custom-nodes','--enable-dynamic-vram','--fast-disk','--disable-pinned-memory','--disable-assets','--preview-method','none','--extra-model-paths-config',str(wf/'models.yaml'),'--base-directory',str(path)]
    for name in ['input','output','temp','user']:cmd.extend(['--'+name+'-directory',str(path/name)])
    meta=dict(args=[sys.executable,*sys.argv],cwd=str(Path.cwd()),command=cmd,status='plan',results=[])
    write(path/'receipt.json',meta)
    if opt.plan:return
    start=time.monotonic()
    with guard.gpu_slot('video-shot-'+mode) as acquired:
        if not acquired or vram()[1]<5250:raise RuntimeError('GPU occupied. Do not unload another task.')
        with socket.socket() as sock:sock.bind(('127.0.0.1',port))
        if shutil.disk_usage(path).free<4*2**30:raise RuntimeError('Low disk')
        url='http://127.0.0.1:'+str(port)
        session=requests.Session();session.trust_env=False
        def api(route,data=None):
            r=session.request('GET' if data is None else 'POST',url+route,json=data,timeout=20)
            if not r.ok:raise RuntimeError(r.text[:1500])
            return r.json()
        env=dict(os.environ,TEMP=str(path/'temp'),TMP=str(path/'temp'),TORCH_HOME=str(path/'temp/torch'),HF_HOME=str(path/'temp/hf'))
        p=sp.Popen(cmd,cwd=app/'ComfyUI',env=env,stdout=(path/'server.log').open('wb'),stderr=sp.STDOUT,creationflags=sp.CREATE_NO_WINDOW)
        def elapsed():return round(time.monotonic()-start,2)
        def monitor():
            with (path/'usage.csv').open('w') as f:
                print('sec,boardMiB,freeMiB,ramFreeMiB',file=f,flush=True)
                while p.poll() is None:
                    used,free=vram()
                    meta['peakMiB']=max(used,meta.get('peakMiB',0))
                    print(elapsed(),used,free,psutil.virtual_memory().available//1048576,sep=',',file=f,flush=True)
                    time.sleep(1)
        worker=None
        try:
            worker=threading.Thread(target=monitor,daemon=True);worker.start()
            while p.poll() is None and elapsed()<180:
                try:api('/system_stats');break
                except requests.ConnectionError:time.sleep(1)
            else:raise RuntimeError('start failed')
            if p.poll() is not None:raise RuntimeError('server stopped')
            meta.update(startup=elapsed(),status='running')
            for graph in graphs:
                then=elapsed()
                q=api('/queue')
                if q['queue_pending'] or q['queue_running']:raise RuntimeError('busy')
                res=api('/prompt',{'prompt':graph})
                if res.get('node_errors'):raise RuntimeError(str(res['node_errors'])[:1200])
                pid=res['prompt_id']
                while p.poll() is None and elapsed()-then<3600:
                    h=api('/history/'+pid).get(pid)
                    if h:
                        write(path/(pid+'.history.json'),h)
                        files=h['outputs'].get(output,{}).get('images',[])
                        if h['status']['status_str']!='success' or len(files)!=(49 if mode=='wan' else 1):raise RuntimeError('see history '+pid)
                        meta['results'].append(dict(id=pid,seconds=round(elapsed()-then,2),images=[x['filename'] for x in files]))
                        write(path/'receipt.json',meta);print(meta['results'][-1]['seconds'],flush=True);break
                    time.sleep(2)
                else:raise RuntimeError('timeout or server lost')
            meta['status']='ok'
        finally:
            if p.poll() is None:p.terminate()
            try:p.wait(timeout=20)
            except sp.TimeoutExpired:p.kill();p.wait()
            meta.update(child_stop=p.returncode,elapsed=elapsed())
            if worker and worker.ident:worker.join(6)
            time.sleep(1)
            meta['freeAfterMiB']=vram()[1]
            write(path/'receipt.json',meta)
if __name__=='__main__':run()
