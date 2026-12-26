"use strict";
const words = {
 title:["演示验收卡","Demo Proof"],strap:["证据登记、离线交付、两版复查","Register evidence · hand off offline · compare versions"],
 s0:["1 版本","1 Version"],s1:["2 验收与证据","2 Checks & evidence"],s2:["3 预览导出","3 Preview & export"],s3:["两版对照","Compare versions"],
 save:["保存草稿","Save draft"], dirty:["有未保存的修改","Unsaved changes"], ready:["可以开始。","Ready."],saved:["草稿已保存。","Draft saved."], err:["未完成：","Not completed: "],
 project_id:["项目编号","Project ID"], name:["项目名称","Project name"], target_commit:["目标完整 Git 提交号","Full target Git commit"],environment:["环境","Environment"],key_help:["项目编号用于认出同一个项目，版本变了也保持不变。","Keep the project ID stable across versions."],
 id:["编号","ID"],kind:["证据类型","Evidence type"],image:["截图","Image"],video:["视频","Video"],log:["日志","Log"],file:["选择本地文件","Choose local file"],caption:["说明","Caption"],declared_commit:["证据所属提交","Declared evidence commit"],
 media_help:["本地选文件：PNG/JPEG/WebP、MP4/WebM，或 UTF-8 文本。每张图 ≤ 8 MiB，视频 ≤ 40 MiB，日志 ≤ 256 KiB。","Choose local PNG/JPEG/WebP, MP4/WebM, or UTF-8 text. Limits: 8 MiB per image, 40 MiB per video, 256 KiB per log."],
 evidence:["证据","Evidence"], new_evidence:["新增证据","Add evidence"], check:["验收项","Check"],new_check:["新增验收项","Add check"],up:["上移","Move up"],down:["下移","Move down"],remove:["移除条目","Remove item"],
 title_field:["标题","Title"], method:["方法","Method"],manual:["人工","Manual"],automated:["自动","Automated"],expected:["预期","Expected"],observed:["实际","Observed"],declared_result:["作者结果","Author's result"],pass:["通过","Passed"],fail:["失败","Failed"],unverified:["未验证","Unverified"], links:["关联证据","Linked evidence"],
 uploaded:["文件已选中。请有意登记后再算有效。","File added. Register it explicitly before it can count as verified evidence."],registered:["已登记文件指纹，并保存草稿。","File digests registered and draft saved."], not_registered:["尚未登记或文件未选","Not registered or no file selected"], hash:["已登记文件指纹：","Registered digest: "],
 seal_help:["只有「登记当前证据」会记录或更新指纹。预览和导出不会重新登记；异常证据不会配进报告。","Only Register current evidence can write digests. Preview and export never renew them; evidence with issues is excluded."],
 seal:["登记当前证据","Register current evidence"],preview:["预览","Preview"],export:["导出 ZIP","Export ZIP"],download:["下载报告 ZIP","Download report ZIP"],
 exported:["报告已导出。","Report exported."],exported_with:["报告已导出，保留失败或证据异常。","Report exported with failures or evidence issues."],previewed:["预览已更新。","Preview updated."],
 old:["旧版 report.json","Older report.json"],new:["新版 report.json","Newer report.json"],compare_help:["选择同一项目两份报告的 report.json，不会修改原报告。","Select two report.json files for the same project; neither original is changed."], compared:["已生成对照预览。","Comparison preview ready."], select_both:["请选两份不超过 1 MiB 的报告。","Select two reports of at most 1 MiB each."],
 limit:["这个文件超过大小限制。","This file exceeds the size limit."], busy:["处理中…","Working…"],
};
const $=id=>document.getElementById(id), token=document.querySelector('meta[name="demo-session"]').content;
let english=document.documentElement.lang==="en", state, step=0, busy=false, dirty=false, last="";
const t=k=>(words[k]||[k,k])[Number(english)];
const query=()=>english?"?lang=en":"?lang=zh";
const lang=()=>english?"en":"zh-CN";
function say(k,error=""){last=k; $("notice").textContent=t(k)+error;$("notice").classList.toggle("err",!!error);}
function modified(){dirty=true; $("dirty").textContent=t("dirty"); $("download").hidden=true; $("preview-frame").hidden=true;}
function btn(label,run){const b=document.createElement("button");b.type="button";b.textContent=t(label);b.onclick=run;return b;}
function field(model,key,label,choices=null,area=false,after=null){
 const box=document.createElement("label"), caption=document.createElement("span");caption.textContent=t(label);box.append(caption);
 const input=document.createElement(choices?"select":area?"textarea":"input");
 if (choices) for(const v of choices){const o=document.createElement("option");o.value=v;o.textContent=t(v);input.append(o);}
 input.value=model[key]??"";
 input.oninput=()=>{const previous=model[key];model[key]=input.value;modified();if(after)after(previous);};
 box.append(input);return box;
}
function el(tag,cls){const x=document.createElement(tag);if(cls)x.className=cls;return x;}
function render(){
 document.documentElement.lang=lang();
 $("language").textContent=english?"中文":"English";$("language").lang=english?"zh-CN":"en";
 document.querySelectorAll("[data-t]").forEach(n=>n.textContent=t(n.dataset.t));
 document.querySelectorAll("[data-step]").forEach(n=>Number(n.dataset.step)===step?n.setAttribute("aria-current","step"):n.removeAttribute("aria-current"));
 document.querySelectorAll("[data-pane]").forEach(n=>n.hidden=Number(n.dataset.pane)!==step);
 $("dirty").textContent=dirty?t("dirty"):"";
 if(!state)return;
 $("project-fields").replaceChildren(...["project_id","name","target_commit","environment"].map(k=>field(state,k,k)));
 const ebox=$("evidence");ebox.replaceChildren();
 state.evidence.forEach((e,i)=>{
   const card=el("article"), title=el("h3");title.textContent=t("evidence")+" "+(i+1);card.append(title);
   const row=el("div","row");
   row.append(field(e,"id","id",null,false,(old)=>{if(old!==e.id)for(const c of state.checks)c.evidence_ids=c.evidence_ids.map(id=>id===old?e.id:id);drawLinks();}),
              field(e,"kind","kind",["image","video","log"],false,()=>{e.sha256="";}),
              field(e,"caption","caption",null,false,()=>drawLinks()),field(e,"declared_commit","declared_commit"));
   const lab=el("label");lab.textContent=t("file");const input=el("input");input.type="file";
   input.accept=".png,.jpg,.jpeg,.webp,.mp4,.webm,.txt,.log";
   input.onchange=()=>invoke(async()=>{
     const f=input.files[0];if(!f)return;
     const limits={image:8*1024*1024,video:40*1024*1024,log:256*1024};
     if(f.size>limits[e.kind])throw Error(t("limit"));
     const content=await new Promise((resolve,reject)=>{const rd=new FileReader();rd.onload=()=>resolve(rd.result.split(",",2)[1]);rd.onerror=reject;rd.readAsDataURL(f);});
     const result=await api("/api/media",{name:f.name,kind:e.kind,content});
     e.file=result.file;e.sha256="";modified();render();say("uploaded");
   });
   lab.append(input);row.append(lab);card.append(row);
   const saved=el("p");saved.textContent=(e.sha256?t("hash")+e.sha256:t("not_registered"))+(e.file?" · "+e.file.split("/").at(-1):"");card.append(saved);
   card.append(btn("remove",()=>{state.evidence.splice(i,1);state.checks.forEach(c=>c.evidence_ids=c.evidence_ids.filter(id=>id!==e.id));modified();render();}));
   ebox.append(card);
 });
 drawLinks();
}
function drawLinks(){
 const cbox=$("checks");cbox.replaceChildren();
 state.checks.forEach((c,i)=>{
  const card=el("article"),title=el("h3");title.textContent=t("check")+" "+(i+1);card.append(title);
  const row=el("div","row");
  row.append(field(c,"id","id"),field(c,"title","title_field"),field(c,"method","method",["manual","automated"]),field(c,"declared_result","declared_result",["unverified","pass","fail"]),field(c,"expected","expected",null,true),field(c,"observed","observed",null,true));card.append(row);
  const fs=el("fieldset"),lg=el("legend");lg.textContent=t("links");fs.append(lg);
  state.evidence.forEach(e=>{
   const l=el("label"),x=el("input");x.type="checkbox";x.checked=c.evidence_ids.includes(e.id);
   x.onchange=()=>{c.evidence_ids=x.checked?[...new Set([...c.evidence_ids,e.id])]:c.evidence_ids.filter(v=>v!==e.id);modified();};
   l.append(x,document.createTextNode(e.caption||e.id));fs.append(l);
  });
  card.append(fs);
  const actions=el("div","actions");
  const move=target=>{[state.checks[i],state.checks[target]]=[state.checks[target],state.checks[i]];modified();drawLinks();};
  if(i>0)actions.append(btn("up",()=>move(i-1)));
  if(i+1<state.checks.length)actions.append(btn("down",()=>move(i+1)));
  actions.append(btn("remove",()=>{state.checks.splice(i,1);modified();drawLinks();}));card.append(actions);cbox.append(card);
 });
}
async function api(path,data,html=false){
 const headers={"X-Demo-Proof":token};
 if(data!==undefined)headers["Content-Type"]="application/json";
 const r=await fetch(path,{method:data===undefined?"GET":"POST",headers,body:data===undefined?undefined:JSON.stringify(data)});
 if(!r.ok)throw Error((await r.json()).error);
 return html?r.text():r.json();
}
async function invoke(f){if(busy)return;busy=true;say("busy");try{await f();}catch(e){say("err",e.message||String(e));}finally{busy=false;}}
function showFrame(id,doc){
 const dom=new DOMParser().parseFromString(doc,"text/html");
 const langlink=dom.querySelector('header a[lang]');
 if(langlink)langlink.remove();
 const frame=$(id);frame.srcdoc=dom.documentElement.outerHTML;frame.hidden=false;
}
async function doPreview(){showFrame("preview-frame",await api("/api/preview"+query(),state,true));say("previewed");}
async function doCompare(){
 const a=$("old").files[0],b=$("new").files[0];
 if(!a||!b||a.size>1048576||b.size>1048576)throw Error(t("select_both"));
 showFrame("comparison-frame",await api("/api/compare"+query(),{old:await a.text(),new:await b.text()},true));say("compared");
}
$("language").onclick=()=>{
 english=!english;render();say(dirty?"dirty":"ready");
 if(step===2&&!$("preview-frame").hidden)invoke(doPreview);
 if(step===3&&!$("comparison-frame").hidden)invoke(doCompare);
};
document.querySelectorAll("[data-step]").forEach(n=>n.onclick=()=>{step=Number(n.dataset.step);render();});
function unique(prefix,rows){let n=rows.length+1;while(rows.some(x=>x.id===prefix+n))n++;return prefix+n;}
$("new-evidence").onclick=()=>{state.evidence.push({id:unique("e",state.evidence),kind:"image",file:"",caption:"",declared_commit:state.target_commit,sha256:""});modified();render();};
$("new-check").onclick=()=>{state.checks.push({id:unique("check",state.checks),title:"",method:"manual",expected:"",observed:"",declared_result:"unverified",evidence_ids:[]});modified();drawLinks();};
$("save").onclick=()=>invoke(async()=>{state=await api("/api/save",state);dirty=false;render();say("saved");});
$("seal").onclick=()=>invoke(async()=>{state=await api("/api/seal",state);dirty=false;render();say("registered");});
$("preview").onclick=()=>invoke(doPreview);
$("export").onclick=()=>invoke(async()=>{const result=await api("/api/export",state),a=$("download");a.href=result.download;a.hidden=false;say(result.issues?"exported_with":"exported");});
$("compare").onclick=()=>invoke(doCompare);
window.addEventListener("beforeunload",e=>{if(dirty){e.preventDefault();e.returnValue="";}});
invoke(async()=>{state=await api("/api/draft");render();say("ready");});
