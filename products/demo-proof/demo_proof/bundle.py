import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from .manifest import Error, read, require
from .evidence import digest, path_at, review
from .report import render

def put_json(p,data):
    p.write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def files(root):
    return sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink())

def file_digest(p):
    import hashlib
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def build(data,root,out):
    out=Path(out)
    archive=out.with_name(out.name+".zip")
    require(out.name and not any(p.exists() or p.is_symlink() for p in (out,archive)),"output already exists")
    out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix=".demo-proof-",dir=out.parent) as temp:
        stage=Path(temp)/"card"; stage.mkdir()
        (stage/"media").mkdir()
        logs={}
        def sink(filename,content):
            (stage/filename).write_bytes(content)
            if filename.endswith(".txt"):
                logs[filename]=content.decode("utf-8")
        report,_=review(data,root,sink)
        for lang,n in [("zh","index.html"),("en","index.en.html")]:
            (stage/n).write_text(render(report,lang,logs),encoding="utf-8")
        put_json(stage/"report.json",report)
        (stage/"OPEN.txt").write_text("解压所有文件后打开 index.html。\nExtract all files, then open index.en.html.\n",encoding="utf-8")
        put_json(stage/"checksums.json",{"schema_version":1,"files":{p.relative_to(stage).as_posix():file_digest(p) for p in files(stage)}})
        packed=Path(temp)/"report.zip"
        with ZipFile(packed,"x",ZIP_DEFLATED) as z:
            for p in files(stage):
                z.write(p,p.relative_to(stage).as_posix())
        reserved=False
        completed=False
        try:
            with archive.open("xb") as f:
                reserved=True
                with packed.open("rb") as source:
                    shutil.copyfileobj(source,f)
            out.mkdir()
        except OSError:
            if reserved:
                archive.unlink()
            raise
        try:
            for p in stage.iterdir():
                shutil.move(str(p),out)
            completed=True
        finally:
            if not completed:
                shutil.rmtree(out)
                archive.unlink()
    return report,archive

def verify(root):
    import re,stat
    root=Path(root)
    index=read(path_at(root,"checksums.json"))
    require(isinstance(index,dict) and index.get("schema_version")==1 and isinstance(index.get("files"),dict),"invalid checksum index")
    m=index["files"]
    require({"index.html","index.en.html","report.json","OPEN.txt"}<=m.keys() and "checksums.json" not in m,"incomplete checksum index")
    changed=[]
    for n,x in m.items():
        p=path_at(root,n)
        require(isinstance(x,str) and re.fullmatch("[a-f0-9]{64}",x),"invalid checksum")
        if not p.is_file() or file_digest(p)!=x:
            changed.append(n)
    present=set()
    for p in root.rglob("*"):
        n=p.relative_to(root).as_posix()
        if p.is_symlink(): changed.append(n)
        elif p.is_file(): present.add(n)
    return sorted(set(changed)|(present-set(m)-{"checksums.json"}))

def has_issue(report):
    return any(e["issues"] for e in report["evidence"]) or any(c["result"]=="fail" or c["result"]!=c["declared_result"] for c in report["checks"])
