"""Tests for the five community-inspired enhancements:
1. Referenced files & omitted-turn file anchors
2. Explicit --next-goal section separated from historical turns
3. Compact tool traces (--include-tool-names) with Tool-Result Clearing
4. Optional read-only Git snapshot (--include-git) with graceful fallback
5. Explicit --redact-secrets and --output-style cursor-mdc
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from handoff_pack.checker import check_handoff_bytes
from handoff_pack.git_context import capture_git_snapshot
from handoff_pack.models import GitSnapshot, PackConfig, SessionRecord, Turn
from handoff_pack.packer import pack_session
from handoff_pack.parsers import extract_file_paths, parse_session_text
from handoff_pack.secrets import redact_secrets_in_text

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


class TestEnhancements(unittest.TestCase):
    def test_extract_file_paths_precision_and_url_exclusion(self) -> None:
        sample = (
            "先检查 src/auth/token.py 和 tests\\test_token.py，参考 pyproject.toml 与 `errors.py`。\n"
            "不要误抓 https://github.com/org/repo/blob/main/src/fake.py 或 os.path 或 self.conn 或 node.js。"
        )
        paths = extract_file_paths(sample)
        self.assertIn("src/auth/token.py", paths)
        self.assertIn("tests/test_token.py", paths)
        self.assertIn("pyproject.toml", paths)
        self.assertIn("errors.py", paths)
        self.assertNotIn("src/fake.py", paths)
        self.assertNotIn("os.path", paths)
        self.assertNotIn("self.conn", paths)
        self.assertNotIn("node.js", paths)

    def test_parser_extracts_claude_and_codex_tool_traces_while_clearing_tool_results(self) -> None:
        raw_jsonl = "\n".join(
            [
                json.dumps(
                    {
                        "type": "user",
                        "message": {"role": "user", "content": "重构 auth/token.py 的过期校验"},
                    }
                ),
                json.dumps(
                    {
                        "type": "assistant",
                        "message": {
                            "role": "assistant",
                            "content": [
                                {"type": "tool_use", "name": "Read", "input": {"file_path": "auth/token.py"}},
                                {"type": "tool_use", "name": "Edit", "input": {"file_path": "auth/token.py"}},
                                {"type": "tool_result", "content": "HUGE VERBOSE FILE DUMP " * 200},
                                {"type": "text", "text": "已完成重构并通过单测。"},
                            ],
                        },
                    }
                ),
                json.dumps(
                    {
                        "type": "response_item",
                        "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "补跑 CLI 测试"}]},
                    }
                ),
                json.dumps(
                    {
                        "type": "response_item",
                        "payload": {
                            "type": "function_call",
                            "name": "run_command",
                            "arguments": '{"path": "tests/test_cli.py"}',
                        },
                    }
                ),
                json.dumps(
                    {
                        "type": "response_item",
                        "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "全部通过。"}]},
                    }
                ),
            ]
        )
        session = parse_session_text(raw_jsonl, fmt="jsonl")
        self.assertEqual(len(session.turns), 2)
        self.assertEqual(session.turns[0].tools, ("Read(auth/token.py)", "Edit(auth/token.py)"))
        self.assertIn("auth/token.py", session.turns[0].files)
        self.assertNotIn("HUGE VERBOSE FILE DUMP", session.turns[0].assistant)
        self.assertEqual(session.turns[1].tools, ("run_command(tests/test_cli.py)",))
        self.assertIn("tests/test_cli.py", session.turns[1].files)

        # Tool line appears only when include_tool_names=True
        cfg_off = PackConfig("claude-code", "codex", "D:/repo", deterministic_time="2026-12-11T12:00:00Z")
        res_off = pack_session(session, cfg_off)
        self.assertNotIn("Tools: Read(auth/token.py)", res_off.markdown)

        cfg_on = PackConfig(
            "claude-code",
            "codex",
            "D:/repo",
            include_tool_names=True,
            deterministic_time="2026-12-11T12:00:00Z",
        )
        res_on = pack_session(session, cfg_on)
        self.assertIn("Tools: Read(auth/token.py), Edit(auth/token.py)", res_on.markdown)
        self.assertIn("Tools: run_command(tests/test_cli.py)", res_on.markdown)
        self.assertIn("## Referenced Files", res_on.markdown)
        self.assertIn("`auth/token.py`", res_on.markdown)
        self.assertTrue(check_handoff_bytes(res_on.markdown.encode("utf-8")).passed_with_strict(True))

    def test_omitted_turns_preserve_file_anchors_and_referenced_files_summary(self) -> None:
        turns = [Turn(1, "总目标：迁移支付模块", "收到。", files=("pay/core.py",))]
        for idx in range(2, 12):
            turns.append(
                Turn(
                    index=idx,
                    user=f"处理第 {idx} 步 " + ("详情 " * 80),
                    assistant=f"已完成第 {idx} 步 " + ("日志 " * 100),
                    files=(f"pay/step_{idx}.py",),
                )
            )
        session = SessionRecord(tuple(turns), "mem.json", "json")
        cfg = PackConfig(
            "codex",
            "claude-code",
            "D:/repo/pay",
            max_bytes=3200,
            deterministic_time="2026-12-11T12:00:00Z",
        )
        res = pack_session(session, cfg)
        self.assertLessEqual(res.total_bytes, 3200)
        self.assertIn("## Referenced Files", res.markdown)
        self.assertIn("`pay/core.py`", res.markdown)
        self.assertGreater(len(res.omitted_turns), 0)
        self.assertIn("files: pay/step_2.py", res.markdown)
        self.assertTrue(check_handoff_bytes(res.markdown.encode("utf-8"), max_bytes=3200).passed_with_strict(True))

    def test_next_goal_and_cursor_mdc_output_style(self) -> None:
        session = SessionRecord(
            turns=(
                Turn(1, "重构 auth/token.py", "已抽出纯函数。", files=("auth/token.py",)),
                Turn(2, "准备细分错误码", "已修改 auth/errors.py。", files=("auth/errors.py",)),
            ),
            source_path="mem.json",
            detected_format="json",
        )
        cfg = PackConfig(
            source_assistant="codex",
            target_assistant="cursor",
            workspace_cwd="D:/repo/app",
            next_goal="请接着完成 auth/token.py 中的 TOKEN_REVOKED 校验并跑单测。",
            output_style="cursor-mdc",
            deterministic_time="2026-12-11T12:00:00Z",
        )
        res = pack_session(session, cfg)
        self.assertTrue(res.markdown.startswith("---\ndescription:"))
        self.assertIn("alwaysApply: false", res.markdown)
        self.assertIn("## Handoff Goal (Next Step)", res.markdown)
        self.assertIn("TOKEN_REVOKED", res.markdown)
        self.assertIn("Only `Handoff Goal (Next Step)` define active handoff guidance", res.markdown)

        report = check_handoff_bytes(res.markdown.encode("utf-8"), max_bytes=16000)
        self.assertTrue(report.passed_with_strict(True), msg=str(report.issues))
        self.assertEqual(report.checks["metadata"], "PASS")
        self.assertEqual(report.checks["turn_1"], "PASS")
        self.assertEqual(report.checks["turn_index"], "PASS")

    def test_git_snapshot_graceful_fallback_and_mocked_inclusion(self) -> None:
        # 1. Missing git binary degrades cleanly to None
        with patch("handoff_pack.git_context.shutil.which", return_value=None):
            self.assertIsNone(capture_git_snapshot(REPO_ROOT))

        # 2. Mocked git snapshot renders inside budget and passes strict check
        fake_snap = GitSnapshot(
            branch="feat/handoff-v2",
            short_head="a1b2c3d",
            changed_files=(" M src/handoff_pack/packer.py", "?? tests/test_enhancements.py"),
            total_changed_count=2,
        )
        session = SessionRecord(
            turns=(Turn(1, "优化打包器", "已完成基础改造。"),),
            source_path="mem.json",
            detected_format="json",
        )
        cfg = PackConfig(
            "codex",
            "claude-code",
            str(REPO_ROOT),
            include_git=True,
            deterministic_time="2026-12-11T12:00:00Z",
        )
        with patch("handoff_pack.packer.capture_git_snapshot", return_value=fake_snap):
            res = pack_session(session, cfg)
        self.assertTrue(res.git_included)
        self.assertIn("## Workspace Git Snapshot", res.markdown)
        self.assertIn("Branch: `feat/handoff-v2` | HEAD: `a1b2c3d` | Changed: 2", res.markdown)
        self.assertIn("` M src/handoff_pack/packer.py`", res.markdown)
        self.assertTrue(check_handoff_bytes(res.markdown.encode("utf-8")).passed_with_strict(True))

    def test_explicit_redact_secrets_cleans_tokens_and_passes_strict_check(self) -> None:
        fake_openai = "sk-proj-" + "AbCdEfGhIjKlMnOpQrStUvWx1234"
        fake_gh = "ghp_" + "9876543210aBcDeFgHiJkLmNoPqRsT"
        redacted_sample, count = redact_secrets_in_text(f"a={fake_openai} b={fake_gh}")
        self.assertEqual(count, 2)
        self.assertNotIn(fake_openai, redacted_sample)
        self.assertNotIn(fake_gh, redacted_sample)
        self.assertIn("[REDACTED:secret_openai_key]", redacted_sample)
        self.assertIn("[REDACTED:secret_github_token]", redacted_sample)

        session = SessionRecord(
            turns=(
                Turn(1, f"排查鉴权 {fake_openai}", "收到。"),
                Turn(2, "查看配置", f"发现硬编码 {fake_gh}"),
            ),
            source_path="leaked.json",
            detected_format="json",
        )
        # Default (redact_secrets=False) keeps original text and fails check
        res_raw = pack_session(session, PackConfig("codex", "claude-code", "D:/repo"))
        self.assertFalse(check_handoff_bytes(res_raw.markdown.encode("utf-8")).passed)

        # Explicit redact_secrets=True cleans all tokens and passes strict check
        res_clean = pack_session(
            session,
            PackConfig(
                "codex",
                "claude-code",
                "D:/repo",
                next_goal=f"轮换掉 {fake_openai}",
                redact_secrets=True,
                deterministic_time="2026-12-11T12:00:00Z",
            ),
        )
        self.assertEqual(res_clean.redacted_secret_count, 3)
        self.assertIn("| redacted_secrets | 3 |", res_clean.markdown)
        self.assertNotIn(fake_openai, res_clean.markdown)
        self.assertNotIn(fake_gh, res_clean.markdown)
        report = check_handoff_bytes(res_clean.markdown.encode("utf-8"))
        self.assertTrue(report.passed_with_strict(True), msg=str(report.issues))

    def test_cli_combined_flags_end_to_end(self) -> None:
        fake_token = "ghp_" + "AbCdEfGhIjKlMnOpQrStUvWxYz123456"
        with tempfile.TemporaryDirectory() as tmp:
            session_file = Path(tmp) / "session.jsonl"
            session_file.write_text(
                "\n".join(
                    [
                        json.dumps({"role": "user", "content": "修改 src/app.py 鉴权逻辑"}),
                        json.dumps(
                            {
                                "role": "assistant",
                                "content": [
                                    {"type": "tool_use", "name": "Edit", "input": {"file_path": "src/app.py"}},
                                    {"type": "text", "text": f"临时日志包含 {fake_token}，已完成改造。"},
                                ],
                            }
                        ),
                    ]
                ),
                encoding="utf-8",
            )
            out_file = Path(tmp) / "handoff.mdc"
            proc = _run_cli(
                "pack",
                "--input",
                str(session_file),
                "--from",
                "codex",
                "--to",
                "cursor",
                "--cwd",
                tmp,
                "--next-goal",
                "补充 src/app.py 的单元测试",
                "--include-tool-names",
                "--include-git",
                "--redact-secrets",
                "--output-style",
                "cursor-mdc",
                "--output",
                str(out_file),
                "--check",
                "--strict",
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr.decode("utf-8"))
            content = out_file.read_text(encoding="utf-8")
            self.assertTrue(content.startswith("---\n"))
            self.assertIn("## Handoff Goal (Next Step)", content)
            self.assertIn("Tools: Edit(src/app.py)", content)
            self.assertIn("`src/app.py`", content)
            self.assertIn("[REDACTED:secret_github_token]", content)
            self.assertNotIn(fake_token, content)
            self.assertIn(b"redacted=1", proc.stderr)


if __name__ == "__main__":
    unittest.main()
