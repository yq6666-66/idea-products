"""Static secret and token scanner with placeholder/code/shell-var filtering and redaction."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
import math
import re

from .utf8_budget import normalize_newlines


@dataclass(frozen=True)
class SecretRule:
    """Single regex-based secret detection rule."""

    rule_id: str
    description: str
    pattern: re.Pattern[str]
    value_group: int = 0
    skip_pure_hex_40: bool = False
    require_secret_like_value: bool = False
    min_entropy: float = 2.8


@dataclass(frozen=True)
class SecretMatch:
    """Redacted secret hit with line number."""

    rule_id: str
    description: str
    line: int
    redacted: str


_PLACEHOLDER_MARKERS = (
    "example",
    "placeholder",
    "your_",
    "your-",
    "changeme",
    "replace_me",
    "replace-me",
    "dummy",
    "redacted",
    "sample",
    "test_key",
    "test-key",
    "fake_",
    "fake-",
    "xxx",
    "***",
)
_COMMON_WEAK_DOC_WORDS = frozenset(
    {
        "password",
        "passwd",
        "secret",
        "token",
        "apikey",
        "api_key",
        "mypass",
        "mypassword",
        "root",
        "admin",
        "postgres",
        "localhost",
    }
)
_HEX40_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_DOTTED_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+$")
_ALL_CAPS_ENV_RE = re.compile(r"^[A-Z][A-Z0-9]*_[A-Z0-9_]+$")
_LOWER_WORDS_RE = re.compile(r"^[a-z]+(?:[_-][a-z]+)+$")
_FILE_PATH_RE = re.compile(
    r"^(?:/|\./|\.\./|~/|[A-Za-z]:[/\\])|\.(?:pem|key|crt|cer|p12|pfx|json|yaml|yml|toml|env|txt|ini|cfg)$",
    re.IGNORECASE,
)

SECRET_RULES: tuple[SecretRule, ...] = (
    SecretRule(
        rule_id="secret_private_key",
        description="PEM/PGP private key block",
        pattern=re.compile(
            r"-----BEGIN (?:[A-Z0-9 ]+ )?(?:PRIVATE KEY|PGP PRIVATE KEY BLOCK)-----"
        ),
    ),
    SecretRule(
        rule_id="secret_anthropic_key",
        description="Anthropic API key",
        pattern=re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b"),
    ),
    SecretRule(
        rule_id="secret_openai_key",
        description="OpenAI API key",
        pattern=re.compile(r"\bsk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{20,}\b"),
    ),
    SecretRule(
        rule_id="secret_google_api_key",
        description="Google API key",
        pattern=re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),
    ),
    SecretRule(
        rule_id="secret_aws_access_key",
        description="AWS access key ID",
        pattern=re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ),
    SecretRule(
        rule_id="secret_github_token",
        description="GitHub personal/OAuth token",
        pattern=re.compile(
            r"\b(?:(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"
        ),
    ),
    SecretRule(
        rule_id="secret_gitlab_token",
        description="GitLab personal access token",
        pattern=re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b"),
    ),
    SecretRule(
        rule_id="secret_slack_token",
        description="Slack token",
        pattern=re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    ),
    SecretRule(
        rule_id="secret_slack_webhook",
        description="Slack incoming webhook URL",
        pattern=re.compile(
            r"https://hooks\.slack\.com/services/T[A-Z0-9]{8,}/B[A-Z0-9]{8,}/[A-Za-z0-9]{16,}"
        ),
    ),
    SecretRule(
        rule_id="secret_discord_webhook",
        description="Discord webhook URL",
        pattern=re.compile(
            r"https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d{16,}/[A-Za-z0-9_-]{30,}"
        ),
    ),
    SecretRule(
        rule_id="secret_stripe_key",
        description="Stripe live key",
        pattern=re.compile(r"\b(?:sk|rk)_live_[A-Za-z0-9]{16,}\b"),
    ),
    SecretRule(
        rule_id="secret_huggingface_token",
        description="Hugging Face access token",
        pattern=re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"),
    ),
    SecretRule(
        rule_id="secret_npm_token",
        description="npm access token",
        pattern=re.compile(r"\bnpm_[A-Za-z0-9]{20,}\b"),
    ),
    SecretRule(
        rule_id="secret_pypi_token",
        description="PyPI API token",
        pattern=re.compile(r"\bpypi-[A-Za-z0-9_-]{20,}\b"),
    ),
    SecretRule(
        rule_id="secret_sendgrid_key",
        description="SendGrid API key",
        pattern=re.compile(r"\bSG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}\b"),
    ),
    SecretRule(
        rule_id="secret_azure_account_key",
        description="Azure Storage AccountKey",
        pattern=re.compile(r"\bAccountKey=([A-Za-z0-9+/]{30,}={0,2})"),
        value_group=1,
    ),
    SecretRule(
        rule_id="secret_npmrc_auth_token",
        description=".npmrc registry auth token",
        pattern=re.compile(
            r"(?i)(?:^|[\s/]):?_auth(?:Token)?\s*=\s*['\"]?([A-Za-z0-9._~+/=-]{12,})['\"]?"
        ),
        value_group=1,
        require_secret_like_value=True,
    ),
    SecretRule(
        rule_id="secret_netrc_password",
        description=".netrc machine password",
        pattern=re.compile(
            r"(?i)\bmachine\s+\S+(?:\s+login\s+\S+)?\s+password\s+([^\s'\"]{6,})"
        ),
        value_group=1,
        require_secret_like_value=True,
        min_entropy=2.2,
    ),
    SecretRule(
        rule_id="secret_kubeconfig_key_data",
        description="kubeconfig client-key-data private key",
        pattern=re.compile(r"(?i)\bclient-key-data\s*:\s*['\"]?([A-Za-z0-9+/=]{32,})['\"]?"),
        value_group=1,
    ),
    SecretRule(
        rule_id="secret_otp_seed",
        description="2FA/OTP provisioning secret seed",
        pattern=re.compile(
            r"(?i)\botpauth://(?:totp|hotp)/[^\s'\"]*?[?&]secret=([A-Z2-7]{16,})"
        ),
        value_group=1,
    ),
    SecretRule(
        rule_id="secret_bearer_token",
        description="Authorization Bearer token",
        pattern=re.compile(
            r"(?i)\bAuthorization\s*:\s*Bearer\s+([A-Za-z0-9._~+/=-]{16,})"
        ),
        value_group=1,
    ),
    SecretRule(
        rule_id="secret_basic_auth",
        description="Authorization Basic credentials",
        pattern=re.compile(
            r"(?i)\bAuthorization\s*:\s*Basic\s+([A-Za-z0-9+/]{12,}={0,2})"
        ),
        value_group=1,
    ),
    SecretRule(
        rule_id="secret_auth_cookie",
        description="HTTP Cookie authentication/session token",
        pattern=re.compile(
            r"(?i)\b(?:Set-)?Cookie\s*:\s*[^\n]*?\b(?:session(?:id|_id)?|sid|connect\.sid|jsessionid|auth(?:_token)?|access_token|refresh_token|jwt|xsrf-token|csrf-token)=([A-Za-z0-9._~%+/=-]{16,})"
        ),
        value_group=1,
        require_secret_like_value=True,
    ),
    SecretRule(
        rule_id="secret_api_key_header",
        description="HTTP x-api-key header secret",
        pattern=re.compile(
            r"(?i)\bx-api-key['\"]?\s*:\s*['\"]?([A-Za-z0-9._~+/=-]{16,})['\"]?"
        ),
        value_group=1,
        require_secret_like_value=True,
    ),
    SecretRule(
        rule_id="secret_jwt_token",
        description="JSON Web Token (JWT)",
        pattern=re.compile(
            r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"
        ),
    ),
    SecretRule(
        rule_id="secret_db_uri_password",
        description="Database URI with embedded password",
        pattern=re.compile(
            r"(?i)\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp)://[^:\s/@]+:([^@\s/]{6,})@[^\s]+"
        ),
        value_group=1,
    ),
    SecretRule(
        rule_id="secret_cli_db_password",
        description="Inline CLI database/SSH password",
        pattern=re.compile(
            r"(?i)(?:"
            r"\b(?:PGPASSWORD|MYSQL_PWD)\s*=\s*['\"]?([^\s'\"`]{6,})['\"]?"
            r"|\bmysql\b[^\n]*?(?:--password=|-p)([^\s'\"`]{6,})"
            r"|\bredis-cli\b[^\n]*?(?:-a|--pass)\s+['\"]?([^\s'\"`]{6,})['\"]?"
            r"|\bsshpass\b[^\n]*?-p\s*['\"]?([^\s'\"`]{6,})['\"]?"
            r")"
        ),
        value_group=0,
        require_secret_like_value=True,
        min_entropy=2.2,
    ),
    SecretRule(
        rule_id="secret_curl_basic_auth",
        description="Inline curl basic-auth password",
        pattern=re.compile(
            r"(?i)\bcurl\b[^\n]*?(?:-u|--user)\s+['\"]?[^:\s'\"`]+:([^\s'\"`]{6,})['\"]?"
        ),
        value_group=1,
        require_secret_like_value=True,
        min_entropy=2.2,
    ),
    SecretRule(
        rule_id="secret_query_param",
        description="URL query parameter secret",
        pattern=re.compile(
            r"(?i)[?&](?:api_key|apikey|access_token|auth_token|client_secret|token|secret)=([A-Za-z0-9._~+/=-]{16,})"
        ),
        value_group=1,
        skip_pure_hex_40=True,
        require_secret_like_value=True,
    ),
    SecretRule(
        rule_id="secret_env_assignment",
        description="Sensitive environment/JSON/config assignment",
        pattern=re.compile(
            r"(?i)(?:['\"])?\b[A-Z0-9_]*(?:API_KEY|SECRET_KEY|SECRET_ACCESS_KEY|ACCESS_KEY|ACCESS_TOKEN|AUTH_TOKEN|REFRESH_TOKEN|SESSION_TOKEN|GH_TOKEN|GITHUB_TOKEN|NPM_TOKEN|JIRA_TOKEN|FALCON_SECRET|PRIVATE_KEY|CLIENT_SECRET|WEBHOOK_SECRET|SIGNING_SECRET|DB_PASSWORD|PASSWORD)\b['\"]?\s*[:=]\s*['\"]?([A-Za-z0-9._~+/=@!#$%^&*-]{12,})['\"]?"
        ),
        value_group=1,
        skip_pure_hex_40=True,
        require_secret_like_value=True,
    ),
)

ALL_SECRET_RULE_IDS: frozenset[str] = frozenset(rule.rule_id for rule in SECRET_RULES)


def redact_secret(value: str) -> str:
    """Redact a detected secret so full plaintext is never printed."""
    if "PRIVATE KEY" in value:
        return "-----BEGIN *** PRIVATE KEY-----"
    if value.startswith("https://"):
        parts = value.split("/")
        if len(parts) >= 4:
            return f"{'/'.join(parts[:4])}/***{value[-4:]}"
    if len(value) < 12:
        return f"{value[:2]}***"
    return f"{value[:4]}***{value[-4:]}"


def _shannon_entropy(value: str) -> float:
    if not value:
        return 0.0
    counts = Counter(value)
    length = len(value)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def _is_code_or_path_literal(value: str, min_entropy: float = 2.8) -> bool:
    """Filter common code expressions, shell variable refs, env names, and file paths."""
    if value.startswith(("$", "%")) or "${" in value:
        return True
    if value.lower() in _COMMON_WEAK_DOC_WORDS:
        return True
    if _FILE_PATH_RE.search(value):
        return True
    if _DOTTED_IDENT_RE.match(value):
        return True
    if _ALL_CAPS_ENV_RE.match(value):
        return True
    if _LOWER_WORDS_RE.match(value):
        return True
    if value.isalpha() and (value.islower() or value.isupper()):
        return True
    if _shannon_entropy(value) < min_entropy:
        return True
    return False


def _is_placeholder(
    value: str,
    skip_pure_hex_40: bool = False,
    require_secret_like_value: bool = False,
    min_entropy: float = 2.8,
) -> bool:
    if value.startswith(("$", "%")) or "${" in value:
        return True
    lowered = value.lower()
    if any(marker in lowered for marker in _PLACEHOLDER_MARKERS):
        return True
    if value.startswith("<") and value.endswith(">"):
        return True
    core = re.sub(r"[^A-Za-z0-9]", "", value)
    if len(core) >= 8 and len(set(core.lower())) <= 2:
        return True
    if skip_pure_hex_40 and (_HEX40_RE.match(value) or _UUID_RE.match(value)):
        return True
    if require_secret_like_value and _is_code_or_path_literal(value, min_entropy=min_entropy):
        return True
    return False


def _extract_match_span_and_value(
    rule: SecretRule,
    m: re.Match[str],
) -> tuple[tuple[int, int], str]:
    if rule.value_group > 0:
        return m.span(rule.value_group), m.group(rule.value_group)
    if m.lastindex:
        for grp_idx in range(1, len(m.groups()) + 1):
            val = m.group(grp_idx)
            if val is not None:
                return m.span(grp_idx), val
    return m.span(0), m.group(0)


def _collect_line_hits(
    line: str,
    ignored: set[str] | frozenset[str],
) -> list[tuple[SecretRule, tuple[int, int], str]]:
    hits: list[tuple[SecretRule, tuple[int, int], str]] = []
    seen_spans: list[tuple[int, int]] = []
    for rule in SECRET_RULES:
        if rule.rule_id in ignored:
            continue
        for m in rule.pattern.finditer(line):
            span, raw_val = _extract_match_span_and_value(rule, m)
            if any(span[0] < prev[1] and span[1] > prev[0] for prev in seen_spans):
                continue
            if _is_placeholder(
                raw_val,
                skip_pure_hex_40=rule.skip_pure_hex_40,
                require_secret_like_value=rule.require_secret_like_value,
                min_entropy=rule.min_entropy,
            ):
                continue
            seen_spans.append(span)
            hits.append((rule, span, raw_val))
    return hits


def scan_secrets(
    text: str,
    ignore_rules: set[str] | frozenset[str] | None = None,
) -> list[SecretMatch]:
    """Scan text line-by-line for suspected secrets and return redacted matches."""
    ignored = ignore_rules or set()
    matches: list[SecretMatch] = []
    lines = normalize_newlines(text).split("\n")

    for line_no, line in enumerate(lines, start=1):
        for rule, _, raw_val in _collect_line_hits(line, ignored):
            matches.append(
                SecretMatch(
                    rule_id=rule.rule_id,
                    description=rule.description,
                    line=line_no,
                    redacted=redact_secret(raw_val),
                )
            )
    return matches


def redact_secrets_in_text(
    text: str,
    ignore_rules: set[str] | frozenset[str] | None = None,
) -> tuple[str, int]:
    """Explicitly replace detected secrets with `[REDACTED:<rule_id>]` placeholders.

    Returns `(redacted_text, replacement_count)`.
    """
    if not text:
        return text, 0
    ignored = ignore_rules or set()
    lines = normalize_newlines(text).split("\n")
    total_replaced = 0
    out_lines: list[str] = []

    for line in lines:
        hits = _collect_line_hits(line, ignored)
        if not hits:
            out_lines.append(line)
            continue
        updated = line
        for rule, (start, end), _ in sorted(hits, key=lambda h: h[1][0], reverse=True):
            updated = f"{updated[:start]}[REDACTED:{rule.rule_id}]{updated[end:]}"
            total_replaced += 1
        out_lines.append(updated)

    return "\n".join(out_lines), total_replaced
