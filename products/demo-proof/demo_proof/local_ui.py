import base64
import json
import mimetypes
import os
import re
import secrets
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from .manifest import Error, read, clean, require, LIMIT
from .evidence import LIMITS, media_type, path_at, seal, review
from .bundle import build, has_issue
from .report import render
from .compare import compare, page

HERE=Path(__file__).parent
DRAFT="manifest.json"
UPLOAD_RE=re.compile(r"report-\d{8}-\d{6}-[a-f0-9]{8}\.zip\Z")
EMPTY={"schema_version":1,"project_id":"","name":"","target_commit":"","environment":"","checks":[],"evidence":[]}

def _replace_json(path,data):
    p=path.with_name(".draft-"+secrets.token_hex(8)+".json")
    try:
        with p.open("x",encoding="utf-8") as f:
            json.dump(data,f,ensure_ascii=False,indent=2)
            f.write("\n")
        os.replace(p,path)
    finally:
        p.unlink(missing_ok=True)

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(20)
    def log_message(self,*args):
        pass
    def reply(self,code,data,mime="application/json; charset=utf-8",download=None):
        if isinstance(data,(dict,list)):
            data=json.dumps(data,ensure_ascii=False).encode()
        elif isinstance(data,str):
            data=data.encode()
        self.send_response(code)
        self.send_header("Content-Type",mime)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self' data:; connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Content-Length",str(len(data)))
        if download:
            self.send_header("Content-Disposition",f'attachment; filename="{download}"')
        self.end_headers()
        try:self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):pass
    def allowed(self,write=False):
        if self.headers.get_all("Host")!=[self.server.address]:
            return False
        if self.headers.get("Sec-Fetch-Site") in ("cross-site","same-site"):
            return False
        if write and self.headers.get_all("Origin")!=[self.server.origin]:
            return False
        return True
    def protected(self):
        return secrets.compare_digest(self.headers.get("X-Demo-Proof","").encode("utf-8"),self.server.token.encode())
    def do_GET(self):
        if not self.allowed():
            return self.reply(403,{"error":"local request required"})
        path=urlsplit(self.path).path
        try:
            if path=="/":
                lang=self.language()
                html=(HERE/"editor.html").read_text(encoding="utf-8").replace("__LOCALE__",lang).replace("__TOKEN__",self.server.token)
                return self.reply(200,html,"text/html; charset=utf-8")
            if path=="/editor.js":
                return self.reply(200,(HERE/"editor.js").read_bytes(),"application/javascript; charset=utf-8")
            if path=="/api/draft" and self.protected():
                p=path_at(self.server.root,DRAFT)
                return self.reply(200,clean(read(p)) if p.is_file() else EMPTY)
            prefix="/download/"+self.server.token+"/"
            if path.startswith(prefix):
                name=path[len(prefix):]
                if UPLOAD_RE.fullmatch(name):
                    p=path_at(self.server.root,"exports/"+name)
                    if p.is_file():
                        return self.reply(200,p.read_bytes(),"application/zip",name)
            return self.reply(404,{"error":"not found"})
        except (Error,OSError):
            return self.reply(400,{"error":"workspace file is missing or invalid"})
    def language(self):
        return "en" if parse_qs(urlsplit(self.path).query).get("lang")==["en"] else "zh-CN"
    def body(self,limit):
        require(self.headers.get_content_type()=="application/json","expected JSON")
        require(not self.headers.get("Transfer-Encoding"),"transfer encoding not supported")
        try:n=int(self.headers.get("Content-Length","-1"))
        except ValueError as exc:raise Error("invalid length") from exc
        require(0<n<=limit,"request exceeds limit")
        raw=self.rfile.read(n)
        require(len(raw)==n,"incomplete request")
        if limit<=LIMIT:
            return read(raw)
        return json.loads(raw.decode("utf-8"))
    def do_POST(self):
        if not (self.allowed(True) and self.protected()):
            return self.reply(403,{"error":"local session required"})
        path=urlsplit(self.path).path
        root=self.server.root
        try:
            if path=="/api/media":
                item=self.body(55*1024*1024)
                require(isinstance(item,dict),"invalid media input")
                name,kind,b64=(item.get(k) for k in ("name","kind","content"))
                require(isinstance(kind,str) and kind in LIMITS and isinstance(name,str) and isinstance(b64,str),"invalid media input")
                require(len(b64)<=((LIMITS[kind]+2)//3)*4,"file exceeds limit")
                content=base64.b64decode(b64,validate=True)
                require(len(content)<=LIMITS[kind],"file exceeds limit")
                ext=media_type(kind,name,content)
                leaf="media/"+secrets.token_hex(12)+ext
                p=path_at(root,leaf)
                media_dir=p.parent
                media_dir.mkdir(exist_ok=True)
                used=sum(f.stat().st_size for f in media_dir.iterdir() if f.is_file() and not f.is_symlink())
                require(used+len(content)<=256*1024*1024,"workspace media limit (256 MiB)")
                with p.open("xb") as f:f.write(content)
                return self.reply(200,{"file":leaf})
            if path=="/api/compare":
                d=self.body(3*LIMIT)
                require(isinstance(d,dict) and all(isinstance(d.get(k),str) for k in ("old","new")),"invalid comparison input")
                a,b=(read(d[k].encode()) for k in ("old","new"))
                return self.reply(200,page(a,b,compare(a,b),self.language()),"text/html; charset=utf-8")
            if path not in ("/api/save","/api/seal","/api/preview","/api/export"):
                return self.reply(404,{"error":"not found"})
            d=clean(self.body(LIMIT))
            draft=path_at(root,DRAFT)
            if path=="/api/save":
                _replace_json(draft,d)
                return self.reply(200,d)
            if path=="/api/seal":
                d=seal(d,root)
                _replace_json(draft,d)
                return self.reply(200,d)
            if path=="/api/preview":
                logs={};urls={}
                def collect(name,blob):
                    if name.endswith(".txt"): logs[name]=blob.decode("utf-8")
                    else:
                        mime=mimetypes.guess_type(name)[0]
                        urls[name]="data:"+mime+";base64,"+base64.b64encode(blob).decode("ascii")
                result,_=review(d,root,collect)
                return self.reply(200,render(result,self.language(),logs,media_urls=urls),"text/html; charset=utf-8")
            name=datetime.now().strftime("report-%Y%m%d-%H%M%S-")+secrets.token_hex(4)
            out=path_at(root,"exports/"+name)
            result,z=build(d,root,out)
            return self.reply(200,{"download":"/download/"+self.server.token+"/"+z.name,"issues":has_issue(result)})
        except (Error,ValueError,UnicodeError,TypeError,RecursionError) as exc:
            return self.reply(400,{"error":str(exc) if isinstance(exc,Error) else "invalid input"})
        except OSError:
            return self.reply(400,{"error":"cannot read or write workspace data"})

def server(root,port=0):
    root=Path(root).resolve()
    root.mkdir(parents=True,exist_ok=True)
    http=HTTPServer(("127.0.0.1",port),Handler)
    http.address=f"127.0.0.1:{http.server_port}"
    http.origin="http://"+http.address
    http.root=root
    http.token=secrets.token_urlsafe(24)
    return http
