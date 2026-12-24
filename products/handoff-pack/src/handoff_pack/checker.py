"""Handoff pack verifier: byte limit, Turn 1 retention, metadata, continuity, fences, and secrets."""

from __future__ import annotations

from pathlib import Path
import re

from .models import CheckIssue, CheckReport, DEFAULT_MAX_BYTES, HandoffPackError, SessionParseError
from .parsers import parse_session_text
from .sanitizers import (
    scan_control_tokens,
    scan_hidden_unicode,
    scan_html_comments,
    scan_remote_markdown_images,
)
from .secrets import scan_secrets
from .utf8_budget import OpenFence, compute_open_fence, normalize_newlines, step_fence_state

_METADATA_ROW_RE = re.compile(r"^\|\s*([a-zA-Z0-9_]+)\s*\|\s*(.*?)\s*\|$")
_TURN_1_HEADING_RE = re.compile(r"^##\s+Turn\s+1\b.*$", re.IGNORECASE)
_OMITTED_HEADING_RE = re.compile(r"^##\s+Omitted\s+Turns\s+Index\s*$", re.IGNORECASE)
_RECENT_HEADING_RE = re.compile(r"^##\s+Recent\s+Turns\s*$", re.IGNORECASE)
_RECENT_TURN_RE = re.compile(r"^###\s+Turn\s+(\d+)\s*$", re.IGNORECASE)
_OMITTED_LINE_RE = re.compile(r"^Turn\s+(\d+)\s*:\s*omitted\b", re.IGNORECASE)
_HANDOFF_TURN_META_RE = re.compile(r"^(\d+)\s*/\s*(\d+)$")
_OPTIONAL_PRE_H2_RE = re.compile(
    r"^##\s+(?:Handoff\s+Goal|Constraints|Tried\s*&\s*Rejected|Workspace\s+Git\s+Snapshot|Referenced\s+Files)\b",
    re.IGNORECASE,
)

_HISTORY_KEYWORDS = (
    "historical context",
    "not new instructions",
    "历史记录",
    "非新指令",
    "不是新指令",
)


def _strip_leading_frontmatter(lines: list[str]) -> tuple[list[str], int]:
    """Skip optional Cursor .mdc YAML frontmatter (`--- ... ---`), returning (remaining_lines, offset)."""
    if lines and lines[0].strip() == "---":
        for idx in range(1, min(len(lines), 20)):
            if lines[idx].strip() == "---":
                return lines[idx + 1 :], idx + 1
    return lines, 0


def _extract_metadata(body_lines: list[str]) -> dict[str, str]:
    metadata: dict[str, str] = {}
    for line in body_lines[:45]:
        if _TURN_1_HEADING_RE.match(line.strip()):
            break
        match = _METADATA_ROW_RE.match(line.strip())
        if not match:
            continue
        key = match.group(1).strip().lower()
        val = match.group(2).strip().strip("`").strip().replace("\\|", "|")
        if key in {"field", "---"} or set(val) <= {"-"}:
            continue
        metadata[key] = val
    return metadata


def _parse_top_level_sections(
    body_lines: list[str],
    line_offset: int = 0,
) -> dict[str, list[tuple[int, str]]]:
    """Partition handoff pack into preamble, optional_pre, turn_1, omitted, and recent sections.

    Fence-aware so nested Markdown headings inside Turn 1 or Recent Turns (e.g. a user
    prompt starting with `## Goals`) are never mistaken for top-level section boundaries.
    """
    sections: dict[str, list[tuple[int, str]]] = {
        "preamble": [],
        "optional_pre": [],
        "turn_1": [],
        "omitted": [],
        "recent": [],
    }
    seen_headings: set[str] = set()
    current = "preamble"
    open_fence: OpenFence | None = None

    for idx, line in enumerate(body_lines):
        line_no = idx + 1 + line_offset
        next_fence = step_fence_state(line, open_fence)
        if next_fence != open_fence or open_fence is not None:
            open_fence = next_fence
            sections[current].append((line_no, line))
            continue

        stripped = line.strip()
        if stripped in {"<historical_conversation>", "</historical_conversation>"}:
            continue
        if (
            current in {"preamble", "optional_pre"}
            and "turn_1" not in seen_headings
            and _OPTIONAL_PRE_H2_RE.match(stripped)
        ):
            current = "optional_pre"
            sections[current].append((line_no, line))
            continue
        if "turn_1" not in seen_headings and _TURN_1_HEADING_RE.match(stripped):
            seen_headings.add("turn_1")
            current = "turn_1"
            continue
        if (
            current in {"turn_1", "preamble", "optional_pre"}
            and "omitted" not in seen_headings
            and _OMITTED_HEADING_RE.match(stripped)
        ):
            seen_headings.add("omitted")
            current = "omitted"
            continue
        if (
            current in {"turn_1", "omitted", "preamble", "optional_pre"}
            and "recent" not in seen_headings
            and _RECENT_HEADING_RE.match(stripped)
        ):
            seen_headings.add("recent")
            current = "recent"
            continue

        sections[current].append((line_no, line))

    sections["_has_turn_1_heading"] = [(1, "yes")] if "turn_1" in seen_headings else []
    sections["_has_omitted_heading"] = [(1, "yes")] if "omitted" in seen_headings else []
    return sections


def _check_turn_continuity(
    handoff_turn: int,
    omitted_lines: list[tuple[int, str]],
    recent_lines: list[tuple[int, str]],
) -> list[CheckIssue]:
    """Verify omitted index line formatting and complete 2..handoff_turn coverage."""
    issues: list[CheckIssue] = []
    omitted_ids: list[int] = []
    recent_ids: list[int] = []

    for line_no, line in omitted_lines:
        stripped = line.strip()
        if not stripped:
            continue
        m = _OMITTED_LINE_RE.match(stripped)
        if not m:
            issues.append(
                CheckIssue(
                    code="omitted_index_format",
                    severity="WARN",
                    message=f"Non-index line inside Omitted Turns Index: {stripped[:60]}",
                    line=line_no,
                )
            )
            continue
        omitted_ids.append(int(m.group(1)))

    open_fence: OpenFence | None = None
    for _, line in recent_lines:
        next_fence = step_fence_state(line, open_fence)
        if next_fence != open_fence or open_fence is not None:
            open_fence = next_fence
            continue
        m = _RECENT_TURN_RE.match(line.strip())
        if m:
            recent_ids.append(int(m.group(1)))

    if handoff_turn < 2:
        return issues

    expected = set(range(2, handoff_turn + 1))
    all_seen = omitted_ids + [t for t in recent_ids if t >= 2]
    duplicates = sorted({t for t in all_seen if all_seen.count(t) > 1})
    missing = sorted(expected - set(all_seen))
    unexpected = sorted(set(all_seen) - expected)

    if duplicates:
        issues.append(
            CheckIssue(
                code="turn_index_duplicate",
                severity="WARN",
                message=f"Duplicate turn entries found across sections: {duplicates}.",
            )
        )
    if missing:
        issues.append(
            CheckIssue(
                code="turn_index_gap",
                severity="WARN",
                message=f"Turns missing from Omitted Index and Recent Turns: {missing}.",
            )
        )
    if unexpected:
        issues.append(
            CheckIssue(
                code="turn_index_out_of_range",
                severity="WARN",
                message=f"Turns out of declared handoff range (2..{handoff_turn}): {unexpected}.",
            )
        )
    return issues


def _run_hidden_unicode_check(
    text: str,
    checks: dict[str, str],
    issues: list[CheckIssue],
) -> None:
    unicode_hits = scan_hidden_unicode(text)
    if not unicode_hits:
        checks["hidden_unicode"] = "PASS"
        return

    has_error = False
    for hit in unicode_hits:
        is_error = hit.category in {"unicode_tag_smuggling", "bidi_override"}
        if is_error:
            has_error = True
        cp_list = ", ".join(hit.sample_codepoints)
        issues.append(
            CheckIssue(
                code=hit.category,
                severity="ERROR" if is_error else "WARN",
                message=(
                    f"Detected {hit.count} hidden Unicode character(s) "
                    f"[{hit.category}: {cp_list}]."
                ),
                line=hit.line,
            )
        )
    checks["hidden_unicode"] = "FAIL" if has_error else "WARN"


def _run_injection_guard_checks(
    text: str,
    checks: dict[str, str],
    issues: list[CheckIssue],
    include_markdown_checks: bool,
) -> None:
    ctrl_hits = scan_control_tokens(text)
    if not ctrl_hits:
        checks["control_tokens"] = "PASS"
    else:
        checks["control_tokens"] = "FAIL"
        for hit in ctrl_hits:
            issues.append(
                CheckIssue(
                    code="control_token_spoofing",
                    severity="ERROR",
                    message=f"Reserved LLM control delimiter '{hit.token}' detected.",
                    line=hit.line,
                )
            )

    if include_markdown_checks:
        comment_hits = scan_html_comments(text)
        if not comment_hits:
            checks["html_comments"] = "PASS"
        else:
            checks["html_comments"] = "WARN"
            for hit in comment_hits:
                issues.append(
                    CheckIssue(
                        code="html_comment_payload",
                        severity="WARN",
                        message=(
                            "HTML comment found outside code blocks "
                            f"(hidden prompt injection vector): {hit.preview or '(empty)'}"
                        ),
                        line=hit.line,
                    )
                )


def check_handoff_bytes(
    raw_bytes: bytes,
    target: str = "<stdin>",
    max_bytes: int = DEFAULT_MAX_BYTES,
    ignore_rules: set[str] | None = None,
) -> CheckReport:
    """Validate raw handoff pack bytes against size, structure, continuity, fences, and secrets."""
    actual_bytes = len(raw_bytes)
    issues: list[CheckIssue] = []
    checks: dict[str, str] = {}

    has_bom = raw_bytes.startswith(b"\xef\xbb\xbf")
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        issues.append(
            CheckIssue(
                code="utf8_decode",
                severity="ERROR",
                message=f"File is not valid UTF-8: {exc}",
            )
        )
        return CheckReport(
            target=target,
            actual_bytes=actual_bytes,
            max_bytes=max_bytes,
            declared_max_bytes=None,
            checks={"utf8_decode": "FAIL"},
            issues=tuple(issues),
        )

    if has_bom:
        text = text.lstrip("\ufeff")
        issues.append(
            CheckIssue(
                code="utf8_bom",
                severity="WARN",
                message="File starts with a UTF-8 BOM; UTF-8 without BOM is recommended.",
                line=1,
            )
        )

    all_lines = normalize_newlines(text).split("\n")
    body_lines, fm_offset = _strip_leading_frontmatter(all_lines)
    metadata = _extract_metadata(body_lines)
    sections = _parse_top_level_sections(body_lines, line_offset=fm_offset)

    declared_max_bytes: int | None = None
    if "byte_budget" in metadata:
        try:
            declared_max_bytes = int(metadata["byte_budget"])
        except ValueError:
            declared_max_bytes = None

    # 1. Byte limit check
    if actual_bytes > max_bytes:
        checks["byte_limit"] = "FAIL"
        issues.append(
            CheckIssue(
                code="byte_limit",
                severity="ERROR",
                message=f"File size {actual_bytes} bytes exceeds limit {max_bytes} bytes.",
            )
        )
    else:
        checks["byte_limit"] = "PASS"
        if declared_max_bytes is not None and actual_bytes > declared_max_bytes:
            issues.append(
                CheckIssue(
                    code="declared_byte_budget",
                    severity="WARN",
                    message=(
                        f"File size {actual_bytes} bytes exceeds declared metadata "
                        f"byte_budget {declared_max_bytes} bytes."
                    ),
                )
            )

    # 2. History disclaimer check (must appear in top preamble before optional sections / Turn 1)
    preamble_text = "\n".join(line for _, line in sections["preamble"][:30]).lower()
    if any(kw in preamble_text for kw in _HISTORY_KEYWORDS):
        checks["history_notice"] = "PASS"
    else:
        checks["history_notice"] = "FAIL"
        issues.append(
            CheckIssue(
                code="history_notice",
                severity="ERROR",
                message=(
                    "Missing historical-context disclaimer near top of file "
                    "(must state this is history, not new instructions)."
                ),
            )
        )

    # 3. Required metadata fields check
    required_meta = ("source_assistant", "target_assistant", "workspace_cwd")
    missing_meta = [field for field in required_meta if not metadata.get(field)]
    if not missing_meta:
        checks["metadata"] = "PASS"
    else:
        checks["metadata"] = "FAIL"
        issues.append(
            CheckIssue(
                code="metadata",
                severity="ERROR",
                message=f"Missing required metadata fields: {', '.join(missing_meta)}.",
            )
        )

    # 4. Turn 1 retention check (fence-aware, allows nested ## headings inside Turn 1)
    turn_1_body = "\n".join(line for _, line in sections["turn_1"]).strip()
    if sections["_has_turn_1_heading"] and turn_1_body:
        checks["turn_1"] = "PASS"
        if turn_1_body == "(empty user input)":
            issues.append(
                CheckIssue(
                    code="turn_1_empty_placeholder",
                    severity="WARN",
                    message="Turn 1 section only contains placeholder '(empty user input)'.",
                )
            )
    else:
        checks["turn_1"] = "FAIL"
        issues.append(
            CheckIssue(
                code="turn_1",
                severity="ERROR",
                message="Missing or empty Turn 1 section ('## Turn 1 (Original Request)').",
            )
        )

    # 5. Turn index continuity check (when handoff_turn metadata is declared)
    handoff_meta = metadata.get("handoff_turn", "")
    handoff_match = _HANDOFF_TURN_META_RE.match(handoff_meta)
    if handoff_match:
        declared_handoff_turn = int(handoff_match.group(1))
        continuity_issues = _check_turn_continuity(
            declared_handoff_turn,
            sections["omitted"],
            sections["recent"],
        )
        if not continuity_issues:
            checks["turn_index"] = "PASS"
        else:
            checks["turn_index"] = "WARN"
            issues.extend(continuity_issues)
    else:
        checks["turn_index"] = "SKIP"

    # 6. CommonMark code fence balance check
    unclosed = compute_open_fence(text)
    if unclosed is None:
        checks["fence_balance"] = "PASS"
    else:
        checks["fence_balance"] = "WARN"
        issues.append(
            CheckIssue(
                code="fence_balance",
                severity="WARN",
                message=(
                    f"Unclosed Markdown code fence ({unclosed.opening_line}) "
                    "may distort rendering in target assistant."
                ),
            )
        )

    # 7. Secret / token scan (scans entire file including frontmatter)
    secret_hits = scan_secrets(text, ignore_rules=ignore_rules)
    if not secret_hits:
        checks["secrets"] = "PASS"
    else:
        checks["secrets"] = "FAIL"
        for hit in secret_hits:
            issues.append(
                CheckIssue(
                    code=hit.rule_id,
                    severity="ERROR",
                    message=f"Suspected {hit.description} detected: {hit.redacted}",
                    line=hit.line,
                    redacted_match=hit.redacted,
                )
            )

    # 8. Hidden Unicode smuggling / BiDi override check
    _run_hidden_unicode_check(text, checks, issues)
    _run_injection_guard_checks(text, checks, issues, include_markdown_checks=False)

    # 9. Remote Markdown image exfiltration check (outside fenced code blocks)
    remote_imgs = scan_remote_markdown_images(text)
    if not remote_imgs:
        checks["remote_markdown_image"] = "PASS"
    else:
        checks["remote_markdown_image"] = "WARN"
        for img in remote_imgs:
            issues.append(
                CheckIssue(
                    code="remote_markdown_image",
                    severity="WARN",
                    message=(
                        f"Remote Markdown image ({img.host_preview}) may trigger "
                        "automatic HTTP fetch / context exfiltration on render."
                    ),
                    line=img.line,
                )
            )

    # 10. Control token spoofing & HTML comment checks
    _run_injection_guard_checks(text, checks, issues, include_markdown_checks=True)

    return CheckReport(
        target=target,
        actual_bytes=actual_bytes,
        max_bytes=max_bytes,
        declared_max_bytes=declared_max_bytes,
        checks=checks,
        issues=tuple(issues),
    )


def check_handoff_file(
    path: str | Path,
    max_bytes: int = DEFAULT_MAX_BYTES,
    ignore_rules: set[str] | None = None,
) -> CheckReport:
    """Read a handoff pack file in read-only binary mode and run all checks."""
    file_path = Path(path)
    if not file_path.exists():
        raise HandoffPackError(f"Handoff pack file not found: {file_path}")
    if not file_path.is_file():
        raise HandoffPackError(f"Handoff pack path is not a file: {file_path}")
    try:
        raw = file_path.read_bytes()
    except OSError as exc:
        raise HandoffPackError(f"Failed to read '{file_path}': {exc}") from exc

    return check_handoff_bytes(
        raw_bytes=raw,
        target=str(file_path),
        max_bytes=max_bytes,
        ignore_rules=ignore_rules,
    )


def check_raw_session_bytes(
    raw_bytes: bytes,
    target: str = "<stdin>",
    fmt: str = "auto",
    path_hint: Path | None = None,
    ignore_rules: set[str] | None = None,
) -> CheckReport:
    """Audit a raw exported session (JSON/JSONL/MD) for parseability and secret leaks."""
    actual_bytes = len(raw_bytes)
    issues: list[CheckIssue] = []
    checks: dict[str, str] = {}

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        issues.append(
            CheckIssue(
                code="utf8_decode",
                severity="ERROR",
                message=f"File is not valid UTF-8: {exc}",
            )
        )
        return CheckReport(
            target=target,
            actual_bytes=actual_bytes,
            max_bytes=0,
            declared_max_bytes=None,
            checks={"utf8_decode": "FAIL"},
            issues=tuple(issues),
            mode="raw-session",
            total_turns=None,
        )

    total_turns: int | None = None
    try:
        session = parse_session_text(
            raw_text=text,
            source_label=target,
            fmt=fmt,
            path_hint=path_hint,
        )
        total_turns = len(session.turns)
        checks["session_parse"] = "PASS"
    except SessionParseError as exc:
        checks["session_parse"] = "FAIL"
        issues.append(
            CheckIssue(
                code="session_parse",
                severity="ERROR",
                message=str(exc),
            )
        )

    secret_hits = scan_secrets(text, ignore_rules=ignore_rules)
    if not secret_hits:
        checks["secrets"] = "PASS"
    else:
        checks["secrets"] = "FAIL"
        for hit in secret_hits:
            issues.append(
                CheckIssue(
                    code=hit.rule_id,
                    severity="ERROR",
                    message=f"Suspected {hit.description} detected: {hit.redacted}",
                    line=hit.line,
                    redacted_match=hit.redacted,
                )
            )

    _run_hidden_unicode_check(text, checks, issues)
    _run_injection_guard_checks(text, checks, issues, include_markdown_checks=False)

    return CheckReport(
        target=target,
        actual_bytes=actual_bytes,
        max_bytes=0,
        declared_max_bytes=None,
        checks=checks,
        issues=tuple(issues),
        mode="raw-session",
        total_turns=total_turns,
    )


def check_raw_session_file(
    path: str | Path,
    fmt: str = "auto",
    ignore_rules: set[str] | None = None,
) -> CheckReport:
    """Read a raw session export file in read-only mode and audit it for secret leaks."""
    file_path = Path(path)
    if not file_path.exists():
        raise HandoffPackError(f"Session file not found: {file_path}")
    if not file_path.is_file():
        raise HandoffPackError(f"Session path is not a file: {file_path}")
    try:
        raw = file_path.read_bytes()
    except OSError as exc:
        raise HandoffPackError(f"Failed to read '{file_path}': {exc}") from exc

    return check_raw_session_bytes(
        raw_bytes=raw,
        target=str(file_path),
        fmt=fmt,
        path_hint=file_path,
        ignore_rules=ignore_rules,
    )
