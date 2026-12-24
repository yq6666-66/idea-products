"""Core immutable data models and custom exceptions for handoff-pack."""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_MAX_BYTES = 16000
SUPPORTED_OUTPUT_STYLES = ("markdown", "cursor-mdc", "xml-envelope")


class HandoffPackError(Exception):
    """Base exception for handoff-pack failures."""


class SessionParseError(HandoffPackError):
    """Raised when an exported session file cannot be parsed into turns."""


class BudgetExceededError(HandoffPackError):
    """Raised when max_bytes is too small to fit even the minimal handoff skeleton."""


@dataclass(frozen=True)
class Turn:
    """A single user/assistant conversational turn (1-indexed)."""

    index: int
    user: str
    assistant: str = ""
    timestamp: str | None = None
    tools: tuple[str, ...] = ()
    files: tuple[str, ...] = ()
    source_line: int | None = None
    signals: tuple[str, ...] = ()


@dataclass(frozen=True)
class SessionRecord:
    """Normalized session export containing ordered turns."""

    turns: tuple[Turn, ...]
    source_path: str
    detected_format: str


@dataclass(frozen=True)
class GitSnapshot:
    """Read-only workspace Git snapshot captured at pack time."""

    branch: str
    short_head: str
    changed_files: tuple[str, ...]
    total_changed_count: int


@dataclass(frozen=True)
class PackConfig:
    """Configuration for deterministic handoff pack generation."""

    source_assistant: str
    target_assistant: str
    workspace_cwd: str
    max_bytes: int = DEFAULT_MAX_BYTES
    until_turn: int | None = None
    deterministic_time: str | None = None
    next_goal: str | None = None
    include_tool_names: bool = False
    include_git: bool = False
    redact_secrets: bool = False
    ignore_rules: frozenset[str] = frozenset()
    output_style: str = "markdown"
    constraints: tuple[str, ...] = ()
    rejected: tuple[str, ...] = ()
    strip_invisible: bool = False
    sanitize_delimiters: bool = False
    include_source_path: bool = True


@dataclass(frozen=True)
class PackResult:
    """Output and metadata of a completed pack operation."""

    markdown: str
    total_bytes: int
    max_bytes: int
    total_turns: int
    handoff_turn: int
    kept_recent_turns: tuple[int, ...]
    omitted_turns: tuple[int, ...]
    truncated_turns: tuple[int, ...]
    turn_1_truncated: bool
    referenced_files: tuple[str, ...] = ()
    redacted_secret_count: int = 0
    git_included: bool = False
    repo_rules: tuple[str, ...] = ()
    stripped_invisible_count: int = 0
    sanitized_delimiter_count: int = 0
    estimated_tokens: int = 0


@dataclass(frozen=True)
class CheckIssue:
    """A single issue reported by the handoff pack checker."""

    code: str
    severity: str  # "ERROR" or "WARN"
    message: str
    line: int | None = None
    redacted_match: str | None = None


@dataclass(frozen=True)
class CheckReport:
    """Aggregated verification report for a handoff pack."""

    target: str
    actual_bytes: int
    max_bytes: int
    declared_max_bytes: int | None
    checks: dict[str, str]
    issues: tuple[CheckIssue, ...]
    mode: str = "handoff-pack"
    total_turns: int | None = None

    @property
    def passed(self) -> bool:
        return not any(issue.severity == "ERROR" for issue in self.issues)

    def passed_with_strict(self, strict: bool) -> bool:
        if strict:
            return len(self.issues) == 0
        return self.passed
