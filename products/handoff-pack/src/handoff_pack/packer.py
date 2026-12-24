"""Deterministic byte-budgeted handoff pack planner and assembler."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from .git_context import capture_git_snapshot
from .models import (
    BudgetExceededError,
    PackConfig,
    PackResult,
    SUPPORTED_OUTPUT_STYLES,
    SessionRecord,
    Turn,
)
from .renderer import (
    ASSISTANT_TRUNC_PREFIX,
    OMITTED_HEADING,
    RECENT_HEADING,
    TURN_1_HEADING,
    USER_TRUNC_SUFFIX,
    XML_HIST_CLOSE,
    XML_HIST_OPEN,
    build_omitted_prefix_bytes as _build_omitted_prefix_bytes,
    render_constraints_section,
    render_git_section,
    render_goal_section,
    render_header,
    render_omitted_section as _render_omitted_section,
    render_referenced_files_section,
    render_rejected_section,
    render_turn_1_section,
    render_turn_block,
    truncate_turn_block,
)
from .sanitizers import neutralize_control_tokens, strip_hidden_unicode
from .secrets import redact_secrets_in_text
from .utf8_budget import estimate_tokens, normalize_newlines, utf8_len

_MIN_VISIBLE_CONTENT_BYTES = 24
_REPO_RULE_CANDIDATES = (
    "AGENTS.md",
    "CLAUDE.md",
    ".cursorrules",
    ".cursor/rules",
    ".github/copilot-instructions.md",
)

__all__ = [
    "ASSISTANT_TRUNC_PREFIX",
    "OMITTED_HEADING",
    "RECENT_HEADING",
    "TURN_1_HEADING",
    "USER_TRUNC_SUFFIX",
    "_build_omitted_prefix_bytes",
    "_render_omitted_section",
    "pack_session",
]


def _detect_repo_rules(cwd: str) -> tuple[str, ...]:
    """Read-only check for static project instruction files in workspace root."""
    if not cwd or not cwd.strip():
        return ()
    try:
        root = Path(cwd)
        if not root.exists() or not root.is_dir():
            return ()
        return tuple(rel for rel in _REPO_RULE_CANDIDATES if (root / rel).exists())
    except OSError:
        return ()


def _collect_referenced_files(turns: list[Turn]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for turn in turns:
        for path in turn.files:
            clean = path.replace("`", "'").strip()
            if clean and clean not in seen:
                seen.add(clean)
                ordered.append(clean)
    return tuple(ordered)


def _apply_turn_transform(
    turn: Turn,
    fn: Callable[[str], tuple[str, int]],
) -> tuple[Turn, int]:
    total = 0
    u_text, c = fn(turn.user)
    total += c
    a_text, c = fn(turn.assistant)
    total += c

    out_tools: list[str] = []
    for t in turn.tools:
        ct, c = fn(t)
        total += c
        out_tools.append(ct)

    out_files: list[str] = []
    for f in turn.files:
        cf, c = fn(f)
        total += c
        out_files.append(cf)

    return (
        Turn(
            index=turn.index,
            user=u_text,
            assistant=a_text,
            timestamp=turn.timestamp,
            tools=tuple(out_tools),
            files=tuple(out_files),
            source_line=turn.source_line,
            signals=turn.signals,
        ),
        total,
    )


def _apply_pipeline_transform(
    turns: list[Turn],
    next_goal: str | None,
    constraints: tuple[str, ...],
    rejected: tuple[str, ...],
    fn: Callable[[str], tuple[str, int]],
) -> tuple[list[Turn], str | None, tuple[str, ...], tuple[str, ...], int]:
    total = 0
    out_turns: list[Turn] = []
    for t in turns:
        nt, c = _apply_turn_transform(t, fn)
        out_turns.append(nt)
        total += c

    out_goal = next_goal
    if out_goal:
        out_goal, gc = fn(out_goal)
        total += gc

    out_constraints: list[str] = []
    for item in constraints:
        ni, ic = fn(item)
        out_constraints.append(ni)
        total += ic

    out_rejected: list[str] = []
    for item in rejected:
        ni, ic = fn(item)
        out_rejected.append(ni)
        total += ic

    return out_turns, out_goal, tuple(out_constraints), tuple(out_rejected), total


def _assemble_markdown(
    preamble: str,
    history_body: str,
    xml_envelope: bool,
) -> str:
    if xml_envelope:
        body = f"{XML_HIST_OPEN}{history_body.rstrip(chr(10))}\n{XML_HIST_CLOSE}"
        return f"{preamble}{body}".rstrip("\n") + "\n"
    return f"{preamble}{history_body}".rstrip("\n") + "\n"


def _finalize_pack_result(
    final_md: str,
    config: PackConfig,
    total_turns: int,
    handoff_turn: int,
    kept_recent: tuple[int, ...],
    omitted_turns: tuple[int, ...],
    truncated_turns: tuple[int, ...],
    turn_1_truncated: bool,
    referenced_files: tuple[str, ...],
    redacted_secret_count: int,
    git_included: bool,
    repo_rules: tuple[str, ...],
    stripped_invisible_count: int,
    sanitized_delimiter_count: int,
) -> PackResult:
    actual_bytes = utf8_len(final_md)
    if actual_bytes > config.max_bytes:
        raise BudgetExceededError(
            f"Internal budget overflow: generated {actual_bytes} bytes > max_bytes={config.max_bytes}."
        )
    return PackResult(
        markdown=final_md,
        total_bytes=actual_bytes,
        max_bytes=config.max_bytes,
        total_turns=total_turns,
        handoff_turn=handoff_turn,
        kept_recent_turns=kept_recent,
        omitted_turns=omitted_turns,
        truncated_turns=truncated_turns,
        turn_1_truncated=turn_1_truncated,
        referenced_files=referenced_files,
        redacted_secret_count=redacted_secret_count,
        git_included=git_included,
        repo_rules=repo_rules,
        stripped_invisible_count=stripped_invisible_count,
        sanitized_delimiter_count=sanitized_delimiter_count,
        estimated_tokens=estimate_tokens(final_md),
    )


def pack_session(session: SessionRecord, config: PackConfig) -> PackResult:
    """Pack a normalized session into a deterministic UTF-8 byte-bounded handoff document."""
    if config.max_bytes <= 0:
        raise BudgetExceededError("max_bytes must be a positive integer.")
    if not config.source_assistant.strip():
        raise ValueError("source_assistant must not be empty.")
    if not config.target_assistant.strip():
        raise ValueError("target_assistant must not be empty.")
    if config.output_style not in SUPPORTED_OUTPUT_STYLES:
        raise ValueError(
            f"Unsupported output_style '{config.output_style}'. "
            f"Expected one of: {', '.join(SUPPORTED_OUTPUT_STYLES)}."
        )

    total_turns = len(session.turns)
    handoff_turn = config.until_turn if config.until_turn is not None else total_turns
    if handoff_turn < 1 or handoff_turn > total_turns:
        raise ValueError(
            f"until_turn={handoff_turn} is out of range (valid: 1..{total_turns})."
        )

    active_turns = list(session.turns[:handoff_turn])
    next_goal = config.next_goal
    constraints = tuple(c for c in config.constraints if c and c.strip())
    rejected = tuple(r for r in config.rejected if r and r.strip())
    stripped_invisible_count = 0
    sanitized_delimiter_count = 0
    redacted_secret_count = 0

    if config.strip_invisible:
        active_turns, next_goal, constraints, rejected, stripped_invisible_count = (
            _apply_pipeline_transform(
                active_turns, next_goal, constraints, rejected, strip_hidden_unicode
            )
        )

    if config.sanitize_delimiters:
        active_turns, next_goal, constraints, rejected, sanitized_delimiter_count = (
            _apply_pipeline_transform(
                active_turns, next_goal, constraints, rejected, neutralize_control_tokens
            )
        )

    if config.redact_secrets:
        active_turns, next_goal, constraints, rejected, redacted_secret_count = (
            _apply_pipeline_transform(
                active_turns,
                next_goal,
                constraints,
                rejected,
                lambda s: redact_secrets_in_text(s, ignore_rules=config.ignore_rules),
            )
        )

    turn_1 = active_turns[0]
    referenced_files = _collect_referenced_files(active_turns)
    repo_rules = _detect_repo_rules(config.workspace_cwd)
    source_transcript = (
        session.source_path
        if (config.include_source_path and session.source_path and session.source_path != "<stdin>")
        else None
    )

    xml_mode = config.output_style == "xml-envelope"
    xml_overhead = utf8_len(XML_HIST_OPEN) + utf8_len(XML_HIST_CLOSE) if xml_mode else 0

    header = render_header(
        config,
        total_turns=total_turns,
        handoff_turn=handoff_turn,
        redacted_secret_count=redacted_secret_count,
        repo_rules=repo_rules,
        has_constraints=bool(constraints),
        has_rejected=bool(rejected),
        source_transcript=source_transcript,
        stripped_invisible_count=stripped_invisible_count,
        sanitized_delimiter_count=sanitized_delimiter_count,
    )
    header_bytes = utf8_len(header)
    if header_bytes + xml_overhead >= config.max_bytes:
        raise BudgetExceededError(
            f"max_bytes={config.max_bytes} is smaller than required header size ({header_bytes + xml_overhead} bytes)."
        )

    candidates = active_turns[1:]
    omitted_normal_prefix = _build_omitted_prefix_bytes(candidates, compact=False)
    omitted_compact_prefix = _build_omitted_prefix_bytes(candidates, compact=True)
    min_all_omitted_bytes = omitted_compact_prefix[len(candidates)]

    min_viable_t1 = (
        utf8_len(f"{TURN_1_HEADING}\n\n\n\n")
        + min(
            utf8_len(normalize_newlines(turn_1.user).strip() or "(empty user input)"),
            utf8_len(USER_TRUNC_SUFFIX) + _MIN_VISIBLE_CONTENT_BYTES,
        )
    )
    mandatory_min = header_bytes + xml_overhead + min_all_omitted_bytes + min_viable_t1
    if mandatory_min > config.max_bytes:
        raise BudgetExceededError(
            f"max_bytes={config.max_bytes} is too small for {handoff_turn} turns "
            f"(minimum required is {mandatory_min} bytes)."
        )

    surplus_for_optional = config.max_bytes - mandatory_min

    goal_budget = min(surplus_for_optional, max(256, config.max_bytes // 5))
    goal_section = render_goal_section(next_goal, max_bytes=goal_budget)
    surplus_for_optional -= utf8_len(goal_section)

    constraints_budget = min(surplus_for_optional, max(256, config.max_bytes // 5))
    constraints_section = render_constraints_section(constraints, max_bytes=constraints_budget)
    surplus_for_optional -= utf8_len(constraints_section)

    rejected_budget = min(surplus_for_optional, max(256, config.max_bytes // 5))
    rejected_section = render_rejected_section(rejected, max_bytes=rejected_budget)
    surplus_for_optional -= utf8_len(rejected_section)

    git_snapshot = capture_git_snapshot(config.workspace_cwd) if config.include_git else None
    git_section = ""
    if git_snapshot is not None and surplus_for_optional > 256:
        git_cap = min(surplus_for_optional - 128, min(1000, config.max_bytes // 6))
        git_section = render_git_section(git_snapshot, max_bytes=git_cap)
        surplus_for_optional -= utf8_len(git_section)

    ref_files_section = ""
    if referenced_files and surplus_for_optional > 512:
        ref_cap = min(surplus_for_optional - 384, min(600, config.max_bytes // 10))
        ref_files_section = render_referenced_files_section(referenced_files, max_bytes=ref_cap)
        surplus_for_optional -= utf8_len(ref_files_section)

    preamble = (
        header
        + goal_section
        + constraints_section
        + rejected_section
        + git_section
        + ref_files_section
    )
    history_budget = config.max_bytes - utf8_len(preamble) - xml_overhead
    recent_prefix = f"{RECENT_HEADING}\n\n"
    recent_prefix_bytes = utf8_len(recent_prefix)

    # Single-turn session
    if handoff_turn == 1:
        has_reply = bool(normalize_newlines(turn_1.assistant).strip())
        if not has_reply:
            turn_1_sec, t1_trunc = render_turn_1_section(turn_1, history_budget)
            final_md = _assemble_markdown(preamble, turn_1_sec, xml_mode)
            return _finalize_pack_result(
                final_md,
                config,
                total_turns,
                1,
                (),
                (),
                (1,) if t1_trunc else (),
                t1_trunc,
                referenced_files,
                redacted_secret_count,
                bool(git_section),
                repo_rules,
                stripped_invisible_count,
                sanitized_delimiter_count,
            )

        full_t1_sec, _ = render_turn_1_section(turn_1)
        full_reply_block = render_turn_block(
            turn_1, include_user=False, include_tool_names=config.include_tool_names
        )
        if utf8_len(full_t1_sec) + recent_prefix_bytes + utf8_len(full_reply_block) <= history_budget:
            final_md = _assemble_markdown(
                preamble, full_t1_sec + recent_prefix + full_reply_block, xml_mode
            )
            return _finalize_pack_result(
                final_md,
                config,
                total_turns,
                1,
                (1,),
                (),
                (),
                False,
                referenced_files,
                redacted_secret_count,
                bool(git_section),
                repo_rules,
                stripped_invisible_count,
                sanitized_delimiter_count,
            )

        min_t1_needed = (
            utf8_len(f"{TURN_1_HEADING}\n\n\n\n")
            + utf8_len(USER_TRUNC_SUFFIX)
            + _MIN_VISIBLE_CONTENT_BYTES
        )
        t1_budget = min(
            utf8_len(full_t1_sec),
            max(
                min_t1_needed,
                history_budget // 2,
                history_budget - recent_prefix_bytes - utf8_len(full_reply_block),
            ),
        )
        t1_budget = min(t1_budget, history_budget)
        turn_1_sec, t1_trunc = render_turn_1_section(turn_1, t1_budget)
        reply_budget = history_budget - utf8_len(turn_1_sec) - recent_prefix_bytes
        trunc_reply = truncate_turn_block(
            turn_1,
            reply_budget,
            include_user=False,
            include_tool_names=config.include_tool_names,
        )
        if trunc_reply is not None:
            history_body = turn_1_sec + recent_prefix + trunc_reply
            kept_recent: tuple[int, ...] = (1,)
            trunc_turns: tuple[int, ...] = (1,)
        else:
            turn_1_sec, t1_trunc = render_turn_1_section(turn_1, history_budget)
            history_body = turn_1_sec
            kept_recent = ()
            trunc_turns = (1,) if t1_trunc else ()
        return _finalize_pack_result(
            _assemble_markdown(preamble, history_body, xml_mode),
            config,
            total_turns,
            1,
            kept_recent,
            (),
            trunc_turns,
            t1_trunc,
            referenced_files,
            redacted_secret_count,
            bool(git_section),
            repo_rules,
            stripped_invisible_count,
            sanitized_delimiter_count,
        )

    # Multi-turn session (handoff_turn >= 2)
    max_turn_1_budget = history_budget - min_all_omitted_bytes
    turn_1_sec, t1_trunc = render_turn_1_section(turn_1, max_turn_1_budget)
    used_t1_bytes = utf8_len(turn_1_sec)

    selected_blocks_rev: list[tuple[int, str, bool]] = []
    used_recent_bytes = 0
    omitted_count = 0
    use_compact_omitted = False

    for idx in range(len(candidates) - 1, -1, -1):
        turn = candidates[idx]
        is_latest_turn = idx == len(candidates) - 1

        omitted_reserve = omitted_normal_prefix[idx]
        compact_for_step = False
        if used_t1_bytes + recent_prefix_bytes + used_recent_bytes + omitted_reserve > history_budget:
            omitted_reserve = omitted_compact_prefix[idx]
            compact_for_step = True

        avail_for_turn = (
            history_budget
            - used_t1_bytes
            - recent_prefix_bytes
            - used_recent_bytes
            - omitted_reserve
        )
        full_block = render_turn_block(
            turn,
            include_user=True,
            include_tool_names=config.include_tool_names,
        )
        full_block_bytes = utf8_len(full_block)

        if full_block_bytes <= avail_for_turn:
            selected_blocks_rev.append((turn.index, full_block, False))
            used_recent_bytes += full_block_bytes
            use_compact_omitted = compact_for_step
            continue

        trunc_block = truncate_turn_block(
            turn,
            avail_for_turn,
            include_user=True,
            include_tool_names=config.include_tool_names,
        )
        if trunc_block is None and is_latest_turn and idx > 0 and not compact_for_step:
            compact_for_step = True
            omitted_reserve = omitted_compact_prefix[idx]
            avail_for_turn = (
                history_budget
                - used_t1_bytes
                - recent_prefix_bytes
                - used_recent_bytes
                - omitted_reserve
            )
            if full_block_bytes <= avail_for_turn:
                selected_blocks_rev.append((turn.index, full_block, False))
                used_recent_bytes += full_block_bytes
                use_compact_omitted = True
                continue
            trunc_block = truncate_turn_block(
                turn,
                avail_for_turn,
                include_user=True,
                include_tool_names=config.include_tool_names,
            )

        if trunc_block is not None:
            selected_blocks_rev.append((turn.index, trunc_block, True))
            used_recent_bytes += utf8_len(trunc_block)
            omitted_count = idx
            use_compact_omitted = compact_for_step
        else:
            omitted_count = idx + 1
            if (
                used_t1_bytes
                + (recent_prefix_bytes + used_recent_bytes if selected_blocks_rev else 0)
                + omitted_normal_prefix[omitted_count]
                > history_budget
            ):
                use_compact_omitted = True
        break

    omitted_turns = candidates[:omitted_count]
    any_recent_truncated = any(was_trunc for _, _, was_trunc in selected_blocks_rev)
    turn_1_reply_text = normalize_newlines(turn_1.assistant).strip()
    if not omitted_turns and not any_recent_truncated and turn_1_reply_text:
        t1_reply_block = render_turn_block(
            turn_1,
            include_user=False,
            include_tool_names=config.include_tool_names,
        )
        avail_for_t1_reply = history_budget - used_t1_bytes - recent_prefix_bytes - used_recent_bytes
        if utf8_len(t1_reply_block) <= avail_for_t1_reply:
            selected_blocks_rev.append((1, t1_reply_block, False))
            used_recent_bytes += utf8_len(t1_reply_block)
        else:
            trunc_t1_reply = truncate_turn_block(
                turn_1,
                avail_for_t1_reply,
                include_user=False,
                include_tool_names=config.include_tool_names,
            )
            if trunc_t1_reply is not None:
                selected_blocks_rev.append((1, trunc_t1_reply, True))
                used_recent_bytes += utf8_len(trunc_t1_reply)

    selected_blocks = list(reversed(selected_blocks_rev))
    omitted_section = _render_omitted_section(omitted_turns, compact=use_compact_omitted)
    recent_section = (
        recent_prefix + "".join(block for _, block, _ in selected_blocks)
        if selected_blocks
        else ""
    )
    final_md = _assemble_markdown(
        preamble, turn_1_sec + omitted_section + recent_section, xml_mode
    )

    if utf8_len(final_md) > config.max_bytes and omitted_turns and not use_compact_omitted:
        omitted_section = _render_omitted_section(omitted_turns, compact=True)
        final_md = _assemble_markdown(
            preamble, turn_1_sec + omitted_section + recent_section, xml_mode
        )

    kept_recent_indices = tuple(t_idx for t_idx, _, _ in selected_blocks)
    omitted_indices = tuple(t.index for t in omitted_turns)
    truncated_set: list[int] = [1] if t1_trunc else []
    for t_idx, _, was_trunc in selected_blocks:
        if was_trunc and t_idx not in truncated_set:
            truncated_set.append(t_idx)

    return _finalize_pack_result(
        final_md,
        config,
        total_turns,
        handoff_turn,
        kept_recent_indices,
        omitted_indices,
        tuple(truncated_set),
        t1_trunc,
        referenced_files,
        redacted_secret_count,
        bool(git_section),
        repo_rules,
        stripped_invisible_count,
        sanitized_delimiter_count,
    )
