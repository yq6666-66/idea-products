"""Hidden Unicode smuggling/BiDi detection, delimiter spoofing neutralization, and Markdown exfiltration checks."""

from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import urlparse

from .utf8_budget import OpenFence, normalize_newlines, step_fence_state

_BIDI_CODEPOINTS: frozenset[int] = frozenset(
    {
        0x061C,  # ARABIC LETTER MARK
        0x202A,  # LEFT-TO-RIGHT EMBEDDING
        0x202B,  # RIGHT-TO-LEFT EMBEDDING
        0x202C,  # POP DIRECTIONAL FORMATTING
        0x202D,  # LEFT-TO-RIGHT OVERRIDE
        0x202E,  # RIGHT-TO-LEFT OVERRIDE
        0x2066,  # LEFT-TO-RIGHT ISOLATE
        0x2067,  # RIGHT-TO-LEFT ISOLATE
        0x2068,  # FIRST STRONG ISOLATE
        0x2069,  # POP DIRECTIONAL ISOLATE
    }
)

# Preserve U+200D (ZWJ) and U+FE0E/U+FE0F (variation selectors) so multi-codepoint Emoji stay intact.
_ZERO_WIDTH_CODEPOINTS: frozenset[int] = frozenset(
    {
        0x200B,  # ZERO WIDTH SPACE
        0x200C,  # ZERO WIDTH NON-JOINER
        0x2060,  # WORD JOINER
        0xFEFF,  # ZERO WIDTH NO-BREAK SPACE (mid-file BOM)
    }
)

_REMOTE_MD_IMAGE_RE = re.compile(
    r"!\[[^\]]*\]\(\s*(https?://[^)\s]+)(?:\s+[^)]*)?\)",
    re.IGNORECASE,
)

_CONTROL_TOKEN_RE = re.compile(
    r"<\|(im_start|im_end|system|assistant|user|endoftext|start_header_id|end_header_id|eot_id|begin_of_text|end_of_text)\|>"
    r"|<<(SYS)>>|<</(SYS)>>|\[(/?INST)\]"
)

_RESERVED_HEADING_SPOOF_RE = re.compile(
    r"^(?:#{1,6}\s+(?:"
    r"Turn\s+1\b.*|"
    r"Omitted\s+Turns\s+Index|"
    r"Recent\s+Turns|"
    r"Handoff\s+Goal\b.*|"
    r"Constraints\b.*|"
    r"Tried\s*&\s*Rejected|"
    r"Workspace\s+Git\s+Snapshot|"
    r"Referenced\s+Files"
    r")|</?historical_conversation>)\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class HiddenUnicodeHit:
    """Per-line, per-category hidden or BiDi Unicode detection."""

    category: str  # "unicode_tag_smuggling" | "bidi_override" | "zero_width_char"
    line: int
    count: int
    sample_codepoints: tuple[str, ...]


@dataclass(frozen=True)
class RemoteImageHit:
    """Detected remote Markdown image outside fenced code blocks."""

    line: int
    host_preview: str


@dataclass(frozen=True)
class ControlTokenHit:
    """Detected LLM chat-template control token spoofing attempt."""

    line: int
    token: str


@dataclass(frozen=True)
class HtmlCommentHit:
    """Detected HTML comment outside fenced code blocks."""

    line: int
    preview: str


def _classify_invisible_char(ch: str) -> str | None:
    cp = ord(ch)
    if 0xE0000 <= cp <= 0xE007F:
        return "unicode_tag_smuggling"
    if cp in _BIDI_CODEPOINTS:
        return "bidi_override"
    if cp in _ZERO_WIDTH_CODEPOINTS:
        return "zero_width_char"
    return None


def scan_hidden_unicode(text: str) -> list[HiddenUnicodeHit]:
    """Scan text line-by-line for invisible Unicode Tag smuggling, BiDi overrides, and zero-width chars."""
    if not text:
        return []
    hits: list[HiddenUnicodeHit] = []
    for line_no, line in enumerate(normalize_newlines(text).split("\n"), start=1):
        buckets: dict[str, list[str]] = {}
        for ch in line:
            cat = _classify_invisible_char(ch)
            if cat is not None:
                buckets.setdefault(cat, []).append(f"U+{ord(ch):04X}")
        for cat, codepoints in buckets.items():
            seen: list[str] = []
            for cp_str in codepoints:
                if cp_str not in seen:
                    seen.append(cp_str)
                if len(seen) >= 4:
                    break
            hits.append(
                HiddenUnicodeHit(
                    category=cat,
                    line=line_no,
                    count=len(codepoints),
                    sample_codepoints=tuple(seen),
                )
            )
    return hits


def strip_hidden_unicode(text: str) -> tuple[str, int]:
    """Remove Unicode Tag, BiDi override, and zero-width invisible characters while preserving Emoji ZWJ."""
    if not text:
        return text, 0
    removed = 0
    kept: list[str] = []
    for ch in text:
        if _classify_invisible_char(ch) is not None:
            removed += 1
        else:
            kept.append(ch)
    if removed == 0:
        return text, 0
    return "".join(kept), removed


def _format_host_preview(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc or "(unknown-host)"
    path = parsed.path or ""
    if len(path) > 24:
        path = path[:24] + "..."
    return f"{parsed.scheme}://{host}{path}"


def scan_remote_markdown_images(text: str) -> list[RemoteImageHit]:
    """Detect remote `![alt](https://...)` images outside fenced code blocks (exfiltration risk)."""
    if not text:
        return []
    hits: list[RemoteImageHit] = []
    open_fence: OpenFence | None = None

    for line_no, line in enumerate(normalize_newlines(text).split("\n"), start=1):
        next_fence = step_fence_state(line, open_fence)
        if next_fence != open_fence or open_fence is not None:
            open_fence = next_fence
            continue

        for match in _REMOTE_MD_IMAGE_RE.finditer(line):
            hits.append(
                RemoteImageHit(
                    line=line_no,
                    host_preview=_format_host_preview(match.group(1)),
                )
            )
    return hits


def scan_control_tokens(text: str) -> list[ControlTokenHit]:
    """Detect reserved LLM chat-template delimiter spoofing tokens."""
    if not text:
        return []
    hits: list[ControlTokenHit] = []
    for line_no, line in enumerate(normalize_newlines(text).split("\n"), start=1):
        for match in _CONTROL_TOKEN_RE.finditer(line):
            hits.append(ControlTokenHit(line=line_no, token=match.group(0)))
    return hits


def neutralize_control_tokens(text: str) -> tuple[str, int]:
    """Replace reserved LLM delimiter tokens with inert `[NEUTRALIZED:<name>]` markers."""
    if not text:
        return text, 0
    count = 0

    def _repl(m: re.Match[str]) -> str:
        nonlocal count
        count += 1
        inner = next((g for g in m.groups() if g is not None), "token")
        return f"[NEUTRALIZED:{inner}]"

    cleaned = _CONTROL_TOKEN_RE.sub(_repl, text)
    return cleaned, count


def scan_html_comments(text: str) -> list[HtmlCommentHit]:
    """Detect HTML comments (`<!-- ... -->`) outside fenced code blocks."""
    if not text:
        return []
    hits: list[HtmlCommentHit] = []
    open_fence: OpenFence | None = None
    in_comment = False
    comment_start_line = 0
    comment_buf: list[str] = []

    for line_no, line in enumerate(normalize_newlines(text).split("\n"), start=1):
        next_fence = step_fence_state(line, open_fence)
        if next_fence != open_fence or open_fence is not None:
            open_fence = next_fence
            continue

        pos = 0
        while pos < len(line):
            if not in_comment:
                idx = line.find("<!--", pos)
                if idx == -1:
                    break
                in_comment = True
                comment_start_line = line_no
                comment_buf = []
                pos = idx + 4
            else:
                end_idx = line.find("-->", pos)
                if end_idx == -1:
                    comment_buf.append(line[pos:].strip())
                    break
                comment_buf.append(line[pos:end_idx].strip())
                preview = " ".join(p for p in comment_buf if p)[:48]
                hits.append(HtmlCommentHit(line=comment_start_line, preview=preview))
                in_comment = False
                comment_buf = []
                pos = end_idx + 3
        if in_comment and pos == len(line) and pos == 0:
            pass

    if in_comment:
        preview = " ".join(p for p in comment_buf if p)[:48]
        hits.append(HtmlCommentHit(line=comment_start_line, preview=preview))
    return hits


def neutralize_reserved_headings(text: str) -> str:
    """Quote un-fenced lines inside historical turns that spoof reserved handoff headings or envelopes."""
    if not text:
        return text
    out: list[str] = []
    open_fence: OpenFence | None = None
    for line in normalize_newlines(text).split("\n"):
        next_fence = step_fence_state(line, open_fence)
        if next_fence != open_fence or open_fence is not None:
            open_fence = next_fence
            out.append(line)
            continue
        if _RESERVED_HEADING_SPOOF_RE.match(line.strip()):
            out.append(f"> {line}")
        else:
            out.append(line)
    return "\n".join(out)
