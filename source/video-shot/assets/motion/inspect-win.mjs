// Only supply the time-stamp font for this invocation. Avoid missing Windows Fontconfig.
import {syncBuiltinESMExports} from 'node:module';
import {pathToFileURL} from 'node:url';
import child from 'node:child_process';
const spawn=child.spawnSync;
child.spawnSync=(exe,argv,opt)=>{
 if(exe==='ffmpeg') argv=argv.map(arg=>arg.replace('drawtext=text=',"drawtext=fontfile='C\\:/Windows/Fonts/arial.ttf':text="));
 return spawn(exe,argv,opt)
};
syncBuiltinESMExports();
const scripts=process.env.MOTION_SCRIPTS;
await import(pathToFileURL(scripts+'/inspect.mjs').href);
