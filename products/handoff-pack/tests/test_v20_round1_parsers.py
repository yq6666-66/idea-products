"""Round 1 (v2.0) tests: Aider, Gemini CLI, Cursor agent-dump, Cline UI messages, and error signals."""

from __future__ import annotations

import json
import unittest

from handoff_pack.parsers import extract_error_signals, parse_session_text


class TestV20Round1Parsers(unittest.TestCase):
    def test_extract_error_signals_caps_at_two_and_deduplicates(self) -> None:
        text = (
            "Traceback (most recent call last):\n"
            "  File 'a.py', line 10\n"
            "AssertionError: expected 200\n"
            "HTTP 502 Bad Gateway\n"
            "AssertionError again\n"
        )
        sigs = extract_error_signals(text)
        self.assertEqual(sigs, ("Traceback", "AssertionError"))

        rust_text = "cargo test FAILED with error[E0382] and exit code 101"
        self.assertEqual(extract_error_signals(rust_text), ("error[E0382]", "exit code 101"))

    def test_parse_aider_chat_history_markdown(self) -> None:
        aider_md = "\n".join(
            [
                "# aider chat started at 2026-12-11 10:00:00",
                "",
                "#### Fix the TypeError in src/calc.py when input is None",
                "",
                "I found the root cause in `src/calc.py`.",
                "```python",
                "#### not a user prompt inside code fence",
                "if val is None:",
                "    return 0",
                "```",
                "Tests now pass.",
                "",
                "#### Add regression test in tests/test_calc.py",
                "",
                "Added test_none_input in tests/test_calc.py.",
            ]
        )
        session = parse_session_text(aider_md, fmt="md")
        self.assertEqual(len(session.turns), 2)
        self.assertEqual(session.turns[0].source_line, 3)
        self.assertIn("Fix the TypeError", session.turns[0].user)
        self.assertIn("#### not a user prompt inside code fence", session.turns[0].assistant)
        self.assertIn("TypeError", session.turns[0].signals)
        self.assertIn("src/calc.py", session.turns[0].files)
        self.assertEqual(session.turns[1].source_line, 13)
        self.assertIn("tests/test_calc.py", session.turns[1].files)

    def test_parse_gemini_cli_contents_and_cursor_agent_dump(self) -> None:
        gemini_json = json.dumps(
            {
                "contents": [
                    {"role": "user", "parts": [{"text": "排查 ModuleNotFoundError"}]},
                    {"role": "model", "parts": [{"text": "缺少 PYTHONPATH=src，已修复。"}]},
                ]
            },
            ensure_ascii=False,
        )
        s_gem = parse_session_text(gemini_json, fmt="json")
        self.assertEqual(len(s_gem.turns), 1)
        self.assertEqual(s_gem.turns[0].signals, ("ModuleNotFoundError",))

        cursor_dump = json.dumps(
            {
                "id": "8821c4e0",
                "title": "Refactor auth middleware",
                "directory": "/repo/app",
                "messages": [
                    {"role": "user", "parts": [{"type": "text", "text": "Why does refresh loop on HTTP 401?"}]},
                    {"role": "assistant", "parts": [{"type": "text", "text": "Fixed retry guard in auth/client.ts."}]},
                ],
            }
        )
        s_cur = parse_session_text(cursor_dump, fmt="json")
        self.assertEqual(len(s_cur.turns), 1)
        self.assertIn("HTTP 401", s_cur.turns[0].signals)
        self.assertIn("auth/client.ts", s_cur.turns[0].files)

    def test_parse_cline_ui_messages_fallback(self) -> None:
        cline_ui = json.dumps(
            [
                {"ts": 1733900001, "type": "say", "say": "user_feedback", "text": "优化 Dockerfile 分层缓存"},
                {"ts": 1733900002, "type": "say", "say": "text", "text": "已先拷贝 requirements.txt 再装依赖。"},
                {"ts": 1733900003, "type": "ask", "ask": "user_feedback", "text": "再验证构建镜像体积"},
                {"ts": 1733900004, "type": "say", "say": "completion_result", "text": "镜像体积从 420MB 降至 145MB。"},
            ],
            ensure_ascii=False,
        )
        session = parse_session_text(cline_ui, fmt="json")
        self.assertEqual(len(session.turns), 2)
        self.assertEqual(session.turns[0].user, "优化 Dockerfile 分层缓存")
        self.assertIn("Dockerfile", session.turns[0].files)
        self.assertIn("145MB", session.turns[1].assistant)


if __name__ == "__main__":
    unittest.main()
