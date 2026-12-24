"""Command-line interface for handoff-pack (pack, check, inspect)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Sequence

from . import __version__
from .checker import (
    check_handoff_bytes,
    check_handoff_file,
    check_raw_session_bytes,
    check_raw_session_file,
)
from .config import UserConfig, discover_config
from .models import (
    CheckReport,
    DEFAULT_MAX_BYTES,
    HandoffPackError,
    PackConfig,
    SUPPORTED_OUTPUT_STYLES,
)
from .packer import pack_session
from .parsers import SUPPORTED_FORMATS, parse_session_file, parse_session_text
from .sanitizers import scan_control_tokens, scan_hidden_unicode
from .secrets import ALL_SECRET_RULE_IDS, SECRET_RULES, scan_secrets
from .utf8_budget import estimate_tokens, normalize_newlines, utf8_len


def _configure_utf8_streams() -> None:
    """Prevent Windows cp936/cp1252 console encoding errors on Unicode output."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _validate_ignore_rules(raw_rules: Sequence[str] | None) -> set[str]:
    if not raw_rules:
        return set()
    rules = set(raw_rules)
    unknown = sorted(rules - ALL_SECRET_RULE_IDS)
    if unknown:
        valid_list = ", ".join(sorted(ALL_SECRET_RULE_IDS))
        raise ValueError(
            f"Unknown --ignore-rule value(s): {', '.join(unknown)}. Valid rule IDs: {valid_list}"
        )
    return rules


def _merge_unique(first: Sequence[str], second: Sequence[str] | None) -> tuple[str, ...]:
    seen: set[str] = set()
    out: list[str] = []
    for item in [*first, *(second or ())]:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return tuple(out)


def _format_report_text(report: CheckReport, strict: bool) -> str:
    passed = report.passed_with_strict(strict)
    status = "PASS" if passed else "FAIL"
    checks_summary = ", ".join(f"{k}={v}" for k, v in report.checks.items())
    if report.mode == "raw-session":
        turns_str = str(report.total_turns) if report.total_turns is not None else "unknown"
        lines = [
            f"[{status}] {report.target}",
            f"Mode: raw-session | Turns: {turns_str} | Bytes: {report.actual_bytes}",
            f"Checks: {checks_summary}",
        ]
    else:
        ratio = (report.actual_bytes / report.max_bytes * 100.0) if report.max_bytes > 0 else 0.0
        lines = [
            f"[{status}] {report.target}",
            f"Bytes: {report.actual_bytes} / {report.max_bytes} ({ratio:.1f}%)",
            f"Checks: {checks_summary}",
        ]
    for idx, issue in enumerate(report.issues, start=1):
        loc = f" (line {issue.line})" if issue.line is not None else ""
        lines.append(f"{idx}. [{issue.severity}] {issue.code}{loc}: {issue.message}")
    return "\n".join(lines)


def _format_report_json(report: CheckReport, strict: bool) -> str:
    payload = {
        "passed": report.passed_with_strict(strict),
        "strict": strict,
        "mode": report.mode,
        "target": report.target,
        "total_turns": report.total_turns,
        "actual_bytes": report.actual_bytes,
        "max_bytes": report.max_bytes,
        "declared_max_bytes": report.declared_max_bytes,
        "checks": report.checks,
        "issues": [
            {
                "code": issue.code,
                "severity": issue.severity,
                "message": issue.message,
                "line": issue.line,
                "redacted_match": issue.redacted_match,
            }
            for issue in report.issues
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _cmd_pack(args: argparse.Namespace) -> int:
    cfg, cfg_path = discover_config(
        cwd=args.cwd,
        explicit_path=args.config,
        no_config=args.no_config,
    )
    cfg = cfg or UserConfig()

    source_assistant = args.source_assistant or cfg.source_assistant
    target_assistant = args.target_assistant or cfg.target_assistant
    if not source_assistant:
        raise ValueError("Missing source assistant: pass --from or set 'from' in .handoff-pack.toml.")
    if not target_assistant:
        raise ValueError("Missing target assistant: pass --to or set 'to' in .handoff-pack.toml.")

    max_bytes = (
        args.max_bytes
        if args.max_bytes is not None
        else (cfg.max_bytes if cfg.max_bytes is not None else DEFAULT_MAX_BYTES)
    )
    output_style = (
        args.output_style
        if args.output_style is not None
        else (cfg.output_style if cfg.output_style is not None else "markdown")
    )
    include_tool_names = args.include_tool_names or bool(cfg.include_tool_names)
    include_git = args.include_git or bool(cfg.include_git)
    redact_secrets = args.redact_secrets or bool(cfg.redact_secrets)
    strip_invisible = args.strip_invisible or bool(cfg.strip_invisible)
    sanitize_delimiters = args.sanitize_delimiters or bool(cfg.sanitize_delimiters)
    include_source_path = (
        False
        if args.no_source_path
        else (cfg.include_source_path if cfg.include_source_path is not None else True)
    )

    merged_ignore = _merge_unique(cfg.ignore_rules, args.ignore_rule)
    ignore_rules = _validate_ignore_rules(merged_ignore)
    merged_constraints = _merge_unique(cfg.constraints, args.constraint)
    merged_rejected = _merge_unique(cfg.rejected, args.rejected)

    if args.input != "-" and args.output:
        if Path(args.input).resolve() == Path(args.output).resolve():
            raise HandoffPackError(
                "Refusing to overwrite input session file: --output must differ from --input."
            )

    if args.input == "-":
        raw_stdin = sys.stdin.buffer.read()
        try:
            text_stdin = raw_stdin.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HandoffPackError(f"Failed to decode stdin as UTF-8: {exc}") from exc
        session = parse_session_text(text_stdin, source_label="<stdin>", fmt=args.format)
    else:
        session = parse_session_file(args.input, fmt=args.format)

    config = PackConfig(
        source_assistant=source_assistant,
        target_assistant=target_assistant,
        workspace_cwd=args.cwd,
        max_bytes=max_bytes,
        until_turn=args.until_turn,
        deterministic_time=args.deterministic_time,
        next_goal=args.next_goal,
        include_tool_names=include_tool_names,
        include_git=include_git,
        redact_secrets=redact_secrets,
        ignore_rules=frozenset(ignore_rules),
        output_style=output_style,
        constraints=merged_constraints,
        rejected=merged_rejected,
        strip_invisible=strip_invisible,
        sanitize_delimiters=sanitize_delimiters,
        include_source_path=include_source_path,
    )
    result = pack_session(session, config)

    output_target = "<dry-run>" if args.dry_run else "<stdout>"
    if not args.dry_run:
        if args.output:
            out_path = Path(args.output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(result.markdown.encode("utf-8"))
            output_target = str(out_path)
        else:
            sys.stdout.buffer.write(result.markdown.encode("utf-8"))
            sys.stdout.buffer.flush()

    if not args.quiet or args.dry_run:
        ratio = result.total_bytes / result.max_bytes * 100.0
        mode_tag = "[DRY-RUN]" if args.dry_run else "[PACK]"
        extras: list[str] = [f"est_tokens={result.estimated_tokens}"]
        if result.referenced_files:
            extras.append(f"files={len(result.referenced_files)}")
        if config.redact_secrets:
            extras.append(f"redacted={result.redacted_secret_count}")
        if config.include_git:
            extras.append(f"git={'yes' if result.git_included else 'unavailable'}")
        if result.repo_rules:
            extras.append(f"repo_rules={len(result.repo_rules)}")
        if config.strip_invisible:
            extras.append(f"stripped_invisible={result.stripped_invisible_count}")
        if config.sanitize_delimiters:
            extras.append(f"sanitized_delimiters={result.sanitized_delimiter_count}")
        if cfg_path is not None:
            extras.append(f"config={cfg_path.name}")
        extra_str = " | " + " | ".join(extras)
        summary = (
            f"{mode_tag} {config.source_assistant} -> {config.target_assistant} | "
            f"handoff_turn={result.handoff_turn}/{result.total_turns} | "
            f"kept_recent={list(result.kept_recent_turns)} | "
            f"omitted={len(result.omitted_turns)} | "
            f"truncated={list(result.truncated_turns)}{extra_str} | "
            f"bytes={result.total_bytes}/{result.max_bytes} ({ratio:.1f}%)"
        )
        print(summary, file=sys.stderr)

    if args.check:
        report = check_handoff_bytes(
            raw_bytes=result.markdown.encode("utf-8"),
            target=output_target,
            max_bytes=max_bytes,
            ignore_rules=ignore_rules,
        )
        if not args.quiet or not report.passed_with_strict(args.strict):
            print(_format_report_text(report, strict=args.strict), file=sys.stderr)
        if not report.passed_with_strict(args.strict):
            return 2

    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    if args.list_rules:
        if args.json:
            rules_payload = [
                {"rule_id": r.rule_id, "description": r.description}
                for r in SECRET_RULES
            ]
            print(json.dumps(rules_payload, ensure_ascii=False, indent=2))
        else:
            for rule in SECRET_RULES:
                print(f"{rule.rule_id}: {rule.description}")
        return 0

    if not args.path:
        raise ValueError("Missing required target path (pass a file path, '-', or --list-rules).")

    if args.max_bytes <= 0:
        raise ValueError("max_bytes must be a positive integer.")
    ignore_rules = _validate_ignore_rules(args.ignore_rule)

    if args.raw_session:
        if args.path == "-":
            raw = sys.stdin.buffer.read()
            report = check_raw_session_bytes(
                raw_bytes=raw,
                target="<stdin>",
                fmt=args.format,
                ignore_rules=ignore_rules,
            )
        else:
            report = check_raw_session_file(
                path=args.path,
                fmt=args.format,
                ignore_rules=ignore_rules,
            )
    elif args.path == "-":
        raw = sys.stdin.buffer.read()
        report = check_handoff_bytes(
            raw_bytes=raw,
            target="<stdin>",
            max_bytes=args.max_bytes,
            ignore_rules=ignore_rules,
        )
    else:
        report = check_handoff_file(
            path=args.path,
            max_bytes=args.max_bytes,
            ignore_rules=ignore_rules,
        )

    if args.json:
        print(_format_report_json(report, strict=args.strict))
    else:
        print(_format_report_text(report, strict=args.strict))

    return 0 if report.passed_with_strict(args.strict) else 2


def _cmd_inspect(args: argparse.Namespace) -> int:
    if args.input == "-":
        raw_bytes = sys.stdin.buffer.read()
        try:
            raw_text = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HandoffPackError(f"Failed to decode stdin as UTF-8: {exc}") from exc
        session = parse_session_text(raw_text, source_label="<stdin>", fmt=args.format)
    else:
        session = parse_session_file(args.input, fmt=args.format)
        raw_bytes = Path(args.input).read_bytes()
        raw_text = raw_bytes.decode("utf-8-sig")

    secret_hits = scan_secrets(raw_text)
    unicode_hits = scan_hidden_unicode(raw_text)
    ctrl_hits = scan_control_tokens(raw_text)

    turn_rows = []
    total_turn_bytes = 0
    total_tokens = 0
    for t in session.turns:
        u_bytes = utf8_len(normalize_newlines(t.user))
        a_bytes = utf8_len(normalize_newlines(t.assistant))
        t_tokens = estimate_tokens(f"{t.user}\n{t.assistant}")
        total_turn_bytes += u_bytes + a_bytes
        total_tokens += t_tokens
        turn_rows.append(
            {
                "index": t.index,
                "source_line": t.source_line,
                "user_bytes": u_bytes,
                "assistant_bytes": a_bytes,
                "estimated_tokens": t_tokens,
                "files_count": len(t.files),
                "tools_count": len(t.tools),
                "signals": list(t.signals),
            }
        )

    if args.json:
        payload = {
            "source": session.source_path,
            "detected_format": session.detected_format,
            "raw_bytes": len(raw_bytes),
            "total_turns": len(session.turns),
            "total_turn_bytes": total_turn_bytes,
            "estimated_tokens": total_tokens,
            "security": {
                "secret_hits": len(secret_hits),
                "hidden_unicode_hits": len(unicode_hits),
                "control_token_hits": len(ctrl_hits),
            },
            "turns": turn_rows,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print(f"Source: {session.source_path} (format={session.detected_format}, raw={len(raw_bytes)}B)")
    print(
        f"Turns: {len(session.turns)} | Turn Content: {total_turn_bytes}B | "
        f"Est. Tokens: {total_tokens}"
    )
    print(
        f"Security Audit: secrets={len(secret_hits)}, "
        f"hidden_unicode={len(unicode_hits)}, control_tokens={len(ctrl_hits)}"
    )
    print("")
    print("Turn  Line   UserB   AsstB  EstTok  Files  Tools  Signals")
    for row in turn_rows:
        line_str = f"L{row['source_line']}" if row["source_line"] is not None else "-"
        sigs = ",".join(row["signals"]) if row["signals"] else "-"
        print(
            f"{row['index']:<5} {line_str:<6} {row['user_bytes']:<7} {row['assistant_bytes']:<7} "
            f"{row['estimated_tokens']:<7} {row['files_count']:<6} {row['tools_count']:<6} {sigs}"
        )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="handoff-pack",
        description=(
            "Generate, inspect, and verify deterministic, byte-bounded handoff packs "
            "for cross-coding-assistant session continuation."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    pack_parser = subparsers.add_parser(
        "pack",
        help="Generate a Markdown/MDC/XML-envelope handoff pack from an exported session file.",
    )
    pack_parser.add_argument(
        "--input",
        required=True,
        help="Path to exported session file, or '-' to read from stdin.",
    )
    pack_parser.add_argument(
        "--from",
        dest="source_assistant",
        default=None,
        help="Source coding assistant name (or set 'from' in .handoff-pack.toml).",
    )
    pack_parser.add_argument(
        "--to",
        dest="target_assistant",
        default=None,
        help="Target coding assistant name (or set 'to' in .handoff-pack.toml).",
    )
    pack_parser.add_argument(
        "--cwd",
        default=os.getcwd(),
        help="Working directory path to record in metadata (default: current directory).",
    )
    pack_parser.add_argument(
        "--output",
        help="Output file path (default: write to stdout).",
    )
    pack_parser.add_argument(
        "--max-bytes",
        type=int,
        default=None,
        help=f"Maximum UTF-8 byte size for the handoff pack (default: {DEFAULT_MAX_BYTES}).",
    )
    pack_parser.add_argument(
        "--until-turn",
        type=int,
        default=None,
        help="1-based turn index to hand off at (default: last turn).",
    )
    pack_parser.add_argument(
        "--format",
        choices=SUPPORTED_FORMATS,
        default="auto",
        help="Input session format (default: auto).",
    )
    pack_parser.add_argument(
        "--next-goal",
        default=None,
        help="Explicit next-step goal for the target assistant, separated from historical turns.",
    )
    pack_parser.add_argument(
        "--constraint",
        action="append",
        help="Pinned hard constraint/guardrail to keep at the top of the handoff pack (repeatable).",
    )
    pack_parser.add_argument(
        "--rejected",
        action="append",
        help="Tried and rejected approach to prevent the next assistant from repeating dead ends (repeatable).",
    )
    pack_parser.add_argument(
        "--include-tool-names",
        action="store_true",
        help="Include compact tool action traces without verbose outputs.",
    )
    pack_parser.add_argument(
        "--include-git",
        action="store_true",
        help="Include read-only Git branch, HEAD, and status summary from --cwd if available.",
    )
    pack_parser.add_argument(
        "--redact-secrets",
        action="store_true",
        help="Explicitly replace detected secrets with [REDACTED:<rule_id>] and record count.",
    )
    pack_parser.add_argument(
        "--strip-invisible",
        action="store_true",
        help="Explicitly strip hidden Unicode Tag, BiDi override, and zero-width characters.",
    )
    pack_parser.add_argument(
        "--sanitize-delimiters",
        action="store_true",
        help="Neutralize reserved LLM control delimiters (e.g. <|im_start|>, [INST]) in session text.",
    )
    pack_parser.add_argument(
        "--no-source-path",
        action="store_true",
        help="Omit source_transcript path from metadata for privacy.",
    )
    pack_parser.add_argument(
        "--output-style",
        choices=SUPPORTED_OUTPUT_STYLES,
        default=None,
        help="Output template style: 'markdown', 'cursor-mdc', or 'xml-envelope' (default: markdown).",
    )
    pack_parser.add_argument(
        "--config",
        default=None,
        help="Path to a .handoff-pack.toml config file.",
    )
    pack_parser.add_argument(
        "--no-config",
        action="store_true",
        help="Ignore any .handoff-pack.toml in the workspace.",
    )
    pack_parser.add_argument(
        "--check",
        action="store_true",
        help="Run checker immediately after generating the handoff pack.",
    )
    pack_parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as failures when --check is enabled.",
    )
    pack_parser.add_argument(
        "--ignore-rule",
        action="append",
        help="Secret rule ID to ignore when --check or --redact-secrets is enabled (repeatable).",
    )
    pack_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute packing statistics and optional --check without writing output.",
    )
    pack_parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress non-error summary output on stderr.",
    )
    pack_parser.add_argument(
        "--deterministic-time",
        default=None,
        help="Override generated_at timestamp for deterministic output.",
    )
    pack_parser.set_defaults(func=_cmd_pack)

    check_parser = subparsers.add_parser(
        "check",
        help="Check a handoff pack or raw session for size, structure, injections, and secrets.",
    )
    check_parser.add_argument(
        "path",
        nargs="?",
        default=None,
        help="Path to handoff pack file, or '-' to read from stdin.",
    )
    check_parser.add_argument(
        "--max-bytes",
        type=int,
        default=DEFAULT_MAX_BYTES,
        help=f"Maximum allowed UTF-8 bytes (default: {DEFAULT_MAX_BYTES}).",
    )
    check_parser.add_argument(
        "--json",
        action="store_true",
        help="Output check report as JSON.",
    )
    check_parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as errors (exit code 2).",
    )
    check_parser.add_argument(
        "--ignore-rule",
        action="append",
        help="Secret rule ID to ignore (repeatable).",
    )
    check_parser.add_argument(
        "--list-rules",
        action="store_true",
        help="List all built-in secret detection rule IDs and exit.",
    )
    check_parser.add_argument(
        "--raw-session",
        action="store_true",
        help="Audit a raw exported session file (JSON/JSONL/MD) before packing.",
    )
    check_parser.add_argument(
        "--format",
        choices=SUPPORTED_FORMATS,
        default="auto",
        help="Session format when --raw-session is enabled (default: auto).",
    )
    check_parser.set_defaults(func=_cmd_check)

    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Inspect a session export: per-turn byte sizes, token estimates, signals, and security audit.",
    )
    inspect_parser.add_argument(
        "input",
        help="Path to exported session file, or '-' to read from stdin.",
    )
    inspect_parser.add_argument(
        "--format",
        choices=SUPPORTED_FORMATS,
        default="auto",
        help="Input session format (default: auto).",
    )
    inspect_parser.add_argument(
        "--json",
        action="store_true",
        help="Output inspection summary as JSON.",
    )
    inspect_parser.set_defaults(func=_cmd_inspect)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    _configure_utf8_streams()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (HandoffPackError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
