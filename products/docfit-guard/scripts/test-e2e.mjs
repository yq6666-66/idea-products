import {spawn} from 'node:child_process';import {once} from 'node:events';import {setTimeout} from 'node:timers/promises';
import fs from 'node:fs';import sparticuz from '@sparticuz/chromium';
const CHROMIUM_PATH=process.env.CHROMIUM_PATH||(process.platform==='linux'?await sparticuz.executablePath():undefined);
if(!CHROMIUM_PATH||!fs.existsSync(CHROMIUM_PATH))throw Error('Set CHROMIUM_PATH to available Chromium executable');
const env={...process.env,PORT:'4174',CHROMIUM_PATH};
const server=spawn(process.execPath,['scripts/serve.mjs'],{env,stdio:'inherit'});
try{let ok=false;for(let i=0;i<50;i++){if(server.exitCode!==null)throw Error('Server failed');try{ok=(await fetch('http://127.0.0.1:4174/')).ok}catch{}if(ok)break;await setTimeout(100)}if(!ok)throw Error('Server startup timeout');
for(const t of ['m0','negative','export-race','batch','zh-debug']){const child=spawn(process.execPath,['tests/'+t+'.mjs'],{env,stdio:'inherit'});const [code]=await once(child,'exit');if(code!==0)throw Error(t+' exited '+code)}}finally{server.kill()}
