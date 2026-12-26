import argparse
import json
import sys
from pathlib import Path
from .manifest import read, Error
from .evidence import seal
from .bundle import build, verify, has_issue
from .compare import compare_out

def main(argv=None):
    p=argparse.ArgumentParser(prog="demo_proof",description="Demo Proof · local evidence dashboard")
    c=p.add_subparsers(dest="command",required=True)
    for k in ("seal","build"):
        s=c.add_parser(k)
        s.add_argument("manifest",type=Path)
        s.add_argument("--evidence-root",type=Path)
        s.add_argument("--out",type=Path,required=True)
    s=c.add_parser("edit")
    s.add_argument("--workspace",type=Path,required=True)
    s.add_argument("--port",type=int,default=0)
    s=c.add_parser("verify")
    s.add_argument("directory",type=Path)
    s=c.add_parser("compare")
    for k in ("old","new"):
        s.add_argument(k,type=Path)
    s.add_argument("--out",type=Path,required=True)
    a=p.parse_args(argv)
    try:
        if a.command=="edit":
            from .local_ui import server
            with server(a.workspace,a.port) as http:
                print(f"Open / 打开: {http.origin}",flush=True)
                try:http.serve_forever()
                except KeyboardInterrupt:pass
        elif a.command=="compare":
            compare_out(read(a.old),read(a.new),a.out)
            print(a.out)
        elif a.command=="verify":
            changed=verify(a.directory)
            print(json.dumps({"valid":not changed,"changed":changed},ensure_ascii=False))
            return int(bool(changed))
        else:
            d=read(a.manifest)
            root=a.evidence_root or a.manifest.parent
            if a.command=="seal":
                out=seal(d,root)
                with a.out.open("x",encoding="utf-8") as f:
                    json.dump(out,f,ensure_ascii=False,indent=2)
                print(a.out)
            else:
                report,archive=build(d,root,a.out)
                print(archive)
                return int(has_issue(report))
    except (Error,OSError,ValueError,OverflowError) as exc:
        print(f"Error / 错误: {exc}",file=sys.stderr)
        return 2
    return 0

if __name__=="__main__":
    raise SystemExit(main())
