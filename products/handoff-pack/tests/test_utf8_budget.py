"""Tests for UTF-8 byte budgeting, CommonMark fence tracking, and soft boundary snapping."""

from __future__ import annotations

import unittest

from handoff_pack.utf8_budget import (
    compute_open_fence,
    slice_head_utf8,
    slice_tail_utf8,
    truncate_head_utf8,
    truncate_tail_utf8,
    utf8_len,
)


class TestUtf8Budget(unittest.TestCase):
    def test_slice_head_does_not_split_multibyte_chars(self) -> None:
        text = "中文测试🚀结束"
        for limit in range(1, utf8_len(text) + 1):
            sliced = slice_head_utf8(text, limit)
            self.assertLessEqual(utf8_len(sliced), limit)
            self.assertTrue(text.startswith(sliced))

    def test_slice_tail_does_not_split_multibyte_chars(self) -> None:
        text = "开头🚀中文测试结束"
        for limit in range(1, utf8_len(text) + 1):
            sliced = slice_tail_utf8(text, limit)
            self.assertLessEqual(utf8_len(sliced), limit)
            self.assertTrue(text.endswith(sliced))

    def test_commonmark_nested_four_backtick_and_tilde_fences(self) -> None:
        balanced_nested = "````markdown\nHere is an unclosed example:\n```\n````\n"
        self.assertIsNone(compute_open_fence(balanced_nested))

        unclosed_tilde = "~~~yaml\nkey: value\n"
        open_f = compute_open_fence(unclosed_tilde)
        self.assertIsNotNone(open_f)
        assert open_f is not None
        self.assertEqual(open_f.char, "~")
        self.assertEqual(open_f.length, 3)
        self.assertEqual(open_f.info, "yaml")

    def test_truncate_head_keeps_prefix_and_closes_matching_fence(self) -> None:
        text = "前文说明\n~~~~python\ndef foo():\n    return " + ("x" * 200) + "\n~~~~\n后文"
        suffix = "\n[... truncated ...]"
        out, truncated = truncate_head_utf8(text, 110, suffix)
        self.assertTrue(truncated)
        self.assertLessEqual(utf8_len(out), 110)
        self.assertTrue(out.startswith("前文说明"))
        self.assertTrue(out.endswith(suffix))
        self.assertIsNone(compute_open_fence(out))
        self.assertIn("~~~~", out)

    def test_truncate_tail_restores_exact_language_fence_when_cut_inside_code_block(self) -> None:
        text = (
            "背景说明\n```python\n"
            + ("x = 1234567890\n" * 25)
            + "return final_result\n```\n最终结论：全部测试通过。"
        )
        prefix = "[... truncated ...]\n"
        out, truncated = truncate_tail_utf8(text, 140, prefix)
        self.assertTrue(truncated)
        self.assertLessEqual(utf8_len(out), 140)
        self.assertTrue(out.startswith(prefix))
        self.assertIn("```python\n", out)
        self.assertIn("最终结论：全部测试通过。", out)
        self.assertIsNone(compute_open_fence(out))

    def test_soft_line_snapping_avoids_jagged_line_fragments(self) -> None:
        text = "\n".join(f"line_{i:02d}: payload content value" for i in range(1, 20))
        prefix = "[... tail ...]\n"
        out, truncated = truncate_tail_utf8(text, 130, prefix)
        self.assertTrue(truncated)
        self.assertLessEqual(utf8_len(out), 130)
        body = out[len(prefix) :]
        self.assertTrue(body.startswith("line_"), msg=f"Expected clean line start, got: {body!r}")


if __name__ == "__main__":
    unittest.main()
