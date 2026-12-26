import hashlib
import os
import stat
from pathlib import Path
from .manifest import Error, relative, clean

MIB=1024*1024
LIMITS={"image":8*MIB,"video":40*MIB,"log":256*1024}
TOTAL=128*MIB

def path_at(root,name):
    root=Path(root).resolve()
    p=root
    for part in relative(name).parts:
        p=p/part
        if p.is_symlink() or (hasattr(p,"is_junction") and p.is_junction()):
            raise Error("symbolic link not allowed")
    try:
        p.resolve().relative_to(root)
    except (OSError,ValueError,RuntimeError) as exc:
        raise Error("path outside evidence root") from exc
    return p

def media_type(kind,name,data):
    ext=Path(name).suffix.lower()
    if kind=="log" and ext in (".txt",".log"):
        try:
            t=data.decode("utf-8")
        except UnicodeError as exc:
            raise Error("log must be UTF-8") from exc
        if "\x00" not in t:
            return ".txt"
    if kind=="image":
        if ext==".png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
            return ".png"
        if ext in (".jpg",".jpeg") and data.startswith(b"\xff\xd8\xff"):
            return ".jpg"
        if ext==".webp" and data[:4]==b"RIFF" and data[8:12]==b"WEBP":
            return ".webp"
    if kind=="video":
        if ext==".mp4" and data[4:8]==b"ftyp":
            return ".mp4"
        if ext==".webm" and data.startswith(b"\x1a\x45\xdf\xa3") and b"webm" in data[:128]:
            return ".webm"
    raise Error("unsupported file type or signature")

def load(root,x):
    p=path_at(root,x["file"])
    meta=p.stat()
    if not stat.S_ISREG(meta.st_mode) or meta.st_size>LIMITS[x["kind"]]:
        raise Error("not a regular file or size exceeds limit")
    flags=os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)|getattr(os,"O_BINARY",0)|getattr(os,"O_NONBLOCK",0)
    with os.fdopen(os.open(p,flags),"rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise Error("not a regular file")
        data=stream.read(LIMITS[x["kind"]]+1)
    if len(data)>LIMITS[x["kind"]]:
        raise Error("file exceeds limit")
    return media_type(x["kind"],p.name,data),data

def digest(data):
    return hashlib.sha256(data).hexdigest()

def seal(d,root):
    d=clean(d); total=0
    for x in d["evidence"]:
        try:
            _,data=load(root,x)
            total+=len(data)
            if total>TOTAL:
                raise Error("evidence total exceeds 128 MiB")
            x["sha256"]=digest(data)
        except (Error,OSError) as exc:
            raise Error(x["id"]+": "+str(exc)) from exc
    return d

def review(d,root,sink=None):
    d=clean(d)
    results={};total=0
    for x in d["evidence"]:
        issues=[]
        if x["declared_commit"]!=d["target_commit"]:
            issues.append("version")
        if not x["sha256"]:
            issues.append("unsealed")
        filename=None
        try:
            ext,data=load(root,x)
            total+=len(data)
            if total>TOTAL:
                issues.append("limit")
            if x["sha256"] and digest(data)!=x["sha256"]:
                issues.append("changed")
            if not issues:
                filename=f"media/{x['id']}{ext}"
        except FileNotFoundError:
            issues.append("missing")
        except (Error,OSError):
            issues.append("invalid")
        if filename and sink:
            sink(filename,data)
        results[x["id"]]={k:v for k,v in x.items() if k!="file"}|dict(issues=issues,path=filename)
    for c in d["checks"]:
        c["result"]=c["declared_result"]
        if c["result"]=="pass" and (not c["evidence_ids"] or any(results[i]["issues"] for i in c["evidence_ids"])):
            c["result"]="unverified"
    d["evidence"]=list(results.values())
    return d,any(x["issues"] for x in results.values()) or any(c["result"]=="fail" or c["result"]!=c["declared_result"] for c in d["checks"])
