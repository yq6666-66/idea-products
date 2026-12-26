import fs from 'node:fs';import crypto from 'node:crypto';import path from 'node:path';import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../',import.meta.url));const manifest=JSON.parse(fs.readFileSync(path.join(root,'build-manifest.json')));
const hash=b=>crypto.createHash('sha256').update(b).digest('hex');
for(const [name,expected] of Object.entries(manifest)){
 if(!name.startsWith('ocr/'))continue;
 const tail=name.slice(4);let source=path.join(root,'dist',name);
 if(!fs.existsSync(source)||hash(fs.readFileSync(source))!==expected){
  if(tail.startsWith('core/'))source=path.join(root,'node_modules','tesseract.js-core',tail.slice(5));
  else if(tail.endsWith('.traineddata.gz'))source=path.join(root,'node_modules','@tesseract.js-data',tail.split('.')[0],'4.0.0_best_int',tail);
  else source=path.join(root,'node_modules','tesseract.js','dist',tail);
 }
 const buf=fs.readFileSync(source);if(hash(buf)!==expected)throw Error('Pinned OCR asset mismatch: '+name);
 const dest=path.join(root,'public',name);fs.mkdirSync(path.dirname(dest),{recursive:true});fs.writeFileSync(dest,buf)
}
console.log('Prepared exact OCR assets from verified dist or fixed dependency packages')
