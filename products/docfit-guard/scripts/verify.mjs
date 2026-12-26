import crypto from 'node:crypto';import fs from 'node:fs';import path from 'node:path';
const m=JSON.parse(fs.readFileSync(new URL('../build-manifest.json',import.meta.url)));
const root=new URL('../dist/',import.meta.url),hash=b=>crypto.createHash('sha256').update(b).digest('hex');
function entries(dir,p=''){return fs.readdirSync(dir,{withFileTypes:true}).flatMap(f=>f.isDirectory()?entries(new URL(f.name+'/',dir),p+f.name+'/'):[p+f.name])}
const actual=entries(root).sort();if(JSON.stringify(actual)!==JSON.stringify(Object.keys(m).sort()))throw Error('Unexpected/missing files in build');
for(const f of actual)if(hash(fs.readFileSync(new URL(f,root)))!==m[f])throw Error('Hash mismatch: '+f);
console.log('Verified actual dist files',actual.length)
