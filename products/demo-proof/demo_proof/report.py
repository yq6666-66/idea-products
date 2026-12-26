from html import escape
from collections import Counter

TEXT={
 "report":("演示验收卡","Demo Proof"),"compare":("两版对照","Version comparison"),
 "commit":("目标提交","Target commit"),"environment":("测试环境","Environment"),
 "pass":("通过","Passed"),"fail":("失败","Failed"),"unverified":("未验证","Unverified"),
 "author":("作者结果","Author result"),"method":("方法","Method"),"manual":("人工","Manual"),"automated":("自动","Automated"),
 "expected":("预期","Expected"),"observed":("实际","Observed"),"checks":("验收项","Checks"),
 "evidence":("证据","Evidence"),"review":("需复查的证据","Evidence to review"),
 "none":("无","None"),"no_evidence":("无关联证据","No linked evidence"),
 "version":("证据提交与目标提交不符","Evidence commit differs from target"),
 "unsealed":("未登记文件指纹","File digest not registered"),"changed":("文件与登记时不同","File changed since registration"),
 "missing":("文件缺失","File missing"),"invalid":("文件不可读、类型不符或超过限制","Unreadable, unsupported or oversized file"),
 "limit":("超过证据总大小限制","Evidence exceeds total size limit"),
 "notice":("结果由作者填写。文件摘要只核对登记和交付的一致性，不证明录制来源，也不代表工具执行过测试。","Results are author-entered. Checksums compare registered and delivered bytes; they do not prove capture origin or that this tool ran any tests."),
 "download":("打开本地证据","Open local evidence"),
 "added":("新增","Added"),"removed":("移除","Removed"),"result":("结果变化","Result changed"),
 "evidence_change":("证据变化","Evidence changed"),"evidence_only":("仅证据变化","Evidence only"),
 "details":("记录变化","Record changed"),"unchanged":("无变化","Unchanged"),"before":("之前","Before"),"after":("之后","After"),
}
CSS="""
:root{color-scheme:light;--ink:#152337;--muted:#42536a;--paper:#f0f4fa;--white:#fff;--line:#d8e0eb;--blue:#1551a0}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:16px/1.6 system-ui,sans-serif}main{max-width:66rem;margin:auto;padding:1.3rem}header,article,section.issue{background:var(--white);border:1px solid var(--line);border-radius:.9rem;padding:1.1rem;margin-bottom:1rem}
.top{display:flex;justify-content:space-between;gap:1rem;align-items:flex-start}h1,h2,h3,p{margin:.35em 0 .65em}h1{font-size:clamp(1.45rem,4vw,2.3rem)}a{color:var(--blue)}a:focus-visible,video:focus-visible{outline:3px solid #2448d8;outline-offset:3px}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.7rem;margin:1rem 0}.stat{display:block;border:1px solid var(--line);border-radius:.8rem;background:white;padding:.75rem;text-decoration:none}.stat b{display:block;font-size:1.5rem}.pass{color:#116044}.fail{color:#a02334}.unverified{color:#795400}.muted,small{color:var(--muted)}
code,pre{overflow-wrap:anywhere}pre{white-space:pre-wrap;background:#f3f6fa;padding:.75rem;max-height:18rem;overflow:auto}img,video{max-width:100%;max-height:29rem;border-radius:.4rem;display:block;margin:.5rem 0}li{margin:.22rem 0}hr{border:0;border-top:1px solid var(--line)}
@media(max-width:560px){main{padding:.65rem}.grid{grid-template-columns:1fr}.top{flex-wrap:wrap}}
"""
def esc(x):
    return escape(str(x),quote=True)

def tr(key,lang):
    return TEXT[key][lang=="en"]

def shell(title,lang,body,extra_css=""):
    return f'<!doctype html><html lang="{("en" if lang=="en" else "zh-CN")}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title><style>{CSS}{extra_css}</style><main>{body}</main></html>'

def lang_link(lang):
    if lang=="en":
        return '<a href="index.html" lang="zh-CN">中文</a>'
    return '<a href="index.en.html" lang="en">English</a>'

def render(d,lang,logs=None,media_prefix="",media_urls=None):
    t=lambda k:esc(tr(k,lang))
    logs=logs or {}
    counts=Counter(x["result"] for x in d["checks"])
    evid={x["id"]:x for x in d["evidence"]}
    head=f'<header><div class="top"><div><small>{t("report")}</small><h1>{esc(d["name"])}</h1></div>{lang_link(lang)}</div><p>{t("commit")}: <code>{esc(d["target_commit"])}</code></p><p>{t("environment")}: {esc(d["environment"]) or t("none")}</p></header>'
    stats='<nav class="grid" aria-label="'+t('checks')+'">'+''.join(f'<a class="stat {s}" href="#{s}"><b>{counts[s]}</b>{t(s)}</a>' for s in ("pass","fail","unverified"))+'</nav>'
    links=lambda ids:', '.join(f'<a href="#ev-{esc(i)}">{esc(evid[i]["caption"] or i)}</a>' for i in ids)
    alerts=''.join(f'<li>{links([i])}: {" · ".join(t(z) for z in e["issues"])}</li>' for i,e in evid.items() if e["issues"])
    warning=f'<section class="issue"><h2>{t("review")}</h2>'+ (f'<ul>{alerts}</ul>' if alerts else f'<p>{t("none")}</p>')+'</section>'
    sections=[]
    for s in ("pass","fail","unverified"):
        cards=[]
        for c in d["checks"]:
            if c["result"]!=s:continue
            cards.append(f'<article id="check-{esc(c["id"])}"><h3>{esc(c["title"])}</h3><small>{esc(c["id"])} · {t("author")}: {t(c["declared_result"])} · {t("method")}: {t(c["method"])}</small><p>{t("expected")}: {esc(c["expected"])}</p><p>{t("observed")}: {esc(c["observed"])}</p><p>{t("evidence")}: {links(c["evidence_ids"]) or t("no_evidence")}</p></article>')
        sections.append(f'<section id="{s}"><h2 class="{s}">{t(s)} ({counts[s]})</h2>'+(''.join(cards) or f'<p>{t("none")}</p>')+'</section>')
    gallery=[]
    for i,e in evid.items():
        title=esc(e["caption"] or i)
        item=f'<article id="ev-{esc(i)}"><h3>{title}</h3><p><code>{esc(e["declared_commit"])}</code></p>'
        if e["issues"]:
            item+=f'<p class="unverified">{" · ".join(t(z) for z in e["issues"])}</p>'
        elif e["path"]:
            src=esc((media_urls or {}).get(e["path"],media_prefix+e["path"]))
            if e["kind"]=="image":
                item+=f'<img src="{src}" alt="{title}">'
            elif e["kind"]=="video":
                item+=f'<video controls preload="metadata" aria-label="{title}" src="{src}"></video>'
            else:
                item+=f'<pre>{esc(logs.get(e["path"],""))}</pre>'
            item+=f'<a href="{src}">{t("download")}</a>'
        gallery.append(item+'</article>')
    return shell(d["name"],lang,head+stats+warning+''.join(sections)+f'<h2>{t("evidence")}</h2>'+''.join(gallery)+f'<footer class="muted">{t("notice")}</footer>')
