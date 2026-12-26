from pathlib import Path
import zipfile,sys,hashlib
root=Path(__file__).resolve().parent.parent
out=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root.parent/'DocFit-Guard-v1.0-snapshot.zip'
with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
    for f in sorted(root.rglob('*')):
        p=f.relative_to(root)
        if f.is_file() and f!=out and not any(x in {'node_modules','.git'} for x in p.parts):
            z.write(f,'DocFit-Guard/'+p.as_posix())
with zipfile.ZipFile(out) as z:
    assert z.testzip() is None
    print('ZIP entries', len(z.namelist()), 'bytes', out.stat().st_size)
print(hashlib.sha256(out.read_bytes()).hexdigest(),out)
