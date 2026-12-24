"""Read-only project configuration loader for `.handoff-pack.toml` via stdlib `tomllib`."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tomllib
from typing import Any

from .models import HandoffPackError, SUPPORTED_OUTPUT_STYLES

DEFAULT_CONFIG_FILENAME = ".handoff-pack.toml"

_ALLOWED_KEYS = frozenset(
    {
        "from",
        "to",
        "max_bytes",
        "output_style",
        "include_tool_names",
        "include_git",
        "redact_secrets",
        "strip_invisible",
        "sanitize_delimiters",
        "include_source_path",
        "constraints",
        "rejected",
        "ignore_rules",
    }
)


@dataclass(frozen=True)
class UserConfig:
    """Validated user defaults loaded from `.handoff-pack.toml`."""

    source_assistant: str | None = None
    target_assistant: str | None = None
    max_bytes: int | None = None
    output_style: str | None = None
    include_tool_names: bool | None = None
    include_git: bool | None = None
    redact_secrets: bool | None = None
    strip_invisible: bool | None = None
    sanitize_delimiters: bool | None = None
    include_source_path: bool | None = None
    constraints: tuple[str, ...] = ()
    rejected: tuple[str, ...] = ()
    ignore_rules: tuple[str, ...] = ()


def _expect_opt_str(data: dict[str, Any], key: str, path: Path) -> str | None:
    if key not in data:
        return None
    val = data[key]
    if not isinstance(val, str):
        raise HandoffPackError(f"Config '{path}': '{key}' must be a string.")
    return val


def _expect_opt_bool(data: dict[str, Any], key: str, path: Path) -> bool | None:
    if key not in data:
        return None
    val = data[key]
    if not isinstance(val, bool):
        raise HandoffPackError(f"Config '{path}': '{key}' must be a boolean.")
    return val


def _expect_str_list(data: dict[str, Any], key: str, path: Path) -> tuple[str, ...]:
    if key not in data:
        return ()
    val = data[key]
    if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
        raise HandoffPackError(f"Config '{path}': '{key}' must be an array of strings.")
    return tuple(val)


def load_config_file(path: str | Path) -> UserConfig:
    """Load and validate a `.handoff-pack.toml` configuration file in read-only mode."""
    cfg_path = Path(path)
    if not cfg_path.exists() or not cfg_path.is_file():
        raise HandoffPackError(f"Config file not found: {cfg_path}")

    try:
        with cfg_path.open("rb") as fh:
            raw = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise HandoffPackError(f"Failed to parse config '{cfg_path}': {exc}") from exc

    unknown = sorted(set(raw.keys()) - _ALLOWED_KEYS)
    if unknown:
        raise HandoffPackError(
            f"Config '{cfg_path}' contains unknown key(s): {', '.join(unknown)}."
        )

    max_bytes: int | None = None
    if "max_bytes" in raw:
        mb = raw["max_bytes"]
        if isinstance(mb, bool) or not isinstance(mb, int) or mb <= 0:
            raise HandoffPackError(f"Config '{cfg_path}': 'max_bytes' must be a positive integer.")
        max_bytes = mb

    output_style = _expect_opt_str(raw, "output_style", cfg_path)
    if output_style is not None and output_style not in SUPPORTED_OUTPUT_STYLES:
        raise HandoffPackError(
            f"Config '{cfg_path}': unsupported output_style '{output_style}'."
        )

    return UserConfig(
        source_assistant=_expect_opt_str(raw, "from", cfg_path),
        target_assistant=_expect_opt_str(raw, "to", cfg_path),
        max_bytes=max_bytes,
        output_style=output_style,
        include_tool_names=_expect_opt_bool(raw, "include_tool_names", cfg_path),
        include_git=_expect_opt_bool(raw, "include_git", cfg_path),
        redact_secrets=_expect_opt_bool(raw, "redact_secrets", cfg_path),
        strip_invisible=_expect_opt_bool(raw, "strip_invisible", cfg_path),
        sanitize_delimiters=_expect_opt_bool(raw, "sanitize_delimiters", cfg_path),
        include_source_path=_expect_opt_bool(raw, "include_source_path", cfg_path),
        constraints=_expect_str_list(raw, "constraints", cfg_path),
        rejected=_expect_str_list(raw, "rejected", cfg_path),
        ignore_rules=_expect_str_list(raw, "ignore_rules", cfg_path),
    )


def discover_config(
    cwd: str | Path,
    explicit_path: str | None = None,
    no_config: bool = False,
) -> tuple[UserConfig | None, Path | None]:
    """Discover `.handoff-pack.toml` in workspace root unless disabled or explicitly overridden."""
    if no_config:
        return None, None
    if explicit_path:
        p = Path(explicit_path)
        return load_config_file(p), p
    candidate = Path(cwd) / DEFAULT_CONFIG_FILENAME
    if candidate.is_file():
        return load_config_file(candidate), candidate
    return None, None
