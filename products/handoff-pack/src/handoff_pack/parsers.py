"""Multi-format session export parsers (JSON, JSONL, structured Markdown) with file/tool extraction."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .models import SessionParseError, SessionRecord, Turn
from .utf8_budget import OpenFence, normalize_newlines, step_fence_state

SUPPORTED_FORMATS = ("auto", "json", "jsonl", "md")

_ROLE_WORDS = r"user|human|assistant|model|ai|codex|claude|用户|助手"
_MD_TURN_HEADING_RE = re.compile(r"^#{1,6}\s+(?:turn\s+\d+|第\s*\d+\s*轮)\b.*$", re.IGNORECASE)
_MD_HEADING_ROLE_RE = re.compile(
    rf"^#{{1,6}}\s+({_ROLE_WORDS})(?:\s*\([^)]*\))?\s*[:：]?\s*$",
    re.IGNORECASE,
)
_MD_BOLD_ROLE_RE = re.compile(
    rf"^\*\*({_ROLE_WORDS})\*\*\s*[:：]?\s*(.*)$",
    re.IGNORECASE,
)
_MD_COLON_ROLE_RE = re.compile(
    rf"^({_ROLE_WORDS})\s*[:：]\s*(.*)$",
    re.IGNORECASE,
)
_AIDER_STARTED_RE = re.compile(r"^#\s+aider\s+chat\s+started\b", re.IGNORECASE)
_AIDER_PROMPT_RE = re.compile(r"^####\s+(.+)$")

_ERROR_SIGNAL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"\b(?:Traceback|AssertionError|TypeError|ValueError|KeyError|AttributeError|"
        r"ModuleNotFoundError|ImportError|SyntaxError|RuntimeError|TimeoutError|"
        r"ConnectionError|FileNotFoundError|PermissionError|IndexError|ZeroDivisionError)\b"
    ),
    re.compile(r"\berror\[E\d+\]"),
    re.compile(r"\bpanic:"),
    re.compile(r"\bHTTP\s+[45]\d\d\b", re.IGNORECASE),
    re.compile(r"\bexit\s+code\s+[1-9]\d*\b", re.IGNORECASE),
    re.compile(r"\bFAILED\b"),
)

_SKIP_TOP_EVENT_TYPES = frozenset(
    {
        "progress",
        "system",
        "summary",
        "file-history-snapshot",
        "queue-operation",
        "session_meta",
        "turn_context",
        "tool_result",
    }
)

_BOILERPLATE_XML_RE = re.compile(
    r"^\s*<(environment_context|permissions instructions|collaboration_mode|turn_aborted)\b[^>]*>[\s\S]*</\1>\s*$",
    re.IGNORECASE,
)

_TOOL_PATH_KEYS = (
    "file_path",
    "path",
    "target_file",
    "TargetFile",
    "AbsolutePath",
    "Path",
    "filename",
    "file",
)

_CODE_EXTS = (
    "py|ts|tsx|js|jsx|mjs|cjs|go|rs|java|kt|c|cc|cpp|h|hpp|cs|rb|php|swift|scala|"
    "md|markdown|mdc|json|jsonl|yaml|yml|toml|ini|cfg|env|sql|sh|bash|zsh|ps1|bat|cmd|"
    "html|css|scss|less|vue|svelte|xml|txt|lock|proto|graphql|tf|hcl"
)
_URL_RE = re.compile(r"https?://[^\s)\]>'\"]+", re.IGNORECASE)
_PATH_WITH_SEP_RE = re.compile(
    rf"(?<![A-Za-z0-9_:@/\\])((?:\.{1,2}[/\\]|[A-Za-z]:[/\\]|/)?[A-Za-z0-9_.-]+(?:[/\\][A-Za-z0-9_.-]+)+\.(?:{_CODE_EXTS}))(?![A-Za-z0-9_])",
    re.IGNORECASE,
)
_ROOT_FILENAME_RE = re.compile(
    r"(?<![A-Za-z0-9_./\\-])("
    r"pyproject\.toml|package\.json|package-lock\.json|pnpm-lock\.yaml|Cargo\.toml|Cargo\.lock|"
    r"go\.mod|go\.sum|Dockerfile|Makefile|README\.md|CLAUDE\.md|AGENTS\.md|HANDOFF\.md|"
    r"requirements\.txt|tsconfig\.json|docker-compose\.ya?ml|\.gitignore|\.env(?:\.example)?"
    r")(?![A-Za-z0-9_./\\-])"
)
_SIMPLE_FILE_RE = re.compile(
    rf"(?<![A-Za-z0-9_./\\-])([A-Za-z0-9_-]+\.(?:{_CODE_EXTS}))(?![A-Za-z0-9_./\\-])",
    re.IGNORECASE,
)
_NON_FILE_SIMPLE_NAMES = frozenset(
    {
        "node.js",
        "next.js",
        "vue.js",
        "react.js",
        "express.js",
        "e.g",
        "i.e",
    }
)


def _dedupe_preserve(items: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return tuple(out)


def _normalize_file_ref(raw: str) -> str:
    cleaned = raw.strip().strip("`'\"()[]<>,;:")
    cleaned = cleaned.replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def extract_file_paths(text: str) -> tuple[str, ...]:
    """Deterministically extract code/config file path references from text."""
    if not text:
        return ()
    # Strip URLs first so URL path segments are never mistaken for local files
    scrubbed = _URL_RE.sub(" ", normalize_newlines(text))
    found: list[str] = []

    for m in _PATH_WITH_SEP_RE.finditer(scrubbed):
        norm = _normalize_file_ref(m.group(1))
        if norm:
            found.append(norm)

    for m in _ROOT_FILENAME_RE.finditer(scrubbed):
        norm = _normalize_file_ref(m.group(1))
        if norm:
            found.append(norm)

    # Also catch explicit backticked standalone filenames like `errors.py` or `settings.toml`
    for bt in re.finditer(r"`([^`\n]{2,80})`", scrubbed):
        inner = bt.group(1).strip()
        if "/" not in inner and "\\" not in inner:
            sm = _SIMPLE_FILE_RE.fullmatch(inner)
            if sm and inner.lower() not in _NON_FILE_SIMPLE_NAMES:
                found.append(_normalize_file_ref(sm.group(1)))

    return _dedupe_preserve(found)


def _extract_tool_target_path(tool_input: Any) -> str | None:
    if isinstance(tool_input, str):
        stripped = tool_input.strip()
        if stripped.startswith("{"):
            try:
                tool_input = json.loads(stripped)
            except json.JSONDecodeError:
                return None
        else:
            return None

    if not isinstance(tool_input, dict):
        return None

    for key in _TOOL_PATH_KEYS:
        val = tool_input.get(key)
        if isinstance(val, str) and val.strip():
            return _normalize_file_ref(val)
    return None


def _format_tool_action(name: str, target_path: str | None) -> str:
    clean_name = re.sub(r"\s+", "_", name.strip()).replace("`", "'")
    if not clean_name:
        return ""
    if target_path:
        display_path = target_path.replace("`", "'")
        if len(display_path) > 48:
            parts = display_path.split("/")
            display_path = "/".join(parts[-2:]) if len(parts) >= 2 else display_path[-48:]
        return f"{clean_name}({display_path})"
    return clean_name


def _extract_text_and_tools(content: Any) -> tuple[str, list[str], list[str]]:
    """Extract plain text, compact tool actions, and tool-referenced file paths.

    Tool result outputs are intentionally ignored (Tool-Result Clearing).
    """
    if content is None:
        return "", [], []
    if isinstance(content, str):
        return normalize_newlines(content).strip(), [], []

    tools: list[str] = []
    files: list[str] = []

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                text = normalize_newlines(item).strip()
                if text:
                    parts.append(text)
            elif isinstance(item, dict):
                block_type = str(item.get("type", "")).lower()
                if block_type in {"tool_use", "function_call", "custom_tool_call"}:
                    name = str(item.get("name", "")).strip()
                    target = _extract_tool_target_path(
                        item.get("input", item.get("arguments"))
                    )
                    if target:
                        files.append(target)
                    action = _format_tool_action(name, target)
                    if action:
                        tools.append(action)
                    continue
                if block_type in {"tool_result", "thinking", "reasoning"}:
                    continue
                if "text" in item and isinstance(item["text"], str):
                    text = normalize_newlines(item["text"]).strip()
                    if text:
                        parts.append(text)
                elif "content" in item:
                    nested_text, nested_tools, nested_files = _extract_text_and_tools(
                        item["content"]
                    )
                    if nested_text:
                        parts.append(nested_text)
                    tools.extend(nested_tools)
                    files.extend(nested_files)
        return "\n\n".join(parts).strip(), tools, files

    if isinstance(content, dict):
        for key in ("text", "content", "value", "message"):
            if key in content:
                return _extract_text_and_tools(content[key])
    return "", [], []


def _extract_text(content: Any) -> str:
    text, _, _ = _extract_text_and_tools(content)
    return text


def _normalize_role(raw_role: Any) -> str | None:
    if not isinstance(raw_role, str):
        return None
    role = raw_role.strip().lower()
    if role in {"user", "human", "用户"}:
        return "user"
    if role in {"assistant", "model", "ai", "codex", "claude", "助手"}:
        return "assistant"
    return None


def _is_pure_boilerplate_user_msg(text: str) -> bool:
    """Detect injected Codex/CLI environment XML wrappers that are not user prompts."""
    return bool(_BOILERPLATE_XML_RE.match(text))


def extract_error_signals(text: str, max_signals: int = 2) -> tuple[str, ...]:
    """Deterministically extract compact failure/exception tokens from text."""
    if not text:
        return ()
    found: list[str] = []
    seen: set[str] = set()
    for pat in _ERROR_SIGNAL_PATTERNS:
        for m in pat.finditer(text):
            token = re.sub(r"\s+", " ", m.group(0)).strip()
            key = token.lower()
            if token and key not in seen:
                seen.add(key)
                found.append(token)
                if len(found) >= max_signals:
                    return tuple(found)
    return tuple(found)


def _build_turn(
    index: int,
    user: str,
    assistant: str,
    timestamp: str | None,
    tools: list[str],
    tool_files: list[str],
    source_line: int | None = None,
) -> Turn:
    all_files = list(tool_files)
    all_files.extend(extract_file_paths(user))
    all_files.extend(extract_file_paths(assistant))
    signals = extract_error_signals(f"{user}\n{assistant}")
    return Turn(
        index=index,
        user=user,
        assistant=assistant,
        timestamp=timestamp,
        tools=_dedupe_preserve(tools),
        files=_dedupe_preserve(all_files),
        source_line=source_line,
        signals=signals,
    )


def _turns_from_explicit_list(items: list[Any]) -> list[Turn]:
    turns: list[Turn] = []
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            raise SessionParseError(f"Turn entry #{idx} must be a JSON object.")
        user_text, u_tools, u_files = _extract_text_and_tools(item.get("user"))
        assistant_text, a_tools, a_files = _extract_text_and_tools(item.get("assistant"))
        explicit_tools = item.get("tools")
        extra_tools = [str(t).strip() for t in explicit_tools if str(t).strip()] if isinstance(explicit_tools, list) else []
        explicit_files = item.get("files")
        extra_files = [_normalize_file_ref(str(f)) for f in explicit_files if str(f).strip()] if isinstance(explicit_files, list) else []

        if not user_text and not assistant_text and not extra_tools:
            continue
        timestamp = item.get("timestamp")
        ts_str = str(timestamp) if timestamp is not None else None
        turns.append(
            _build_turn(
                index=len(turns) + 1,
                user=user_text,
                assistant=assistant_text,
                timestamp=ts_str,
                tools=[*u_tools, *a_tools, *extra_tools],
                tool_files=[*u_files, *a_files, *extra_files],
            )
        )
    return turns


# (role, text, timestamp, tools, tool_files, source_line)
_MsgTuple = tuple[str, str, str | None, list[str], list[str], int | None]


def _turns_from_messages(messages: list[_MsgTuple]) -> list[Turn]:
    has_non_boilerplate_user = any(
        role == "user" and text and not _is_pure_boilerplate_user_msg(text)
        for role, text, _, _, _, _ in messages
    )
    if has_non_boilerplate_user:
        messages = [
            msg
            for msg in messages
            if not (msg[0] == "user" and _is_pure_boilerplate_user_msg(msg[1]))
        ]

    has_any_user = any(role == "user" and text for role, text, _, _, _, _ in messages)
    if has_any_user:
        first_user_idx = next(
            i for i, (role, text, _, _, _, _) in enumerate(messages) if role == "user" and text
        )
        messages = messages[first_user_idx:]

    turns: list[Turn] = []
    current_user: list[str] = []
    current_assistant: list[str] = []
    current_tools: list[str] = []
    current_files: list[str] = []
    current_ts: str | None = None
    current_line: int | None = None

    def flush() -> None:
        nonlocal current_user, current_assistant, current_tools, current_files, current_ts, current_line
        if current_user or current_assistant:
            turns.append(
                _build_turn(
                    index=len(turns) + 1,
                    user="\n\n".join(current_user).strip(),
                    assistant="\n\n".join(current_assistant).strip(),
                    timestamp=current_ts,
                    tools=current_tools,
                    tool_files=current_files,
                    source_line=current_line,
                )
            )
            current_user = []
            current_assistant = []
            current_tools = []
            current_files = []
            current_ts = None
            current_line = None

    for role, text, ts, tools, files, line_no in messages:
        if not text and not tools:
            continue
        if role == "user":
            if current_assistant or current_tools:
                flush()
            if current_ts is None and ts is not None:
                current_ts = ts
            if current_line is None and line_no is not None:
                current_line = line_no
            if text:
                current_user.append(text)
            current_tools.extend(tools)
            current_files.extend(files)
        elif role == "assistant":
            if text:
                current_assistant.append(text)
            current_tools.extend(tools)
            current_files.extend(files)
            if current_ts is None and ts is not None:
                current_ts = ts
            if current_line is None and line_no is not None:
                current_line = line_no

    flush()
    return turns


def _is_meta_or_sidechain(obj: dict[str, Any]) -> bool:
    if obj.get("isMeta") is True or obj.get("is_meta") is True:
        return True
    if obj.get("isSidechain") is True or obj.get("is_sidechain") is True:
        return True
    obj_type = obj.get("type")
    if isinstance(obj_type, str) and obj_type.strip().lower() in _SKIP_TOP_EVENT_TYPES:
        return True
    return False


def _extract_raw_content(obj: dict[str, Any]) -> Any:
    for key in ("content", "parts", "text"):
        if key in obj and obj[key] is not None:
            return obj[key]
    return None


def _extract_message_from_obj(
    obj: dict[str, Any],
    source_line: int | None = None,
) -> _MsgTuple | None:
    """Extract (role, text, timestamp, tools, tool_files, source_line) from a message-like JSON object."""
    if _is_meta_or_sidechain(obj):
        return None

    ts = obj.get("timestamp") or obj.get("created_at")
    ts_str = str(ts) if ts is not None else None

    # Codex function_call / custom_tool_call item
    obj_type_lower = str(obj.get("type", "")).strip().lower()
    if obj_type_lower in {"function_call", "custom_tool_call", "tool_use"} and obj.get("name"):
        target = _extract_tool_target_path(obj.get("input", obj.get("arguments")))
        action = _format_tool_action(str(obj["name"]), target)
        if action:
            return "assistant", "", ts_str, [action], ([target] if target else []), source_line
        return None

    # Direct message object
    raw_role = obj.get("role") or obj.get("author") or obj.get("sender")
    role = _normalize_role(raw_role)
    if role is not None:
        text, tools, files = _extract_text_and_tools(_extract_raw_content(obj))
        if text or tools:
            return role, text, ts_str, tools, files, source_line
        return None

    # Wrapped message object (Claude Code / Codex response_item JSONL exports)
    for wrapper_key in ("message", "payload", "data", "item"):
        nested = obj.get(wrapper_key)
        if isinstance(nested, dict):
            extracted = _extract_message_from_obj(nested, source_line=source_line)
            if extracted is not None:
                n_role, n_text, n_ts, n_tools, n_files, n_line = extracted
                return n_role, n_text, n_ts or ts_str, n_tools, n_files, n_line

    # Event-type role shortcut: {"type": "user", "text": "..."}
    type_role = _normalize_role(obj.get("type"))
    if type_role is not None:
        text, tools, files = _extract_text_and_tools(_extract_raw_content(obj))
        if text or tools:
            return type_role, text, ts_str, tools, files, source_line

    return None


def _extract_codex_event_msg(
    obj: dict[str, Any],
    source_line: int | None = None,
) -> _MsgTuple | None:
    """Fallback extractor for Codex `event_msg` (`user_message`/`agent_message`) logs."""
    if obj.get("type") != "event_msg":
        return None
    payload = obj.get("payload")
    if not isinstance(payload, dict):
        return None
    p_type = str(payload.get("type", "")).strip().lower()
    if p_type == "user_message":
        role = "user"
    elif p_type in {"agent_message", "assistant_message"}:
        role = "assistant"
    else:
        return None
    text = _extract_text(payload.get("message", payload.get("text")))
    if not text:
        return None
    ts = obj.get("timestamp")
    return role, text, str(ts) if ts is not None else None, [], [], source_line


def _extract_cline_ui_msg(
    obj: dict[str, Any],
    source_line: int | None = None,
) -> _MsgTuple | None:
    """Fallback extractor for Cline `ui_messages.json` (`type`: `say`/`ask`) items."""
    msg_type = str(obj.get("type", "")).strip().lower()
    if msg_type not in {"say", "ask"}:
        return None
    text = _extract_text(obj.get("text"))
    if not text:
        return None
    ts = obj.get("ts") or obj.get("timestamp")
    ts_str = str(ts) if ts is not None else None

    if msg_type == "ask":
        ask_kind = str(obj.get("ask", "")).strip().lower()
        if ask_kind in {"", "user_feedback", "followup", "command", "task"}:
            return "user", text, ts_str, [], [], source_line
        return None

    say_kind = str(obj.get("say", "")).strip().lower()
    if say_kind in {"user_feedback", "user_feedback_diff"}:
        return "user", text, ts_str, [], [], source_line
    if say_kind in {"", "text", "completion_result"}:
        return "assistant", text, ts_str, [], [], source_line
    return None


def _parse_json_text(raw_text: str) -> list[Turn]:
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise SessionParseError(f"Invalid JSON syntax: {exc}") from exc

    if isinstance(data, dict):
        if isinstance(data.get("turns"), list):
            return _turns_from_explicit_list(data["turns"])
        for msg_key in ("messages", "contents", "history", "conversation", "events", "items"):
            if isinstance(data.get(msg_key), list):
                return _parse_object_list(data[msg_key])
        raise SessionParseError(
            "JSON object must contain a 'turns', 'messages', 'contents', or 'history' list."
        )

    if isinstance(data, list):
        return _parse_object_list(data)

    raise SessionParseError("JSON root must be an object or array.")


def _parse_object_list(
    items: list[Any],
    line_numbers: list[int] | None = None,
) -> list[Turn]:
    if not items:
        return []
    first_dict = next((x for x in items if isinstance(x, dict)), None)
    if first_dict is None:
        raise SessionParseError("Session list does not contain JSON objects.")

    if "user" in first_dict or "assistant" in first_dict:
        return _turns_from_explicit_list(items)

    messages: list[_MsgTuple] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        src_line = line_numbers[idx] if line_numbers is not None else None
        extracted = _extract_message_from_obj(item, source_line=src_line)
        if extracted is not None:
            messages.append(extracted)

    if messages:
        return _turns_from_messages(messages)

    event_messages: list[_MsgTuple] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        src_line = line_numbers[idx] if line_numbers is not None else None
        extracted = _extract_codex_event_msg(item, source_line=src_line)
        if extracted is not None:
            event_messages.append(extracted)
    if event_messages:
        return _turns_from_messages(event_messages)

    cline_messages: list[_MsgTuple] = []
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        src_line = line_numbers[idx] if line_numbers is not None else None
        extracted = _extract_cline_ui_msg(item, source_line=src_line)
        if extracted is not None:
            cline_messages.append(extracted)
    return _turns_from_messages(cline_messages)


def _parse_jsonl_text(raw_text: str) -> list[Turn]:
    objects: list[dict[str, Any]] = []
    line_numbers: list[int] = []
    for line_no, raw_line in enumerate(normalize_newlines(raw_text).split("\n"), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SessionParseError(f"Invalid JSONL at line {line_no}: {exc}") from exc
        if isinstance(obj, dict):
            objects.append(obj)
            line_numbers.append(line_no)
    return _parse_object_list(objects, line_numbers=line_numbers)


def _match_md_role_line(stripped: str) -> tuple[str, str] | None:
    """Match an explicit Markdown role heading/label without misfiring on prose."""
    m = _MD_HEADING_ROLE_RE.match(stripped)
    if m:
        role = _normalize_role(m.group(1))
        if role is not None:
            return role, ""

    m = _MD_BOLD_ROLE_RE.match(stripped)
    if m:
        role = _normalize_role(m.group(1))
        if role is not None:
            return role, m.group(2).strip()

    m = _MD_COLON_ROLE_RE.match(stripped)
    if m:
        role = _normalize_role(m.group(1))
        if role is not None:
            return role, m.group(2).strip()

    return None


def _looks_like_aider_markdown(lines: list[str]) -> bool:
    """Detect Aider `.aider.chat.history.md` safely without colliding with standard transcripts."""
    has_aider_header = False
    has_h4_prompt = False
    has_standard_role = False
    open_fence: OpenFence | None = None

    for line in lines:
        next_fence = step_fence_state(line, open_fence)
        if next_fence != open_fence or open_fence is not None:
            open_fence = next_fence
            continue
        stripped = line.strip()
        if _AIDER_STARTED_RE.match(stripped):
            has_aider_header = True
        if _MD_TURN_HEADING_RE.match(stripped) or _MD_HEADING_ROLE_RE.match(stripped):
            has_standard_role = True
        m_h4 = _AIDER_PROMPT_RE.match(stripped)
        if m_h4 and _normalize_role(m_h4.group(1).rstrip(":：")) is None:
            has_h4_prompt = True

    return has_aider_header or (has_h4_prompt and not has_standard_role)


def _parse_aider_markdown(lines: list[str]) -> list[Turn]:
    messages: list[_MsgTuple] = []
    current_assistant: list[str] = []
    assistant_line: int | None = None
    open_fence: OpenFence | None = None

    def flush_assistant() -> None:
        nonlocal current_assistant, assistant_line
        body = "\n".join(current_assistant).strip()
        if body:
            messages.append(("assistant", body, None, [], [], assistant_line))
        current_assistant = []
        assistant_line = None

    for line_no, line in enumerate(lines, start=1):
        next_fence = step_fence_state(line, open_fence)
        if next_fence != open_fence or open_fence is not None:
            open_fence = next_fence
            if messages:
                current_assistant.append(line)
            continue

        stripped = line.strip()
        if _AIDER_STARTED_RE.match(stripped):
            flush_assistant()
            continue

        m_prompt = _AIDER_PROMPT_RE.match(stripped)
        if m_prompt:
            flush_assistant()
            prompt_text = m_prompt.group(1).strip()
            if prompt_text:
                messages.append(("user", prompt_text, None, [], [], line_no))
            continue

        if messages:
            if assistant_line is None and stripped:
                assistant_line = line_no
            current_assistant.append(line)

    flush_assistant()
    return _turns_from_messages(messages)


def _parse_markdown_text(raw_text: str) -> list[Turn]:
    lines = normalize_newlines(raw_text).split("\n")
    if _looks_like_aider_markdown(lines):
        return _parse_aider_markdown(lines)

    messages: list[_MsgTuple] = []
    current_role: str | None = None
    current_start_line: int | None = None
    buffer: list[str] = []
    open_fence: OpenFence | None = None

    def flush_msg() -> None:
        nonlocal buffer
        if current_role is not None:
            body = "\n".join(buffer).strip()
            if body:
                messages.append((current_role, body, None, [], [], current_start_line))
        buffer = []

    for line_no, line in enumerate(lines, start=1):
        next_fence = step_fence_state(line, open_fence)
        if next_fence != open_fence or open_fence is not None:
            open_fence = next_fence
            if current_role is not None:
                buffer.append(line)
            continue

        stripped = line.strip()
        if _MD_TURN_HEADING_RE.match(stripped):
            flush_msg()
            current_role = None
            current_start_line = None
            continue

        role_hit = _match_md_role_line(stripped)
        if role_hit is not None:
            new_role, remainder = role_hit
            flush_msg()
            current_role = new_role
            current_start_line = line_no
            if remainder:
                buffer.append(remainder)
            continue

        if current_role is not None:
            buffer.append(line)

    flush_msg()
    return _turns_from_messages(messages)


def detect_format(
    path: Path | None,
    raw_text: str,
    explicit_format: str = "auto",
) -> str:
    """Detect input session format from explicit flag, extension, or content."""
    fmt = explicit_format.lower()
    if fmt not in SUPPORTED_FORMATS:
        raise SessionParseError(
            f"Unsupported format '{explicit_format}'. Expected one of: {', '.join(SUPPORTED_FORMATS)}."
        )
    if fmt != "auto":
        return fmt

    if path is not None:
        suffix = path.suffix.lower()
        if suffix == ".json":
            return "json"
        if suffix in {".jsonl", ".ndjson"}:
            return "jsonl"
        if suffix in {".md", ".markdown", ".txt"}:
            return "md"

    stripped = raw_text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            json.loads(raw_text)
            return "json"
        except json.JSONDecodeError:
            return "jsonl"
    return "md"


def parse_session_text(
    raw_text: str,
    source_label: str = "<stdin>",
    fmt: str = "auto",
    path_hint: Path | None = None,
) -> SessionRecord:
    """Parse raw UTF-8 session text into a normalized SessionRecord."""
    if raw_text.startswith("\ufeff"):
        raw_text = raw_text.lstrip("\ufeff")

    detected = detect_format(path_hint, raw_text, fmt)
    if detected == "json":
        turns = _parse_json_text(raw_text)
    elif detected == "jsonl":
        turns = _parse_jsonl_text(raw_text)
    else:
        turns = _parse_markdown_text(raw_text)

    if not turns:
        raise SessionParseError(
            f"No conversational turns found in '{source_label}' (format={detected})."
        )

    return SessionRecord(
        turns=tuple(turns),
        source_path=source_label,
        detected_format=detected,
    )


def parse_session_file(path: str | Path, fmt: str = "auto") -> SessionRecord:
    """Read and parse a session export file in read-only mode (BOM-safe UTF-8)."""
    file_path = Path(path)
    if not file_path.exists():
        raise SessionParseError(f"Session file not found: {file_path}")
    if not file_path.is_file():
        raise SessionParseError(f"Session path is not a file: {file_path}")

    try:
        raw_text = file_path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise SessionParseError(f"Failed to read session file '{file_path}': {exc}") from exc

    return parse_session_text(
        raw_text=raw_text,
        source_label=str(file_path),
        fmt=fmt,
        path_hint=file_path,
    )
