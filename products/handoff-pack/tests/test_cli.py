"""End-to-end CLI tests via subprocess."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURES = REPO_ROOT / "tests" / "fixtures"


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


class TestCLI(unittest.TestCase):
    def test_pack_and_check_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "handoff.md"
            proc_pack = _run_cli(
                "pack",
                "--input",
                str(FIXTURES / "short_session.json"),
                "--from",
                "codex",
                "--to",
                "claude-code",
                "--cwd",
                "D:/repo/app",
                "--output",
                str(out_file),
                "--check",
            )
            self.assertEqual(proc_pack.returncode, 0, msg=proc_pack.stderr.decode("utf-8"))
            self.assertTrue(out_file.exists())

            proc_check = _run_cli("check", str(out_file), "--json")
            self.assertEqual(proc_check.returncode, 0)
            data = json.loads(proc_check.stdout.decode("utf-8"))
            self.assertTrue(data["passed"])
            self.assertLessEqual(data["actual_bytes"], 16000)

    def test_pack_to_stdout_piped_into_check_stdin(self) -> None:
        proc_pack = _run_cli(
            "pack",
            "--input",
            str(FIXTURES / "codex_export.jsonl"),
            "--from",
            "codex",
            "--to",
            "cursor",
            "--cwd",
            "D:/repo/cache",
        )
        self.assertEqual(proc_pack.returncode, 0)
        proc_check = _run_cli("check", "-", stdin_bytes=proc_pack.stdout)
        self.assertEqual(proc_check.returncode, 0)
        self.assertIn(b"[PASS] <stdin>", proc_check.stdout)

    def test_pack_from_stdin_and_dry_run(self) -> None:
        raw_session = (FIXTURES / "short_session.json").read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "should_not_exist.md"
            proc = _run_cli(
                "pack",
                "--input",
                "-",
                "--from",
                "codex",
                "--to",
                "cursor",
                "--output",
                str(out_file),
                "--dry-run",
                "--check",
                stdin_bytes=raw_session,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr.decode("utf-8"))
            self.assertFalse(out_file.exists())
            self.assertEqual(proc.stdout, b"")
            self.assertIn(b"[DRY-RUN]", proc.stderr)
            self.assertIn(b"[PASS] <dry-run>", proc.stderr)

    def test_pack_refuses_to_overwrite_input_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "session.json"
            original = '{"turns": [{"user": "u1", "assistant": "a1"}]}'
            src.write_text(original, encoding="utf-8")
            proc = _run_cli(
                "pack",
                "--input",
                str(src),
                "--from",
                "codex",
                "--to",
                "cursor",
                "--output",
                str(src),
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn(b"Refusing to overwrite input session file", proc.stderr)
            self.assertEqual(src.read_text(encoding="utf-8"), original)

    def test_unknown_ignore_rule_returns_exit_code_1(self) -> None:
        proc = _run_cli(
            "check",
            "-",
            "--ignore-rule",
            "not_a_real_rule",
            stdin_bytes=b"# Handoff Pack\n",
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"Unknown --ignore-rule", proc.stderr)

    def test_check_list_rules_outputs_json_and_text(self) -> None:
        proc_txt = _run_cli("check", "--list-rules")
        self.assertEqual(proc_txt.returncode, 0)
        self.assertIn(b"secret_openai_key:", proc_txt.stdout)

        proc_json = _run_cli("check", "--list-rules", "--json")
        self.assertEqual(proc_json.returncode, 0)
        rules = json.loads(proc_json.stdout.decode("utf-8"))
        self.assertGreaterEqual(len(rules), 20)

    def test_pack_rejects_blank_assistant_name(self) -> None:
        proc = _run_cli(
            "pack",
            "--input",
            str(FIXTURES / "short_session.json"),
            "--from",
            "   ",
            "--to",
            "cursor",
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"source_assistant must not be empty", proc.stderr)

    def test_check_returns_exit_code_2_on_leaked_secret(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad_session = Path(tmp) / "leaked.json"
            bad_session.write_text(
                json.dumps(
                    {
                        "turns": [
                            {
                                "user": "排查线上鉴权",
                                "assistant": "发现硬编码密钥 ghp_1234567890AbCdEfGhIjKlMnOpQrStUv",
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            out_file = Path(tmp) / "handoff.md"
            proc_pack = _run_cli(
                "pack",
                "--input",
                str(bad_session),
                "--from",
                "codex",
                "--to",
                "claude-code",
                "--output",
                str(out_file),
                "--check",
            )
            self.assertEqual(proc_pack.returncode, 2)
            self.assertIn(b"secret_github_token", proc_pack.stderr)

    def test_pack_returns_exit_code_1_on_missing_input(self) -> None:
        proc = _run_cli(
            "pack",
            "--input",
            str(FIXTURES / "missing.json"),
            "--from",
            "codex",
            "--to",
            "cursor",
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"Error:", proc.stderr)


if __name__ == "__main__":
    unittest.main()
