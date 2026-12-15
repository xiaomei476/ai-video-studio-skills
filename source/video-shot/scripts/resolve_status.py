"""Host availability only. Never launches Resolve or changes projects or preferences."""
from pathlib import Path
import subprocess as sp, sys, os, json
D=Path(os.environ['VIDEO_SHOT_RESOLVE'])
def native():
    sys.path.insert(0,os.environ['VIDEO_SHOT_RESOLVE_MODULES'])
    os.environ['RESOLVE_SCRIPT_LIB']=str(D/'fusionscript.dll')
    os.add_dll_directory(str(D))
    import DaVinciResolveScript as api
    app=api.scriptapp('Resolve')
    pm=app.GetProjectManager() if app else None
    print(json.dumps(dict(python=sys.version.split()[0],loaded=True,host=bool(app),project_manager=bool(pm),
                    product=app.GetProductName() if app else None,version=app.GetVersionString() if app else None)))
def mcp():
    q=[('initialize',dict(protocolVersion='2025-06-18',capabilities={},clientInfo=dict(name='local-availability',version='1.0'))),
       ('notifications/initialized',{}),('tools/list',{}),('tools/call',dict(name='get_resolve_status',arguments={}))]
    data=''.join(json.dumps(dict(jsonrpc='2.0',method=m,params=p,**({} if i==2 else {'id':i})))+'\n' for i,(m,p) in enumerate(q,1))
    cp=sp.run([D/'ResolveMCP.exe'],input=data.encode(),capture_output=True,timeout=18,creationflags=sp.CREATE_NO_WINDOW)
    info={'exit':cp.returncode}
    for line in cp.stdout.splitlines():
        if not line.startswith(b'{'):continue
        o=json.loads(line)
        v=o.get('result',{})
        if o.get('id')==1:info['server']=v.get('serverInfo')
        if o.get('id')==3:info['tools']=[s['name'] for s in v.get('tools',[])]
        if o.get('id')==4:
            try: body=json.loads(v['content'][0]['text'])
            except Exception:body={}
            info.update(status={k:body.get(k) for k in ('running','version')},error=v.get('isError',False) or 'error' in o)
    print(json.dumps(info))
if __name__=='__main__':
    if sys.argv[1:]==['--native']:native()
    elif sys.argv[1:]==['--mcp']:mcp()
    else:raise SystemExit('Use ResolvePython --native or regular Python --mcp')
