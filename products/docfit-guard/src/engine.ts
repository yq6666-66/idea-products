import {createWorker,PSM} from 'tesseract.js';
import type {Worker as OcrWorker} from 'tesseract.js';
import {sha,readHeader,rectangle,judge,grid,hardCheck,MAX_BYTES,MAX_OCR,MAX_ENCODINGS} from './domain';
import type {Header,Rules,Region,Candidate,Mime,OcrResult} from './domain';
export async function inspect(blob:Blob){if(!blob.size||blob.size>MAX_BYTES)throw Error('E_LIMIT');return readHeader(new Uint8Array(await blob.arrayBuffer()))}
export async function decode(blob:Blob,h:Header){const b=await createImageBitmap(blob,{imageOrientation:'from-image'});const swap=h.orientation>=5&&h.orientation<=8;if(b.width!==(swap?h.height:h.width)||b.height!==(swap?h.width:h.height)){b.close();throw Error('E_DECODE')}return b}
function canvas(w:number,h:number){const c=document.createElement('canvas');c.width=w;c.height=h;return c}
function blobOf(c:HTMLCanvasElement,mime:string,q:number){return new Promise<Blob>((res,rej)=>c.toBlob(b=>{c.width=c.height=1;b?res(b):rej(Error('E_ENCODE'))},mime,q))}
export class Ocr{
 private worker:OcrWorker|null=null;private raw:InstanceType<typeof globalThis.Worker>|null=null;private lang:string|null=null;private cancelled=false;
 private interrupt:((err:Error)=>void)|null=null;
 private async bounded<T>(work:()=>Promise<T>,timeout:number):Promise<T>{
   if(this.cancelled)throw Error('E_CANCELLED');let timer:ReturnType<typeof setTimeout>|undefined;
   const interruption=new Promise<never>((_,reject)=>{this.interrupt=reject;timer=setTimeout(()=>reject(Error('E_TIMEOUT')),timeout)});
   try{return await Promise.race([work(),interruption])}finally{clearTimeout(timer);this.interrupt=null}
 }
 async stop(){if(this.cancelled)return;this.cancelled=true;this.interrupt?.(Error('E_CANCELLED'));await this.close()}
 private async close(){const w=this.worker,raw=this.raw;this.worker=null;this.raw=null;this.lang=null;if(w)await w.terminate();else raw?.terminate()}
 async get(lang:Region["lang"]){
  if(this.cancelled)throw Error('E_CANCELLED');if(this.worker&&this.lang!==lang)await this.close();
  if(!this.worker){
   const url=new URL('ocr/',location.href).href;
   // The upstream createWorker synchronously allocates the native Worker before its
   // asynchronous model initialization. Capture only that creation, so failed or
   // cancelled initialization can terminate the otherwise inaccessible worker.
   const Native=globalThis.Worker;const self=this;
   const create=()=>{globalThis.Worker=new Proxy(Native,{construct(target,args){const raw=Reflect.construct(target,args);self.raw=raw;return raw}});try{return createWorker(lang==='eng'?['eng']:['chi_sim','eng'],1,{workerPath:url+'worker.min.js',corePath:url+'core/',langPath:url,cacheMethod:'none',workerBlobURL:false,errorHandler:()=>self.interrupt?.(Error('E_OCR_UNAVAILABLE'))})}finally{globalThis.Worker=Native}};
   try{const w=await this.bounded(create,15000);if(this.cancelled){await w.terminate();throw Error('E_CANCELLED')}this.worker=w;this.lang=lang}catch(e){await this.close();throw e}
  }return this.worker;
 }
 async read(img:ImageBitmap,r:Region):Promise<OcrResult>{let c:HTMLCanvasElement|null=null;try{const rr=rectangle(r,img.width,img.height);if(rr.width<8||rr.height<8)throw Error('E_ROI');const worker=await this.get(r.lang);c=canvas(rr.width,rr.height);c.getContext('2d')!.drawImage(img,rr.left,rr.top,rr.width,rr.height,0,0,rr.width,rr.height);
   await this.bounded(()=>worker.setParameters({tessedit_pageseg_mode:r.mode==='strict'?PSM.SINGLE_LINE:PSM.SINGLE_BLOCK,preserve_interword_spaces:'1'}),15000);
   const result=await this.bounded(()=>worker.recognize(c!,{}, {text:true,blocks:true,tsv:true}),45000);const words=result.data.blocks?.flatMap(b=>b.paragraphs.flatMap(p=>p.lines.flatMap(l=>l.words)))??[];const vals=words.filter(w=>w.text.trim()).map(w=>w.confidence);const conf=vals.length&&vals.every(Number.isFinite)?Math.min(...vals):null;return judge(r,result.data.text,conf)
  }catch(e){const reason=String(e).includes('E_TIMEOUT')?'E_TIMEOUT':String(e).includes('E_ROI')?'E_ROI':String(e).includes('E_CANCELLED')?'E_CANCELLED':'E_OCR_UNAVAILABLE';if(reason!=='E_ROI')await this.stop();return {text:'',confidence:null,status:'UNKNOWN',reason}}finally{if(c)c.width=c.height=1}
 }
}
export async function generate(source:Blob,info:Header,sourceHash:string,r:Rules,regions:Region[],rev:number,runId:number,ocr:Ocr,aborted:()=>boolean,progress:(s:string)=>void){
 const img=await decode(source,info),candidates:Candidate[]=[];let tried=0,hardPass=0,skipped=0;const seen=new Set<string>();const mime:Mime=r.mime==='any'?info.mime:r.mime;
 try{if(mime==='image/jpeg'&&info.alpha&&!r.whiteBackground)throw Error('E_ALPHA_POLICY');
 const add=async(blob:Blob,q:number,reused:boolean)=>{const h=await inspect(blob);if(h.mime!==mime||!hardCheck(h,blob.size,r,img.width,img.height))return;const hash=await sha(blob);if(seen.has(hash))return;seen.add(hash);hardPass++;candidates.push({id:hash.slice(0,12),blob,hash,width:h.width,height:h.height,mime:h.mime,quality:q,sourceHash,revision:rev,runId,results:[],hard:true,reused});candidates.sort((a,b)=>b.width*b.height-a.width*a.height||b.quality-a.quality||a.blob.size-b.blob.size);if(candidates.length>MAX_OCR)candidates.pop();};
 if(r.reuseOriginal&&info.orientation===1)await add(source,1,true);
 for(const p of grid(img.width,img.height,r,mime)){if(aborted())throw Error('E_CANCELLED');if(tried>=MAX_ENCODINGS)break;progress('ENC '+(++tried));const c=canvas(p.w,p.h),ctx=c.getContext('2d')!;if(mime==='image/jpeg'){ctx.fillStyle='white';ctx.fillRect(0,0,p.w,p.h)}ctx.drawImage(img,0,0,p.w,p.h);await add(await blobOf(c,mime,p.q),p.q,false);await new Promise(r=>setTimeout(r,0))}
 candidates.sort((a,b)=>b.width*b.height-a.width*a.height||b.quality-a.quality||a.blob.size-b.blob.size);skipped=Math.max(0,hardPass-candidates.length);
 }finally{img.close()}
 for(let i=0;i<candidates.length;i++){if(aborted())throw Error('E_CANCELLED');const c=candidates[i];progress('OCR '+(i+1)+'/'+candidates.length);const im=await decode(c.blob,await inspect(c.blob));try{for(const r of regions){if(aborted())throw Error('E_CANCELLED');c.results.push(await ocr.read(im,r))}}finally{im.close()}}
 return {candidates,tried,hardPass,skipped}
}
