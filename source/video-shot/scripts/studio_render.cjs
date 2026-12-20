// Render a trusted, deterministic local Three.js scene. Only local assets are served.
const fs = require('node:fs');
const path = require('node:path');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const {chromium} = require(process.env.VIDEO_SHOT_PLAYWRIGHT || 'playwright');
const [html, out, fps, count, device, start="0"] = process.argv.slice(2);
const origin = 'http://studio.invalid', root = path.dirname(fs.realpathSync(html));
const lib = path.resolve(process.env.VIDEO_SHOT_THREE);
const types = {'.mjs':'text/javascript','.js':'text/javascript','.html':'text/html',
 '.png':'image/png','.jpg':'image/jpeg','.webp':'image/webp','.woff2':'font/woff2','.json':'application/json'};
function asset(url) {
  if (url.origin!==origin) throw Error('offline only');
  const key=decodeURIComponent(url.pathname).slice(1);
  if (key==='index.html') return fs.realpathSync(html);
  const module=key.startsWith('three/');
  const base=fs.realpathSync(module ? lib : root);
  const file=fs.realpathSync(path.resolve(base,module?key.slice(6):key));
  const rel=path.relative(base,file);
  if (path.isAbsolute(rel)||rel.startsWith('..')||!fs.statSync(file).isFile()) throw Error(key);
  return file;
}
async function render(){
  const browser=await chromium.launch({headless:true,executablePath:process.env.VIDEO_SHOT_CHROME,
    args:['--disable-background-networking','--no-first-run','--enable-webgl',
      ...(device==='cpu'?['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader']:['--use-gl=angle','--use-angle=d3d11'])]});
  let proc;
  try{
    const ctx=await browser.newContext({serviceWorkers:'block',acceptDownloads:false});
    let err;
    await ctx.route('**/*', async route=>{
      try {
        const file=asset(new URL(route.request().url()));
        await route.fulfill({path:file,contentType:types[path.extname(file)]||'application/octet-stream'});
      } catch (cause){
        const url=new URL(route.request().url());
        if(url.pathname!=='/favicon.ico'){
          err=new Error('Failed to load required scene asset '+url.pathname+': '+cause.message);
          console.error(err.message);
        }
        await route.abort();
      }
    });
    const page=await ctx.newPage();
    page.on('pageerror',e=>{err=e;console.error(e.message)});
    page.on('console',m=>{if(m.type()==='error')console.error(m.text())});
    await page.goto(origin+'/index.html',{waitUntil:'load'});
    if(err)throw err;
    await page.waitForFunction(()=>typeof window.renderFrame==='function',null,{timeout:10000});
    await page.evaluate(()=>document.fonts.ready.then(()=>true));
    proc=spawn(process.env.VIDEO_SHOT_FFMPEG||'ffmpeg',['-nostdin','-v','error','-n','-f','image2pipe',
      '-c:v','png','-framerate',fps,'-i','-','-an','-c:v','libx264','-preset','fast','-crf','16','-pix_fmt','yuv420p',
      '-movflags','+faststart',out],{stdio:['pipe','ignore','inherit'],windowsHide:true});
    const done=once(proc,'close');proc.stdin.on('error',e=>{err=e});
    for(let i=0;i<Number(count);i++){
      const result=await page.evaluate(async ([i,t,first])=>{
        await window.renderFrame(i,t);
        const c=document.querySelector('canvas');
        const gl=c && c.getContext('webgl2');
        if(!gl||gl.isContextLost()||c.width%2||c.height%2)throw Error('Expected even-size WebGL2 canvas');
        const ext=gl.getExtension('WEBGL_debug_renderer_info');
        return [c.toDataURL('image/png').split(',')[1],first&&ext?gl.getParameter(ext.UNMASKED_RENDERER_WEBGL):''];
      },[i+Number(start),(i+Number(start))/Number(fps),i===0]);
      if(err)throw err;
      if(!i)console.log(JSON.stringify({renderer:result[1],fps:+fps,frames:+count,startFrame:+start}));
      if(!proc.stdin.write(Buffer.from(result[0],'base64')))await once(proc.stdin,'drain');
      if((i+1)%Number(fps)===0||i+1===Number(count))
        console.log(JSON.stringify({encodedInput:i+1,frames:+count,lastFrame:i+Number(start)}));
    }
    proc.stdin.end();
    const [code]=await done;
    if(err)throw err;
    if(code!==0)throw Error('FFmpeg exit '+code);
  } finally {if(proc && proc.exitCode===null)proc.kill(); await browser.close();}
}
render().catch(e=>{console.error(e);process.exitCode=1});
