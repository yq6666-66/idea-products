"""Read-only workspace Git context capture (optional, degrades gracefully if git absent)."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess

from .models import GitSnapshot

_MAX_CHANGED_FILES = 20
_GIT_TIMEOUT_SECONDS = 3


def _run_git(cwd: Path, args: list[str]) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(cwd), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def capture_git_snapshot(cwd: str | Path, max_files: int = _MAX_CHANGED_FILES) -> GitSnapshot | None:
    """Capture read-only branch, short HEAD, and changed file status from a Git worktree.

    Returns None gracefully if `git` is not installed, `cwd` does not exist,
    or `cwd` is not inside a Git working tree.
    """
    if shutil.which("git") is None:
        return None

    repo_dir = Path(cwd)
    if not repo_dir.exists() or not repo_dir.is_dir():
        return None

    inside = _run_git(repo_dir, ["rev-parse", "--is-inside-work-tree"])
    if inside != "true":
        return None

    branch = _run_git(repo_dir, ["rev-parse", "--abbrev-ref", "HEAD"]) or "(unknown)"
    short_head = _run_git(repo_dir, ["rev-parse", "--short", "HEAD"]) or "(unborn)"
    status_out = _run_git(repo_dir, ["status", "--porcelain", "--untracked-files=normal"])

    changed_lines: list[str] = []
    if status_out:
        for raw_line in status_out.splitlines():
            cleaned = raw_line.rstrip()
            if cleaned:
                changed_lines.append(cleaned)

    total_changed = len(changed_lines)
    capped = tuple(changed_lines[:max_files])

    return GitSnapshot(
        branch=branch,
        short_head=short_head,
        changed_files=capped,
        total_changed_count=total_changed,
    )
