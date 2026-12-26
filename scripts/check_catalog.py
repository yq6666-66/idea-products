"""Check both product indexes against the Git tree without network access."""

from collections import Counter
from pathlib import Path
import posixpath
import re
import subprocess
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
files = set(subprocess.check_output(
    ["git", "ls-files", "-z"], cwd=ROOT
).decode("utf-8").split("\0"))
projects = {p.split("/")[1] for p in files if p.startswith("products/") and p.count("/") >= 2}
errors = []
for index in ("README.md", "products/README.md"):
    content = (ROOT / index).read_text(encoding="utf-8")
    rows = re.findall(r"^\| \[([^\]]+)\]\(([^)]+)\)", content, re.M)
    counts = Counter(name for name, _ in rows)
    for name in sorted(projects | counts.keys()):
        if name not in projects or counts[name] != 1:
            errors.append(f"{index}: {name} ({counts[name]} entries, expected one per product)")
    for name, link in rows:
        target = posixpath.normpath(posixpath.join(posixpath.dirname(index), link))
        if posixpath.dirname(target) != f"products/{name}":
            errors.append(f"{index}: {name} links to {link}")
    for link in re.findall(r"\]\(([^)]+)\)", content):
        url = urlsplit(link)
        if url.scheme or url.netloc or not url.path:
            continue
        path = posixpath.normpath(posixpath.join(posixpath.dirname(index), unquote(url.path)))
        if path not in files and not any(p.startswith(path + "/") for p in files):
            errors.append(f"{index}: missing {link}")
if errors:
    raise SystemExit("\n".join(errors))
print(f"Both indexes cover {len(projects)} products. Local links OK.")
