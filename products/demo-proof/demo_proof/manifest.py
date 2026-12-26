import json
import re
from pathlib import Path, PurePosixPath

class Error(ValueError):
    pass

LIMIT = 1024 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
COMMIT = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})\Z")

def require(ok, field):
    if not ok:
        raise Error(field)

def relative(value):
    require(isinstance(value,str) and 0 < len(value) <= 240, "invalid relative file")
    parts=value.split("/")
    require(all(p not in {"", ".", ".."} and not p.endswith((".", " ")) for p in parts)
            and not re.search(r'[\\:*?"<>|\x00-\x1f\x7f]',value)
            and all(p.split(".")[0].upper() not in {"CON","PRN","AUX","NUL",*(f"COM{i}" for i in range(1,10)),*(f"LPT{i}" for i in range(1,10))} for p in parts),
            "invalid relative file")
    return PurePosixPath(value)

def pairs(values):
    result={}
    for k,v in values:
        require(k not in result, "duplicate JSON key")
        result[k]=v
    return result

def read(source):
    if isinstance(source,(str,Path)):
        with Path(source).open("rb") as f:
            source=f.read(LIMIT+1)
    require(len(source)<=LIMIT,"JSON exceeds 1 MiB")
    try:
        return json.loads(source.decode("utf-8"),object_pairs_hook=pairs)
    except (UnicodeError,json.JSONDecodeError,RecursionError) as exc:
        raise Error("invalid UTF-8 JSON") from exc

def ident(x,field):
    require(isinstance(x,str) and ID.fullmatch(x),field)
    return x

def commit(x,field):
    require(isinstance(x,str) and COMMIT.fullmatch(x.lower()),field)
    return x.lower()

def string(x,field,required=False):
    require(isinstance(x,str) and len(x)<=4000
            and not any(ord(c)<32 and c not in '\n\r\t' or 0xd800<=ord(c)<=0xdfff or ord(c)==127 for c in x)
            and (not required or x.strip()),field)
    return x

def array(x,field,maximum):
    require(isinstance(x,list) and len(x)<=maximum,field)
    return x

def clean(data):
    require(isinstance(data,dict) and type(data.get("schema_version")) is int and data["schema_version"]==1,"schema_version")
    result=dict(schema_version=1,project_id=ident(data.get("project_id"),"project_id"),
                name=string(data.get("name"),"name",True),
                target_commit=commit(data.get("target_commit"),"target_commit"),
                environment=string(data.get("environment",""),"environment"),checks=[],evidence=[])
    used=set(); media_names=set()
    for i,x in enumerate(array(data.get("evidence"),"evidence",80)):
        f=f"evidence[{i}]"
        require(isinstance(x,dict),f)
        key=ident(x.get("id"),f+".id")
        require(key.casefold() not in media_names,f+".id duplicate")
        used.add(key)
        media_names.add(key.casefold())
        kind=x.get("kind")
        require(kind in ("image","video","log"),f+".kind")
        filepath=x.get("file")
        relative(filepath)
        dig=x.get("sha256","")
        require(isinstance(dig,str) and (dig=="" or re.fullmatch("[0-9a-f]{64}",dig)),f+".sha256")
        result["evidence"].append(dict(id=key,kind=kind,file=filepath,caption=string(x.get("caption",""),f+".caption"),declared_commit=commit(x.get("declared_commit"),f+".declared_commit"),sha256=dig))
    ids=set()
    for i,x in enumerate(array(data.get("checks"),"checks",100)):
        f=f"checks[{i}]"
        require(isinstance(x,dict),f)
        key=ident(x.get("id"),f+".id")
        require(key not in ids,f+".id duplicate")
        ids.add(key)
        refs=[ident(v,f+".evidence_ids") for v in array(x.get("evidence_ids",[]),f+".evidence_ids",80)]
        require(len(set(refs))==len(refs) and set(refs)<=used,f+".evidence_ids unknown/duplicate")
        st=x.get("declared_result")
        require(st in ("pass","fail","unverified"),f+".declared_result")
        method=x.get("method")
        require(method in ("manual","automated"),f+".method")
        result["checks"].append(dict(id=key,title=string(x.get("title"),f+".title",True),method=method,
           expected=string(x.get("expected",""),f+".expected"),observed=string(x.get("observed",""),f+".observed"),declared_result=st,evidence_ids=refs))
    return result
