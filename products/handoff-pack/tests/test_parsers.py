"""Tests for JSON, JSONL, and Markdown session parsers."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from handoff_pack.models import SessionParseError
from handoff_pack.parsers import parse_session_file, parse_session_text

FIXTURES = Path(__file__).parent / "fixtures"


class TestParsers(unittest.TestCase):
    def test_parse_json_turns(self) -> None:
        session = parse_session_file(FIXTURES / "short_session.json")
        self.assertEqual(session.detected_format, "json")
        self.assertEqual(len(session.turns), 3)
        self.assertEqual(session.turns[0].index, 1)
        self.assertIn("auth/token.py", session.turns[0].user)
        self.assertIn("TOKEN_EXPIRED", session.turns[2].user)

    def test_parse_jsonl_wrapped_messages(self) -> None:
        session = parse_session_file(FIXTURES / "codex_export.jsonl")
        self.assertEqual(session.detected_format, "jsonl")
        self.assertEqual(len(session.turns), 2)
        self.assertIn("SQLite", session.turns[0].user)
        self.assertIn("put_many", session.turns[1].user)

    def test_parse_markdown_transcript(self) -> None:
        session = parse_session_file(FIXTURES / "transcript.md")
        self.assertEqual(session.detected_format, "md")
        self.assertEqual(len(session.turns), 2)
        self.assertIn("结构化 JSON", session.turns[0].user)
        self.assertIn("FastAPI", session.turns[1].assistant)

    def test_utf8_bom_json_file_parses_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bom.json"
            p.write_bytes(
                b'\xef\xbb\xbf{"turns": [{"user": "BOM test", "assistant": "OK"}]}'
            )
            session = parse_session_file(p)
            self.assertEqual(len(session.turns), 1)
            self.assertEqual(session.turns[0].user, "BOM test")

    def test_leading_assistant_greeting_dropped_so_turn_1_is_real_user(self) -> None:
        raw = """
        {
          "messages": [
            {"role": "assistant", "content": "Hello! How can I help you today?"},
            {"role": "user", "content": "修复支付超时重试逻辑"},
            {"role": "assistant", "content": "好的，我先查 retry.py。"}
          ]
        }
        """
        session = parse_session_text(raw, fmt="json")
        self.assertEqual(len(session.turns), 1)
        self.assertEqual(session.turns[0].user, "修复支付超时重试逻辑")
        self.assertEqual(session.turns[0].assistant, "好的，我先查 retry.py。")

    def test_claude_meta_sidechain_and_progress_entries_are_skipped(self) -> None:
        raw = "\n".join(
            [
                '{"type": "user", "isMeta": true, "message": {"role": "user", "content": "Internal caveat"}}',
                '{"type": "user", "isSidechain": true, "message": {"role": "user", "content": "Subagent branch"}}',
                '{"type": "progress", "data": {"message": {"role": "assistant", "content": "Subagent progress noise"}}}',
                '{"type": "user", "message": {"role": "user", "content": "真正的第 1 轮需求"}}',
                '{"type": "assistant", "message": {"role": "assistant", "content": [{"type": "thinking", "thinking": "hmm"}, {"type": "text", "text": "已完成分析"}]}}',
            ]
        )
        session = parse_session_text(raw, fmt="jsonl")
        self.assertEqual(len(session.turns), 1)
        self.assertEqual(session.turns[0].user, "真正的第 1 轮需求")
        self.assertEqual(session.turns[0].assistant, "已完成分析")

    def test_codex_environment_context_boilerplate_filtered_and_event_msg_fallback(self) -> None:
        rollout = "\n".join(
            [
                '{"type": "session_meta", "payload": {"cwd": "D:/repo"}}',
                '{"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "<environment_context>\\n<cwd>D:/repo</cwd>\\n</environment_context>"}]}}',
                '{"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": "帮我升级重试退避策略"}]}}',
                '{"type": "response_item", "payload": {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "已改为指数退避并加抖动。"}]}}',
            ]
        )
        s1 = parse_session_text(rollout, fmt="jsonl")
        self.assertEqual(len(s1.turns), 1)
        self.assertEqual(s1.turns[0].user, "帮我升级重试退避策略")

        event_only = "\n".join(
            [
                '{"type": "event_msg", "payload": {"type": "user_message", "message": "检查依赖漏洞"}}',
                '{"type": "event_msg", "payload": {"type": "agent_message", "message": "未发现高危依赖。"}}',
            ]
        )
        s2 = parse_session_text(event_only, fmt="jsonl")
        self.assertEqual(len(s2.turns), 1)
        self.assertEqual(s2.turns[0].user, "检查依赖漏洞")
        self.assertEqual(s2.turns[0].assistant, "未发现高危依赖。")

    def test_opencode_parts_and_author_field_supported(self) -> None:
        raw = """
        {
          "messages": [
            {"author": "human", "parts": [{"type": "text", "text": "重写 CLI 解析"}]},
            {"sender": "model", "parts": [{"type": "text", "text": "已改用 argparse 子命令。"}]}
          ]
        }
        """
        session = parse_session_text(raw, fmt="json")
        self.assertEqual(len(session.turns), 1)
        self.assertEqual(session.turns[0].user, "重写 CLI 解析")
        self.assertEqual(session.turns[0].assistant, "已改用 argparse 子命令。")

    def test_markdown_prose_and_nested_four_backtick_fences_do_not_false_split(self) -> None:
        raw = "\n".join(
            [
                "## User",
                "排查接口超时问题。",
                "User requested feature: add timeout config.",
                "",
                "## Assistant",
                "分析完成：",
                "AI tools like https://example.com explain this pattern.",
                "Model config: timeout=30s.",
                "````markdown",
                "```",
                "## User",
                "This heading is inside a 4-backtick code block and must stay in Assistant!",
                "````",
            ]
        )
        session = parse_session_text(raw, fmt="md")
        self.assertEqual(len(session.turns), 1)
        self.assertIn("User requested feature: add timeout config.", session.turns[0].user)
        self.assertIn("must stay in Assistant!", session.turns[0].assistant)

    def test_markdown_chinese_role_headings(self) -> None:
        raw = "用户：优化查询索引\n助手：已新增联合索引 idx_order_user_time。\n\n## 用户\n再检查慢查询日志\n## 助手\n已确认 P99 降至 12ms。"
        session = parse_session_text(raw, fmt="md")
        self.assertEqual(len(session.turns), 2)
        self.assertEqual(session.turns[0].user, "优化查询索引")
        self.assertIn("P99", session.turns[1].assistant)

    def test_invalid_file_raises(self) -> None:
        with self.assertRaises(SessionParseError):
            parse_session_file(FIXTURES / "does_not_exist.json")

    def test_empty_json_raises(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "empty.json"
            p.write_text('{"turns": []}', encoding="utf-8")
            with self.assertRaises(SessionParseError):
                parse_session_file(p)


if __name__ == "__main__":
    unittest.main()
