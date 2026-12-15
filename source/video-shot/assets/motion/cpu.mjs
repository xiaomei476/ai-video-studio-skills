// Process-local browser flags for the Motion Showreel renderer (no package edits).
import { pathToFileURL } from 'node:url';
import path from 'node:path';
const scripts = process.env.MOTION_SCRIPTS;
const entry = name => pathToFileURL(path.join(scripts, name)).href;
const {ARGS}=await import(entry('lib/browser.mjs'));
ARGS.splice(0, ARGS.length, ...ARGS.filter(flag=>!/^--(enable-gpu|ignore-gpu-blocklist|enable-unsafe-swiftshader|use-angle)/.test(flag)),
  '--disable-gpu','--disable-gpu-compositing','--disable-accelerated-2d-canvas','--disable-webgl');
console.log('CPU renderer', ARGS.join(' '));
await import(entry('render.mjs'));
