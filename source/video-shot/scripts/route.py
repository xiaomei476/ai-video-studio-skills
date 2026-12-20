"""Windows shot driver. Run from a project's work/<run> directory, never from the skill."""
import argparse, hashlib, json, os, shutil, subprocess as sp, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
WORK=Path.cwd().resolve()
if sys.argv[1:2] == ['auto']:
    from studio import main as studio_main
    raise SystemExit(studio_main(sys.argv[2:]))
ap=argparse.ArgumentParser(description=__doc__, epilog='Use auto doctor, auto plan or auto run for task routing.')
ap.add_argument('engine',choices=['blender','motion','hyperframes','comfy','edit','ae','ps','manim','board','drama'])
ap.add_argument('action',choices=['init','plan','keys','render','check','sound'])
ap.add_argument('folder',type=Path)
ap.add_argument('--approved',action='store_true')
ap.add_argument('--device',choices=['OPTIX','CPU','CUDA'],default='OPTIX')
ap.add_argument('--model',choices=['h3','moss','canny','wan'])
ap.add_argument('--seed',type=int)
ap.add_argument('--text')
ap.add_argument('--input',type=Path)
ap.add_argument('--drafts',action='store_true')
a=ap.parse_args()
engine=a.engine; action=a.action
d=(WORK/a.folder).resolve()
if (not d.is_relative_to(WORK) or d==WORK or d.is_relative_to(ROOT)
    or a.folder.is_absolute() or '..' in a.folder.parts or 'work' not in [p.lower() for p in WORK.parts]):
    ap.error('Use a project work directory and relative job subfolder')
if action=='init':
    if engine=='comfy':ap.error('use plan or render with a fresh subfolder')
    if d.exists():ap.error('refusing to replace an existing folder')
    if engine=='hyperframes':
        gsap = Path(os.environ['VIDEO_SHOT_HYPERFRAMES']) / 'node_modules/hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js'
        if not gsap.is_file():
            ap.error('Set VIDEO_SHOT_HYPERFRAMES to the runtime containing the expected GSAP file')
    shutil.copytree(ROOT/'assets'/engine,d)
    if engine=='hyperframes':shutil.copyfile(gsap,d/'site/gsap.min.js')
    if engine=='ps' and a.input:(d/'plate.txt').write_text(str(a.input.resolve(strict=True)),encoding='utf8')
    print('Editable template:',d);sys.exit(0)
py=[sys.executable,'-B']
def execute(args,folder=d):
    print(sp.list2cmdline(list(map(str,args))),flush=True)
    env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
    if engine!='comfy' or action=='keys' or action=='check':
        tmp=folder/'tmp'
        tmp.mkdir(exist_ok=True)
        env.update(TEMP=str(tmp),TMP=str(tmp))
    rc=sp.run(args,cwd=folder,env=env).returncode
    if rc:sys.exit(rc)
if engine=='comfy':
    if action in ('keys','check'):
        if a.model!='wan' or not (d/'receipt.json').is_file():ap.error('completed Wan folder required')
        if action=='check' and not a.approved:ap.error('review Wan keys before encoding')
        execute(py+[ROOT/'scripts/sequence.py']+(['keys'] if action=='keys' else ['encode','--approved']))
        sys.exit(0)
    if not a.model or not a.text or a.seed is None or action not in ('plan','render'):
        ap.error('use --model --text --seed with plan or render')
    args=py+[ROOT/'scripts/shot.py',a.model,a.folder,'--seed',str(a.seed),'--text',a.text]
    if a.input:args+=['--input',a.input.resolve(strict=True)]
    if action=='plan':args+=['--plan']
    elif not a.drafts and not a.approved:ap.error('review drafts or reference first')
    if a.drafts:args+=['--drafts']
    execute(args,WORK);sys.exit(0)
if not d.is_dir():ap.error('init first')
if engine=='drama':
    if action not in ('check','sound'):ap.error('drama supports init, check and sound')
    args=py+[ROOT/'scripts/check_drama.py',d/'timeline.json']
    if action=='sound':args+=['--listen']
    if a.input:args+=['--video',a.input.resolve()]
    execute(args)
    sys.exit(0)
jobs={
  'manim':dict(plan=['run.py','keys','--plan'],keys=['run.py','keys'],render=['run.py','render','--approved'],check=['run.py','check']),
  'board':dict(plan=['run.py','plan','--device',a.device],keys=['run.py','keys','--device',a.device],render=['run.py','render','--device',a.device,'--approved'],check=['run.py','check']),
  'ae':dict(keys=[ROOT/'scripts/adobe.py','ae'],render=['render.py','render','--approved']),
  'ps':dict(keys=[ROOT/'scripts/adobe.py','ps'],render=['insert.py','--approved']),
  'motion':dict(keys=['run.py','keys'],render=['run.py','encode'],check=['run.py','check']),
  'hyperframes':dict(keys=['verify.py','lint','inspect','keys'],render=['verify.py','render'],check=['verify.py','verify']),
  'blender':dict(keys=['run.py','keys','--device',a.device],render=['run.py','full','--approved','--device',a.device],check=['run.py','check']),
  'edit':dict(keys=['cut.py','keys'],sound=['cut.py','sound'],render=['cut.py','render','--approved'],check=['cut.py','verify'])
}
if action not in jobs[engine]:ap.error('unsupported action')
def key_state():
    files=list((d/'keys').rglob('*.png'))
    if len(files)<3:ap.error('need at least 3 review images')
    files.extend(f for f in d.rglob('*') if f.is_file() and (f.parent==d and f.suffix in ('.py','.mjs','.ass','.json') and (f.name=='cut.json' or f.suffix!='.json') or f.parent==d/'site'))
    if engine=='edit':
        files.extend((d/x).resolve(strict=True) for x in json.loads((d/'cut.json').read_text(encoding='utf8'))['sources'].values())
        files.append(d/'sound.wav')
    if engine=='ae':files.extend([d/'load.aep',d/'info.jsx',d/'title.jsx',d/'templates.txt'])
    if engine=='board':files.extend([d/'layout.svg',d/'traces.svg'])
    if engine=='ps':
        files.extend([d/'layers.psd',d/'layer.jsx'])
        if (d/'plate.txt').exists():files.extend([d/'plate.txt',Path((d/'plate.txt').read_text(encoding='utf8'))])
    def sha(f):
        with f.open('rb') as handle:return hashlib.file_digest(handle,'sha256').hexdigest()
    return {os.path.relpath(f,d):sha(f) for f in sorted(files)}
state=d/'preview.sha256'
if action=='render':
    if not a.approved or not state.exists() or json.loads(state.read_text())!=key_state():
        ap.error('preview changed or absent, inspect fresh keys before --approved')
    if any((d/name).exists() for name in ('clip.mp4','insert.mp4','picture.mp4','hero.png','board.blend')):ap.error('create a new version')
    if engine=='ps' and not (d/'plate.txt').exists():ap.error('Use the PSD and PNGs directly, or pass --input at init to overlay on a 3s plate.')
    if engine=='hyperframes' and not (d/'review.md').is_file():ap.error('record visual findings in review.md')
if engine in ('blender','board') and action in ('keys','render') and a.device!='CPU':
    sys.path.insert(0,str(Path(os.environ['VIDEO_SHOT_WORKFLOW_ROOT']) / 'source'))
    import cherry_comic_mcp as guard
    with guard.gpu_slot('shot-blender') as acquired:
        if not acquired:sys.exit('GPU busy')
        execute(py+jobs[engine][action])
else:execute(py+jobs[engine][action])
if action=='keys':state.write_text(json.dumps(key_state(),indent=2))
