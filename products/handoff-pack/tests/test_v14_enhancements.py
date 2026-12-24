"""Tests for v1.4 media/security-inspired enhancements:
1. Inline CLI database/curl passwords, auth cookies, OTP seeds, and shell-var filtering
2. Pinned hard constraints (--constraint)
3. Read-only repo_rules detection in workspace metadata
4. Raw session pre-flight audit (check --raw-session)
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from handoff_pack.checker import check_handoff_bytes, check_raw_session_bytes
from handoff_pack.models import PackConfig, SessionRecord, Turn
from handoff_pack.packer import pack_session
from handoff_pack.secrets import redact_secrets_in_text, scan_secrets

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_cli(*args: str, stdin_bytes: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(REPO_ROOT / "src")
    return subprocess.run(
        [sys.executable, "-m", "handoff_pack", *args],
        input=stdin_bytes,
        capture_output=True,
        env=env,
        check=False,
    )


class TestV14Enhancements(unittest.TestCase):
    def test_inline_cli_credentials_cookies_and_otp_detected_and_redacted_cleanly(self) -> None:
        pg_pw = "Tr0ub4dor!9"
        mysql_pw = "MySql#Pass88"
        redis_pw = "R3d!sSecret"
        ssh_pw = "Ssh#Pass77"
        curl_pw = "Curl$Sec99"
        cookie_val = "s%3AAbCdEfGhIjKlMnOpQrStUvWxYz123456"
        otp_val = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"

        text = "\n".join(
            [
                f"PGPASSWORD={pg_pw} psql -h db.internal -U app",
                f"mysql -u root -p{mysql_pw} prod_db",
                f"redis-cli -h 127.0.0.1 -a {redis_pw} ping",
                f"sshpass -p {ssh_pw} ssh deploy@10.0.0.5",
                f"curl -u deploy:{curl_pw} https://api.internal/deploy",
                f"Cookie: theme=dark; session_id={cookie_val}; lang=en",
                f"otpauth://totp/Prod:admin@example.com?secret={otp_val}&issuer=Prod",
            ]
        )
        hits = scan_secrets(text)
        rule_ids = [h.rule_id for h in hits]
        self.assertEqual(rule_ids.count("secret_cli_db_password"), 4)
        self.assertIn("secret_curl_basic_auth", rule_ids)
        self.assertIn("secret_auth_cookie", rule_ids)
        self.assertIn("secret_otp_seed", rule_ids)

        redacted, count = redact_secrets_in_text(text)
        self.assertEqual(count, 7)
        # Ensure CLI flags are preserved and only secret values are replaced
        self.assertIn("PGPASSWORD=[REDACTED:secret_cli_db_password] psql", redacted)
        self.assertIn("mysql -u root -p[REDACTED:secret_cli_db_password] prod_db", redacted)
        self.assertIn("redis-cli -h 127.0.0.1 -a [REDACTED:secret_cli_db_password] ping", redacted)
        self.assertIn("sshpass -p [REDACTED:secret_cli_db_password] ssh", redacted)
        self.assertIn("curl -u deploy:[REDACTED:secret_curl_basic_auth] https://api.internal/deploy", redacted)
        self.assertIn("session_id=[REDACTED:secret_auth_cookie]", redacted)
        self.assertIn("secret=[REDACTED:secret_otp_seed]", redacted)
        for secret in (pg_pw, mysql_pw, redis_pw, ssh_pw, curl_pw, cookie_val, otp_val):
            self.assertNotIn(secret, redacted)

    def test_shell_variables_and_interactive_flags_do_not_false_positive(self) -> None:
        safe_commands = "\n".join(
            [
                'PGPASSWORD="$DB_PASS" psql -h localhost -U app',
                "PGPASSWORD=${PROD_DB_PASS} psql -h localhost -U app",
                "mysql -u root -p prod_db",
                "mysql -u root -ppassword prod_db",
                "curl -u deploy:${API_TOKEN} https://api.internal/health",
                "Cookie: theme=dark; preferred_locale=zh-CN-hans-001",
                "MYSQL_PWD=%LOCAL_DB_PWD% mysql",
            ]
        )
        self.assertEqual(scan_secrets(safe_commands), [])

    def test_pinned_constraints_and_repo_rules_readonly_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("# Secret rule body must NOT be copied", encoding="utf-8")
            (root / "CLAUDE.md").write_text("# Claude rules", encoding="utf-8")

            session = SessionRecord(
                turns=(
                    Turn(1, "重构认证模块", "收到。"),
                    Turn(2, "新增刷新接口", "已完成。"),
                ),
                source_path="mem.json",
                detected_format="json",
            )
            cfg = PackConfig(
                source_assistant="codex",
                target_assistant="claude-code",
                workspace_cwd=str(root),
                next_goal="补齐单测",
                constraints=("不要修改外部 API 返回字段", "禁止引入第三方运行时依赖"),
                deterministic_time="2026-12-11T12:00:00Z",
            )
            res = pack_session(session, cfg)
            self.assertEqual(res.repo_rules, ("AGENTS.md", "CLAUDE.md"))
            self.assertIn("| repo_rules | `AGENTS.md`, `CLAUDE.md` |", res.markdown)
            self.assertNotIn("Secret rule body must NOT be copied", res.markdown)
            self.assertIn("## Constraints (Do Not Violate)", res.markdown)
            self.assertIn("1. 不要修改外部 API 返回字段", res.markdown)
            self.assertIn("2. 禁止引入第三方运行时依赖", res.markdown)
            self.assertIn("Only `Handoff Goal (Next Step)`, `Constraints (Do Not Violate)` define active handoff guidance", res.markdown)

            report = check_handoff_bytes(res.markdown.encode("utf-8"), max_bytes=16000)
            self.assertTrue(report.passed_with_strict(True), msg=str(report.issues))

    def test_raw_session_audit_catches_leaks_in_omitted_turns_and_tool_results(self) -> None:
        fake_jira = "JIRA_TOKEN=" + "AbCdEfGhIjKlMnOpQrStUvWx1234"
        raw_jsonl = "\n".join(
            [
                json.dumps({"role": "user", "content": "第 1 轮需求"}),
                json.dumps(
                    {
                        "role": "assistant",
                        "content": [
                            {"type": "tool_result", "content": f"debug env: {fake_jira}"},
                            {"type": "text", "text": "已完成调试。"},
                        ],
                    }
                ),
            ]
        ).encode("utf-8")

        report = check_raw_session_bytes(raw_jsonl, target="raw.jsonl", fmt="jsonl")
        self.assertFalse(report.passed)
        self.assertEqual(report.mode, "raw-session")
        self.assertEqual(report.total_turns, 1)
        self.assertEqual(report.checks["session_parse"], "PASS")
        self.assertEqual(report.checks["secrets"], "FAIL")
        self.assertEqual(report.issues[0].line, 2)
        self.assertNotIn(fake_jira, report.issues[0].message)

    def test_cli_raw_session_and_constraints_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_file = Path(tmp) / "leaked.jsonl"
            raw_file.write_text(
                json.dumps({"role": "user", "content": "PGPASSWORD=R3al$DbPass99 psql"}) + "\n",
                encoding="utf-8",
            )
            proc_fail = _run_cli("check", "--raw-session", str(raw_file), "--json")
            self.assertEqual(proc_fail.returncode, 2)
            payload = json.loads(proc_fail.stdout.decode("utf-8"))
            self.assertFalse(payload["passed"])
            self.assertEqual(payload["mode"], "raw-session")
            self.assertEqual(payload["total_turns"], 1)
            self.assertEqual(payload["issues"][0]["code"], "secret_cli_db_password")

            # Clean stdin raw-session audit
            clean_json = b'{"turns": [{"user": "u1", "assistant": "a1"}]}'
            proc_ok = _run_cli("check", "--raw-session", "--format", "json", "-", stdin_bytes=clean_json)
            self.assertEqual(proc_ok.returncode, 0)
            self.assertIn(b"Mode: raw-session | Turns: 1", proc_ok.stdout)


if __name__ == "__main__":
    unittest.main()
