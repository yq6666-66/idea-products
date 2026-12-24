"""UTF-8 byte counting, CommonMark fence tracking, and boundary-aware head/tail truncation."""

from __future__ import annotations

from dataclasses import dataclass
import math
import re

_FENCE_LINE_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")


@dataclass(frozen=True)
class OpenFence:
    """Represents an unclosed CommonMark fenced code block."""

    char: str
    length: int
    info: str = ""

    @property
    def opening_line(self) -> str:
        return f"{self.char * self.length}{self.info}"

    @property
    def closing_line(self) -> str:
        return self.char * self.length


def normalize_newlines(text: str) -> str:
    """Normalize CRLF and CR line endings to LF for deterministic byte counts."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def utf8_len(text: str) -> int:
    """Return exact UTF-8 byte length of a string."""
    return len(text.encode("utf-8"))


def estimate_tokens(text: str) -> int:
    """Deterministic zero-dependency token estimate for ASCII + CJK/Unicode text."""
    if not text:
        return 0
    ascii_bytes = 0
    non_ascii_chars = 0
    for ch in text:
        if ord(ch) < 128:
            ascii_bytes += 1
        else:
            non_ascii_chars += 1
    est = math.ceil(ascii_bytes / 4) + math.ceil(non_ascii_chars * 1.5)
    return max(1, est)


def step_fence_state(line: str, current: OpenFence | None) -> OpenFence | None:
    """Advance CommonMark fenced-code-block state for a single line."""
    match = _FENCE_LINE_RE.match(line)
    if not match:
        return current

    marker = match.group(1)
    rest = match.group(2)
    fence_char = marker[0]
    fence_len = len(marker)

    if current is None:
        # Per CommonMark, backtick info strings cannot contain backticks
        if fence_char == "`" and "`" in rest:
            return None
        info = rest.strip()
        return OpenFence(char=fence_char, length=fence_len, info=info)

    # Closing fence must use same char, >= opening length, and have only trailing whitespace
    if fence_char == current.char and fence_len >= current.length and not rest.strip():
        return None
    return current


def compute_open_fence(text: str) -> OpenFence | None:
    """Return the OpenFence left unclosed at the end of text, or None if balanced."""
    state: OpenFence | None = None
    for line in normalize_newlines(text).split("\n"):
        state = step_fence_state(line, state)
    return state


def slice_head_utf8(text: str, max_bytes: int) -> str:
    """Slice text from the beginning without splitting multi-byte UTF-8 characters."""
    if max_bytes <= 0 or not text:
        return ""
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    cut = max_bytes
    while cut > 0 and (raw[cut] & 0xC0) == 0x80:
        cut -= 1
    return raw[:cut].decode("utf-8")


def slice_tail_utf8(text: str, max_bytes: int) -> str:
    """Slice text from the end without splitting multi-byte UTF-8 characters."""
    if max_bytes <= 0 or not text:
        return ""
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text
    start = len(raw) - max_bytes
    while start < len(raw) and (raw[start] & 0xC0) == 0x80:
        start += 1
    return raw[start:].decode("utf-8")


def _snap_head_boundary(full_text: str, sliced: str) -> str:
    """Soft-snap a head slice back to a nearby newline or ASCII space for readability."""
    if not sliced or len(sliced) >= len(full_text):
        return sliced
    # Already ends at a clean boundary
    next_ch = full_text[len(sliced)]
    if next_ch in "\n \t":
        return sliced

    min_keep_bytes = int(utf8_len(sliced) * 0.65)
    # Prefer snapping to a nearby newline within the last 80 bytes
    nl_pos = sliced.rfind("\n")
    if nl_pos > 0:
        candidate = sliced[:nl_pos]
        if utf8_len(candidate) >= min_keep_bytes and (utf8_len(sliced) - utf8_len(candidate)) <= 80:
            return candidate

    # Otherwise snap back past a partial ASCII word within the last 24 bytes
    if sliced[-1].isascii() and sliced[-1].isalnum() and next_ch.isascii() and next_ch.isalnum():
        sp_pos = max(sliced.rfind(" "), sliced.rfind("\t"))
        if sp_pos > 0:
            candidate = sliced[:sp_pos]
            if utf8_len(candidate) >= min_keep_bytes and (utf8_len(sliced) - utf8_len(candidate)) <= 24:
                return candidate

    return sliced


def _snap_tail_boundary(full_text: str, sliced: str) -> str:
    """Soft-snap a tail slice forward to a nearby newline or ASCII space for readability."""
    if not sliced or len(sliced) >= len(full_text):
        return sliced
    start_idx = len(full_text) - len(sliced)
    prev_ch = full_text[start_idx - 1]
    if prev_ch in "\n \t":
        return sliced

    min_keep_bytes = int(utf8_len(sliced) * 0.65)
    # Prefer snapping forward to start at a clean line within the first 80 bytes
    nl_pos = sliced.find("\n")
    if 0 <= nl_pos < len(sliced) - 1:
        candidate = sliced[nl_pos + 1 :]
        if utf8_len(candidate) >= min_keep_bytes and (utf8_len(sliced) - utf8_len(candidate)) <= 80:
            return candidate

    # Otherwise skip past a partial leading ASCII word within the first 24 bytes
    if sliced[0].isascii() and sliced[0].isalnum() and prev_ch.isascii() and prev_ch.isalnum():
        sp_candidates = [pos for pos in (sliced.find(" "), sliced.find("\t")) if pos >= 0]
        if sp_candidates:
            sp_pos = min(sp_candidates)
            candidate = sliced[sp_pos + 1 :]
            if utf8_len(candidate) >= min_keep_bytes and (utf8_len(sliced) - utf8_len(candidate)) <= 24:
                return candidate

    return sliced


def truncate_head_utf8(text: str, max_bytes: int, suffix: str) -> tuple[str, bool]:
    """Truncate text keeping the head and appending suffix within max_bytes.

    Returns (result_text, was_truncated). Uses CommonMark fence tracking to close
    any unclosed fenced code block with the exact matching fence delimiter.
    """
    text = normalize_newlines(text)
    if utf8_len(text) <= max_bytes:
        return text, False

    suffix_bytes = utf8_len(suffix)
    if max_bytes <= suffix_bytes:
        return slice_head_utf8(suffix, max_bytes), True

    body_limit = max_bytes - suffix_bytes
    raw_body = slice_head_utf8(text, body_limit)
    body = _snap_head_boundary(text, raw_body).rstrip("\n")

    open_fence = compute_open_fence(body)
    if open_fence is not None:
        closing = f"\n{open_fence.closing_line}"
        adjusted_limit = max_bytes - suffix_bytes - utf8_len(closing)
        if adjusted_limit > 0:
            raw_body = slice_head_utf8(text, adjusted_limit)
            body = _snap_head_boundary(text, raw_body).rstrip("\n")
            open_fence = compute_open_fence(body)
            if open_fence is not None:
                closing = f"\n{open_fence.closing_line}"
                if utf8_len(body) + utf8_len(closing) + suffix_bytes <= max_bytes:
                    body = f"{body}{closing}"
                else:
                    body = slice_head_utf8(
                        body, max(0, max_bytes - suffix_bytes - utf8_len(closing))
                    ).rstrip("\n")
                    if compute_open_fence(body) is not None:
                        body = f"{body}{closing}"
        else:
            body = ""

    result = f"{body}{suffix}"
    if utf8_len(result) > max_bytes:
        overflow = utf8_len(result) - max_bytes
        body = slice_head_utf8(body, max(0, utf8_len(body) - overflow))
        result = f"{body}{suffix}"
    return result, True


def truncate_tail_utf8(text: str, max_bytes: int, prefix: str) -> tuple[str, bool]:
    """Truncate text keeping the tail and prepending prefix within max_bytes.

    Returns (result_text, was_truncated). Computes the exact CommonMark fence state
    of the discarded prefix so cutting into a fenced code block restores the matching
    opening fence (including language tag when space allows).
    """
    text = normalize_newlines(text)
    if utf8_len(text) <= max_bytes:
        return text, False

    prefix_bytes = utf8_len(prefix)
    if max_bytes <= prefix_bytes:
        return slice_head_utf8(prefix, max_bytes), True

    def _build_tail_body(limit: int) -> tuple[str, OpenFence | None]:
        raw_tail = slice_tail_utf8(text, limit)
        snapped = _snap_tail_boundary(text, raw_tail)
        stripped = snapped.lstrip("\n")
        cut_offset = len(text) - len(stripped)
        discarded = text[:cut_offset]
        # Only inspect complete lines before the cut offset (if cut landed mid-line,
        # the fence state entering the tail is the state before that cut point).
        prefix_fence = compute_open_fence(discarded)
        return stripped, prefix_fence

    body_limit = max_bytes - prefix_bytes
    body, open_from_prefix = _build_tail_body(body_limit)

    if open_from_prefix is not None:
        opening = f"{open_from_prefix.opening_line}\n"
        # Fall back to bare fence without info string if info string is long
        if utf8_len(opening) > max(16, body_limit // 3):
            opening = f"{open_from_prefix.closing_line}\n"
        adjusted_limit = max_bytes - prefix_bytes - utf8_len(opening)
        if adjusted_limit > 0:
            body, open_from_prefix = _build_tail_body(adjusted_limit)
            if open_from_prefix is not None:
                opening = f"{open_from_prefix.opening_line}\n"
                if utf8_len(opening) + utf8_len(body) + prefix_bytes > max_bytes:
                    opening = f"{open_from_prefix.closing_line}\n"
                if utf8_len(opening) + utf8_len(body) + prefix_bytes <= max_bytes:
                    body = f"{opening}{body}"
        else:
            body = ""

    # If the tail itself still ends with an unclosed fence (e.g. source text had one), close it
    trailing_fence = compute_open_fence(body)
    if trailing_fence is not None:
        closing = f"\n{trailing_fence.closing_line}"
        if utf8_len(prefix) + utf8_len(body) + utf8_len(closing) <= max_bytes:
            body = f"{body}{closing}"

    result = f"{prefix}{body}"
    if utf8_len(result) > max_bytes:
        overflow = utf8_len(result) - max_bytes
        body = slice_tail_utf8(body, max(0, utf8_len(body) - overflow))
        result = f"{prefix}{body}"
    return result, True
