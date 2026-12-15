"""Generate native project and previews only in a new shot. Do not reuse running hosts."""
import os
from pathlib import Path
import subprocess as sp, sys, time, psutil, json, ctypes as ct, re
from PIL import Image
root=Path.cwd()
def window_titles(pid):
    titles=[]; u=ct.windll.user32
    @ct.WINFUNCTYPE(ct.c_bool,ct.c_void_p,ct.c_long)
    def cb(h,l):
        v=ct.c_ulong()
        u.GetWindowThreadProcessId(ct.c_void_p(h),ct.byref(v))
        if v.value==pid and u.IsWindowVisible(ct.c_void_p(h)):
            title=ct.create_unicode_buffer(200);u.GetWindowTextW(ct.c_void_p(h),title,200)
            titles.append(title.value)
        return True
    u.EnumWindows(cb,0)
    return titles
def jsx(tool,src,marker,after_effects=False):
    if any((p.info['name'] or '').lower()==tool.name.lower() for p in psutil.process_iter(['name'])):
        sys.exit('Existing Adobe session. Leave it alone.')
    if Path(marker).exists() or Path('error.txt').exists():sys.exit('Make a fresh job')
    cmd=[str(tool)]+(['-noui','-r'] if after_effects else [])+[str(root/src)]
    if not after_effects:Path('owned.lock').touch(exist_ok=False)
    start=time.monotonic()
    r=dict(command=cmd,peakMiB=0)
    with open(src+'.log','wb') as out:
        app=sp.Popen(cmd,stdout=out,stderr=sp.STDOUT,stdin=sp.DEVNULL,creationflags=sp.CREATE_NO_WINDOW)
        while app.poll() is None:
            v=sp.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],creationflags=sp.CREATE_NO_WINDOW)
            r['peakMiB']=max(int(v.splitlines()[0]),r['peakMiB'])
            if not after_effects and Path(marker).is_file():
                try:app.wait(timeout=10)
                except sp.TimeoutExpired:r['attention']='host still open after JSX'
                break
            if any(re.search(r'license|sign in|log in|激活|授权|登录|许可',s,re.I) for s in window_titles(app.pid)):
                r['attention']='account or license dialog';break
            if time.monotonic()-start>70 or Path('error.txt').exists() or Path('apierror.txt').exists():
                r['attention']='timeout or script error';break
            time.sleep(.35)
        r.update(seconds=round(time.monotonic()-start,3),host_exit=app.poll(),marker=Path(marker).is_file())
    if not after_effects:Path('owned.lock').unlink(missing_ok=True)
    Path(src+'.json').write_text(json.dumps(r,ensure_ascii=False,indent=2),encoding='utf8')
    if 'attention' in r or not r['marker'] or r['host_exit'] not in (None,0):sys.exit('Inspect '+src+'.json. Do not close a shared host.')
def main():
    Path('keys').mkdir(exist_ok=True)
    if sys.argv[1]=='ae':
        ae=Path(os.environ['VIDEO_SHOT_AFTERFX'])
        jsx(ae,'title.jsx','ready.txt',after_effects=True)
        jsx(ae,'info.jsx','templates.txt',after_effects=True)
        sp.run([sys.executable,'-B','render.py','keys'],check=True)
    elif sys.argv[1]=='ps':
        jsx(Path(os.environ['VIDEO_SHOT_PHOTOSHOP']),'layer.jsx','ready.txt')
        if len(Image.open('layers.psd').layers)<2:sys.exit('missing layers')
        for i in range(5):
            im=Image.open(f'keys/k{i}.png')
            if im.mode!='RGBA' or im.getextrema()[-1]!=(0,255):sys.exit('alpha missing')
    else:sys.exit('ae or ps')
if __name__=='__main__':main()
