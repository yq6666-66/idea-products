from .manifest import Error, clean, require
from .report import esc, tr, shell, lang_link

def checked(r):
    require(isinstance(r,dict) and isinstance(r.get("evidence"),list) and isinstance(r.get("checks"),list),"invalid report")
    e=r["evidence"]
    require(all(isinstance(x,dict) for x in e+r["checks"]),"invalid report item")
    raw={**r,"evidence":[dict(x,file="placeholder.txt") for x in e]}
    d=clean(raw)
    for c,o in zip(d["checks"],r["checks"]):
        require(o.get("result") in ("pass","fail","unverified"),"invalid report result")
        c["result"]=o["result"]
    for x,o in zip(d["evidence"],e):
        require(isinstance(o.get("issues"),list) and all(k in ("version","unsealed","changed","missing","invalid","limit") for k in o["issues"]),"invalid report issues")
        x["issues"]=o["issues"]
    return d

def compare(old,new):
    old,new=checked(old),checked(new)
    require(old["project_id"]==new["project_id"],"reports belong to different projects")
    ac={x["id"]:x for x in old["checks"]}
    bc={x["id"]:x for x in new["checks"]}
    def signature(r):
        return {e["id"]:(e["sha256"],e["declared_commit"],tuple(e["issues"])) for e in r["evidence"]}
    aev,bev=signature(old),signature(new)
    rows=[]
    for k in dict.fromkeys([*ac,*bc]):
        a,b=ac.get(k),bc.get(k);changes=[]
        if a is None:changes.append("added")
        elif b is None:changes.append("removed")
        else:
            if a["result"]!=b["result"] or a["declared_result"]!=b["declared_result"]:changes.append("result")
            if {k:aev[k] for k in a["evidence_ids"]}!={k:bev[k] for k in b["evidence_ids"]}:changes.append("evidence")
            if any(a[f]!=b[f] for f in ("title","method","expected","observed")):changes.append("details")
        rows.append(dict(id=k,before=a,after=b,changes=changes))
    return rows

def page(old,new,rows,lang):
    t=lambda k:esc(tr(k,lang))
    labels={"evidence":"evidence_change"}
    groups={k:0 for k in ("added","removed","result","evidence_only")}
    entries=[]
    for x in rows:
        a,b=x["before"],x["after"]
        changes=x["changes"]
        for k in groups:
            if k in changes or k=="evidence_only" and changes==["evidence"]:groups[k]+=1
        before=f'{esc(a["title"])} · {t(a["result"])}' if a else t("none")
        after=f'{esc(b["title"])} · {t(b["result"])}' if b else t("none")
        summary=' · '.join(t(labels.get(k,k)) for k in changes) or t("unchanged")
        entries.append(f'<article><h3>{esc(x["id"])} · {summary}</h3><p>{t("before")}: {before}</p><p>{t("after")}: {after}</p></article>')
    stats=''.join(f'<div class="stat"><b>{n}</b>{t(k)}</div>' for k,n in groups.items())
    body=f'<header><div class="top"><div><small>{t("compare")}</small><h1>{esc(new["name"])}</h1></div>{lang_link(lang)}</div><p>{t("before")}: <code>{esc(old["target_commit"])}</code></p><p>{t("after")}: <code>{esc(new["target_commit"])}</code></p></header><section class="grid">{stats}</section>'+''.join(entries)
    return shell(tr("compare",lang),lang,body)

def compare_out(old,new,out):
    from pathlib import Path
    rows=compare(old,new)
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    for language,name in (("zh","index.html"),("en","index.en.html")):
        (out/name).write_text(page(old,new,rows,language),encoding="utf-8")
