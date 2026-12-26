export const MAX_BYTES=30*1024*1024, MAX_PIXELS=30_000_000, MAX_FILES=10, MAX_ROIS=5, MAX_ENCODINGS=24, MAX_OCR=6, MAX_RETAINED=128*1024*1024;
export type Mime='image/jpeg'|'image/png';
export type Rules={maxBytes:number,mime:'any'|Mime,minW:number,minH:number,maxW:number,maxH:number,whiteBackground:boolean,reuseOriginal:boolean};
export const defaults:Rules={maxBytes:200000,mime:'image/jpeg',minW:1,minH:1,maxW:10000,maxH:10000,whiteBackground:false,reuseOriginal:false};
export type Region={id:string,x:number,y:number,w:number,h:number,expected:string,confirmed:boolean,lang:'eng'|'chi_sim+eng',mode:'strict'|'text'};
export type Header={mime:Mime,width:number,height:number,orientation:number,alpha:boolean};
export type OcrResult={text:string,confidence:number|null,status:'EXACT'|'DIFF'|'UNKNOWN',reason:string};
export type Candidate={id:string,blob:Blob,hash:string,width:number,height:number,mime:Mime,quality:number,sourceHash:string,revision:number,runId:number,results:OcrResult[],hard:boolean,reused:boolean};
export const THRESHOLD=65;
const fail=(s:string):never=>{throw Error(s)};
export async function sha(blob:Blob){return [...new Uint8Array(await crypto.subtle.digest('SHA-256',await blob.arrayBuffer()))].map(x=>x.toString(16).padStart(2,'0')).join('')}
export function readHeader(a:Uint8Array):Header{
 const d=new DataView(a.buffer,a.byteOffset,a.byteLength);
 let width=0,height=0,orientation=1,alpha=false,mime:Mime;
 if(a.length>=33&&a.slice(0,8).every((v,i)=>v===[137,80,78,71,13,10,26,10][i])){
  mime='image/png'; if(String.fromCharCode(...a.slice(12,16))!=='IHDR'||d.getUint32(8)!==13)fail('E_BAD_FORMAT');
  width=d.getUint32(16);height=d.getUint32(20);alpha=[4,6].includes(a[25]);
  let end=false;for(let p=8;p+12<=a.length;){const n=d.getUint32(p),type=String.fromCharCode(...a.slice(p+4,p+8));if(n>a.length-p-12)fail('E_DECODE');if(type==='acTL'||type==='fcTL'||type==='fdAT')fail('E_UNSUPPORTED_FORMAT');if(type==='tRNS')alpha=true;if(type==='IEND'){end=true;break}p+=n+12}if(!end)fail('E_DECODE');
 }else if(a.length>4&&a[0]===255&&a[1]===216){
  mime='image/jpeg';
  for(let p=2;p+3<a.length;){if(a[p++]!==255)fail('E_DECODE');while(a[p]===255)p++;const m=a[p++];if(m===0xda||m===0xd9)break;if(m===1||(m>=0xd0&&m<=0xd7))continue;if(p+2>a.length)fail('E_DECODE');const l=d.getUint16(p);if(l<2||p+l>a.length)fail('E_DECODE');
   if([0xc0,0xc1,0xc2,0xc3,0xc5,0xc6,0xc7,0xc9,0xca,0xcb,0xcd,0xce,0xcf].includes(m)&&l>=7){height=d.getUint16(p+3);width=d.getUint16(p+5)}
   if(m===0xe1&&l>14&&String.fromCharCode(...a.slice(p+2,p+8))==='Exif\0\0'){try{const t=p+8,le=d.getUint16(t)===0x4949;if((le||d.getUint16(t)===0x4d4d)&&d.getUint16(t+2,le)===42){const q=t+d.getUint32(t+4,le),n=d.getUint16(q,le);for(let k=0;k<n&&q+2+k*12+12<=p+l;k++){const i=q+2+k*12;if(d.getUint16(i,le)===274){const o=d.getUint16(i+8,le);if(o>=1&&o<=8)orientation=o}}}}catch{/* malformed metadata treated as ordinary decode */}}
   p+=l;
  }
 }else return fail('E_BAD_FORMAT');
 if(!width||!height||width*height>MAX_PIXELS)fail('E_LIMIT');
 return {mime,width,height,orientation,alpha}
}
export function validateRules(r:Rules){if(![r.maxBytes,r.minW,r.minH,r.maxW,r.maxH].every(v=>Number.isSafeInteger(v)&&v>0)||r.minW>r.maxW||r.minH>r.maxH||r.maxBytes>MAX_BYTES)fail('E_RULE_CONFLICT')}
export function validRegion(r:Region){return [r.x,r.y,r.w,r.h].every(Number.isFinite)&&r.x>=0&&r.y>=0&&r.w>0&&r.h>0&&r.x+r.w<=1.0000001&&r.y+r.h<=1.0000001}
export function rectangle(r:Region,w:number,h:number){if(!validRegion(r))return fail('E_ROI');const left=Math.floor(r.x*w),top=Math.floor(r.y*h);return {left,top,width:Math.min(w,Math.ceil((r.x+r.w)*w))-left,height:Math.min(h,Math.ceil((r.y+r.h)*h))-top}}
export function normalize(s:string,mode:Region['mode']){const a=s.replace(/\r\n/g,'\n').replace(/\n+$/,'');return mode==='text'?a.replace(/\n/g,' '):a}
export function judge(r:Region,text:string,conf:number|null):OcrResult{const exact=normalize(text,r.mode)===normalize(r.expected,r.mode);return {text,confidence:conf,status:!r.confirmed||!text.trim()||conf===null||!Number.isFinite(conf)||conf<THRESHOLD?'UNKNOWN':exact?'EXACT':'DIFF',reason:conf===null||conf<THRESHOLD?'confidence':!text.trim()?'empty':exact?'match':'mismatch'}}
export function hardCheck(h:Header,bytes:number,r:Rules,sourceW:number,sourceH:number){validateRules(r);return h.orientation===1&&bytes<=r.maxBytes&&(r.mime==='any'||h.mime===r.mime)&&h.width>=r.minW&&h.width<=r.maxW&&h.height>=r.minH&&h.height<=r.maxH&&Math.abs(h.width/sourceW-h.height/sourceH)<=Math.max(1/sourceW,1/sourceH)+1e-8}
export function canExport(c:Candidate|undefined,revision:number,sourceHash:string,runId:number,regions:Region[],checks:boolean[],whole:boolean){return !!c&&c.revision===revision&&c.runId===runId&&c.sourceHash===sourceHash&&c.hard&&regions.length>0&&regions.every(r=>r.confirmed)&&c.results.length===regions.length&&c.results.every(r=>r.status==='EXACT')&&checks.length===regions.length&&checks.every(Boolean)&&whole}
export function grid(w:number,h:number,r:Rules,mime:Mime){validateRules(r);const smax=Math.min(1,r.maxW/w,r.maxH/h),smin=Math.max(r.minW/w,r.minH/h);if(smin>smax)return [];const scales=[smax,smax*.85,smax*.7,smax*.55,smax*.4,smin].filter(s=>s>=smin);const items=[] as {w:number,h:number,q:number}[];for(const s of [...new Set(scales)])for(const q of mime==='image/png'?[1]:[.95,.8,.6,.4]){const a={w:Math.max(1,Math.round(w*s)),h:Math.max(1,Math.round(h*s)),q};if(!items.some(x=>x.w===a.w&&x.h===a.h&&x.q===a.q))items.push(a)}return items.slice(0,MAX_ENCODINGS)}
export function safeName(s:string){return s.split(/[\\/]/).pop()!.replace(/[<>:"|?*\x00-\x1f]/g,'_').replace(/\.[^.]*$/,'').replace(/[. ]+$/,'').replace(/^(con|prn|aux|nul|com[1-9]|lpt[1-9])$/i,'_$1').slice(0,90)||'document'}
