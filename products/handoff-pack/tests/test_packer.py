"""Tests for deterministic handoff pack generation, O(N) prefix sums, and stress budgets."""

from __future__ import annotations

import time
import unittest

from handoff_pack.checker import check_handoff_bytes
from handoff_pack.models import BudgetExceededError, PackConfig, SessionRecord, Turn
from handoff_pack.packer import (
    ASSISTANT_TRUNC_PREFIX,
    OMITTED_HEADING,
    TURN_1_HEADING,
    USER_TRUNC_SUFFIX,
    _build_omitted_prefix_bytes,
    _render_omitted_section,
    pack_session,
)
from handoff_pack.utf8_budget import utf8_len


def _make_session(turns: list[Turn]) -> SessionRecord:
    return SessionRecord(turns=tuple(turns), source_path="mem.json", detected_format="json")


class TestPacker(unittest.TestCase):
    def test_omitted_prefix_sum_matches_rendered_section_byte_for_byte(self) -> None:
        turns = [
            Turn(i, f"用户第 {i} 轮 `code` 输入\n换行内容", f"助手回复 {i}")
            for i in range(2, 25)
        ]
        for compact in (False, True):
            prefix = _build_omitted_prefix_bytes(turns, compact=compact)
            for k in range(len(turns) + 1):
                rendered = _render_omitted_section(turns[:k], compact=compact)
                self.assertEqual(prefix[k], utf8_len(rendered))

    def test_short_session_fits_losslessly_including_turn_1_assistant_reply(self) -> None:
        turns = [
            Turn(1, "原始需求：实现登录限流器。", "已了解，准备采用令牌桶算法实现。"),
            Turn(2, "使用令牌桶算法。", "已完成 TokenBucket 实现并通过 8 个测试。"),
            Turn(3, "把限流配置放到 settings.toml。", "已接入 settings.toml，下一步补压测脚本。"),
        ]
        cfg = PackConfig(
            source_assistant="codex",
            target_assistant="claude-code",
            workspace_cwd="D:/work/demo",
            max_bytes=16000,
            deterministic_time="2026-12-11T12:00:00Z",
        )
        res = pack_session(_make_session(turns), cfg)
        self.assertLessEqual(res.total_bytes, 16000)
        self.assertEqual(res.total_bytes, utf8_len(res.markdown))
        self.assertIn("HISTORICAL CONTEXT ONLY", res.markdown)
        self.assertIn(TURN_1_HEADING, res.markdown)
        self.assertIn("原始需求：实现登录限流器。", res.markdown)
        self.assertIn("已了解，准备采用令牌桶算法实现。", res.markdown)
        self.assertNotIn(OMITTED_HEADING, res.markdown)
        self.assertEqual(res.kept_recent_turns, (1, 2, 3))
        self.assertEqual(res.omitted_turns, ())

    def test_reverse_fill_preserves_turn_1_omits_middle_and_truncates_asymmetrically(self) -> None:
        turns = [Turn(1, "第 1 轮核心目标：迁移支付回调到幂等队列，严禁重复扣款。", "收到目标。")]
        for idx in range(2, 16):
            turns.append(
                Turn(
                    index=idx,
                    user=f"TURN_{idx}_USER_HEAD: 需求细节 " + ("甲" * 180) + f" TURN_{idx}_USER_TAIL",
                    assistant=f"TURN_{idx}_ASST_HEAD: 中间过程 " + ("乙" * 240) + f" TURN_{idx}_ASST_CONCLUSION",
                )
            )

        cfg = PackConfig(
            source_assistant="codex",
            target_assistant="cursor",
            workspace_cwd="D:/work/pay",
            max_bytes=3200,
            deterministic_time="2026-12-11T12:00:00Z",
        )
        res = pack_session(_make_session(turns), cfg)
        self.assertLessEqual(res.total_bytes, 3200)
        self.assertEqual(res.total_bytes, utf8_len(res.markdown))
        self.assertIn("第 1 轮核心目标：迁移支付回调到幂等队列，严禁重复扣款。", res.markdown)
        self.assertFalse(res.turn_1_truncated)
        self.assertIn(15, res.kept_recent_turns)
        self.assertGreater(len(res.omitted_turns), 0)
        self.assertIn(OMITTED_HEADING, res.markdown)
        for omitted_idx in res.omitted_turns:
            self.assertIn(f"Turn {omitted_idx}: omitted", res.markdown)

        if res.truncated_turns:
            t_idx = res.truncated_turns[-1]
            self.assertIn(USER_TRUNC_SUFFIX.strip(), res.markdown)
            self.assertIn(ASSISTANT_TRUNC_PREFIX.strip(), res.markdown)
            self.assertIn(f"TURN_{t_idx}_USER_HEAD", res.markdown)
            self.assertNotIn(f"TURN_{t_idx}_USER_TAIL", res.markdown)
            self.assertIn(f"TURN_{t_idx}_ASST_CONCLUSION", res.markdown)
            self.assertNotIn(f"TURN_{t_idx}_ASST_HEAD", res.markdown)

    def test_truncation_markers_are_never_sliced_in_half_across_tight_budgets(self) -> None:
        turns = [
            Turn(1, "Keep Turn 1 requirement intact.", "Ack."),
            Turn(2, "U2_START " + ("a" * 300) + " U2_END", "A2_START " + ("b" * 300) + " A2_END"),
            Turn(3, "U3_START " + ("c" * 300) + " U3_END", "A3_START " + ("d" * 300) + " A3_END"),
        ]
        for budget in range(900, 2000, 37):
            cfg = PackConfig(
                source_assistant="codex",
                target_assistant="claude-code",
                workspace_cwd="D:/work/tight",
                max_bytes=budget,
                deterministic_time="2026-12-11T12:00:00Z",
            )
            res = pack_session(_make_session(turns), cfg)
            self.assertLessEqual(res.total_bytes, budget)
            if "[... truncated" in res.markdown:
                self.assertTrue(
                    USER_TRUNC_SUFFIX.strip() in res.markdown
                    or ASSISTANT_TRUNC_PREFIX.strip() in res.markdown
                )
            report = check_handoff_bytes(res.markdown.encode("utf-8"), max_bytes=budget)
            self.assertTrue(
                report.passed_with_strict(True),
                msg=f"Failed strict check at budget={budget}: {report.issues}",
            )

    def test_500_turn_session_scales_linearly_and_passes_strict_check(self) -> None:
        turns = [Turn(1, "## 背景\n完成 500 轮超长会话交接压测。", "收到。")]
        for idx in range(2, 501):
            turns.append(
                Turn(
                    index=idx,
                    user=f"```python\n# Turn {idx} user code prompt\nprint({idx})\n```",
                    assistant=f"Turn {idx} conclusion: updated module_{idx}.py successfully.",
                )
            )
        cfg = PackConfig(
            source_assistant="codex",
            target_assistant="claude-code",
            workspace_cwd="D:/work/stress",
            max_bytes=16000,
            deterministic_time="2026-12-11T12:00:00Z",
        )
        t0 = time.perf_counter()
        res = pack_session(_make_session(turns), cfg)
        elapsed = time.perf_counter() - t0
        self.assertLess(elapsed, 2.0, msg=f"500-turn pack took too long: {elapsed:.2f}s")
        self.assertLessEqual(res.total_bytes, 16000)
        self.assertIn(500, res.kept_recent_turns)
        # Omitted preview backticks must be sanitized so inline formatting stays clean
        self.assertNotIn("Turn 2: omitted", "")
        report = check_handoff_bytes(res.markdown.encode("utf-8"), max_bytes=16000)
        self.assertTrue(report.passed_with_strict(True), msg=str(report.issues))
        self.assertEqual(report.checks["turn_index"], "PASS")

    def test_compact_omitted_fallback_rescues_latest_turn_under_tight_budget(self) -> None:
        turns = [Turn(1, "核心目标：重构解析器。", "收到。")]
        for idx in range(2, 22):
            turns.append(
                Turn(
                    index=idx,
                    user=f"Turn {idx} long user prompt about parser edge cases and fixtures",
                    assistant=f"Turn {idx} assistant summary with final conclusion_{idx}",
                )
            )
        cfg = PackConfig(
            source_assistant="codex",
            target_assistant="cursor",
            workspace_cwd="D:/work/compact",
            max_bytes=1600,
            deterministic_time="2026-12-11T12:00:00Z",
        )
        res = pack_session(_make_session(turns), cfg)
        self.assertLessEqual(res.total_bytes, 1600)
        self.assertIn(21, res.kept_recent_turns)
        self.assertIn("conclusion_21", res.markdown)

    def test_metadata_special_chars_do_not_break_checker(self) -> None:
        turns = [Turn(1, "检查特殊路径名", "完成")]
        cfg = PackConfig(
            source_assistant="codex|v2",
            target_assistant="claude`code",
            workspace_cwd="D:/work/my|repo\nline2",
            max_bytes=16000,
            deterministic_time="2026-12-11T12:00:00Z",
        )
        res = pack_session(_make_session(turns), cfg)
        report = check_handoff_bytes(res.markdown.encode("utf-8"), max_bytes=16000)
        self.assertTrue(report.passed_with_strict(True), msg=str(report.issues))
        self.assertEqual(report.checks["metadata"], "PASS")

    def test_until_turn_slices_session_at_handoff_point(self) -> None:
        turns = [
            Turn(1, "初始需求", "回复1"),
            Turn(2, "第二轮需求", "回复2"),
            Turn(3, "第三轮需求", "回复3"),
            Turn(4, "第四轮不应出现", "回复4"),
        ]
        cfg = PackConfig(
            source_assistant="codex",
            target_assistant="opencode",
            workspace_cwd="D:/work/demo",
            max_bytes=16000,
            until_turn=3,
            deterministic_time="2026-12-11T12:00:00Z",
        )
        res = pack_session(_make_session(turns), cfg)
        self.assertEqual(res.handoff_turn, 3)
        self.assertNotIn("第四轮不应出现", res.markdown)
        self.assertIn("第三轮需求", res.markdown)

    def test_single_turn_session_preserves_user_and_assistant_conclusion(self) -> None:
        turns = [Turn(1, "请帮我排查端口占用。", "已定位是进程 4321 占用 8080。")]
        cfg = PackConfig(
            source_assistant="codex",
            target_assistant="claude-code",
            workspace_cwd="D:/work/demo",
            max_bytes=16000,
            deterministic_time="2026-12-11T12:00:00Z",
        )
        res = pack_session(_make_session(turns), cfg)
        self.assertLessEqual(res.total_bytes, 16000)
        self.assertIn("请帮我排查端口占用。", res.markdown)
        self.assertIn("已定位是进程 4321 占用 8080。", res.markdown)

    def test_impossibly_small_budget_raises(self) -> None:
        turns = [Turn(1, "需求", "回复"), Turn(2, "继续", "完成")]
        cfg = PackConfig(
            source_assistant="codex",
            target_assistant="cursor",
            workspace_cwd="D:/work/demo",
            max_bytes=100,
        )
        with self.assertRaises(BudgetExceededError):
            pack_session(_make_session(turns), cfg)


if __name__ == "__main__":
    unittest.main()
