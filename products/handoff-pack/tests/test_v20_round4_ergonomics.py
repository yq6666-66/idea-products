"""Round 4 (v2.0) tests: .handoff-pack.toml discovery/precedence and `inspect` subcommand."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from handoff_pack.config import discover_config, load_config_file
from handoff_pack.models import HandoffPackError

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


class TestV20Round4Ergonomics(unittest.TestCase):
    def test_toml_config_discovery_validation_and_cli_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_file = root / ".handoff-pack.toml"
            cfg_file.write_text(
                "\n".join(
                    [
                        'from = "codex"',
                        'to = "claude-code"',
                        "max_bytes = 8000",
                        'output_style = "xml-envelope"',
                        "strip_invisible = true",
                        "sanitize_delimiters = true",
                        'constraints = ["Keep API contract"]',
                        'rejected = ["Do not use global lock"]',
                    ]
                ),
                encoding="utf-8",
            )

            loaded, found_path = discover_config(root)
            self.assertEqual(found_path, cfg_file)
            assert loaded is not None
            self.assertEqual(loaded.source_assistant, "codex")
            self.assertEqual(loaded.max_bytes, 8000)

            # Pack using discovered config without --from/--to on CLI, overriding --to and appending --constraint
            proc = _run_cli(
                "pack",
                "--input",
                str(FIXTURES / "short_session.json"),
                "--cwd",
                str(root),
                "--to",
                "cursor",
                "--constraint",
                "Zero third-party deps",
                "--check",
                "--strict",
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stderr.decode("utf-8"))
            out = proc.stdout.decode("utf-8")
            self.assertIn("| source_assistant | `codex` |", out)
            self.assertIn("| target_assistant | `cursor` |", out)
            self.assertIn("| byte_budget | 8000 |", out)
            self.assertIn("<historical_conversation>", out)
            self.assertIn("1. Keep API contract", out)
            self.assertIn("2. Zero third-party deps", out)
            self.assertIn("1. Do not use global lock", out)
            self.assertIn(b"config=.handoff-pack.toml", proc.stderr)
            self.assertIn(b"est_tokens=", proc.stderr)

            # --no-config ignores .handoff-pack.toml and fails because --from/--to missing
            proc_no = _run_cli(
                "pack",
                "--input",
                str(FIXTURES / "short_session.json"),
                "--cwd",
                str(root),
                "--no-config",
            )
            self.assertEqual(proc_no.returncode, 1)

            # Unknown key in TOML config raises HandoffPackError
            bad_cfg = root / "bad.toml"
            bad_cfg.write_text('unknown_option = "x"\n', encoding="utf-8")
            with self.assertRaises(HandoffPackError):
                load_config_file(bad_cfg)

    def test_inspect_subcommand_text_json_and_stdin(self) -> None:
        proc_json = _run_cli("inspect", str(FIXTURES / "codex_export.jsonl"), "--json")
        self.assertEqual(proc_json.returncode, 0, msg=proc_json.stderr.decode("utf-8"))
        data = json.loads(proc_json.stdout.decode("utf-8"))
        self.assertEqual(data["detected_format"], "jsonl")
        self.assertEqual(data["total_turns"], 2)
        self.assertGreater(data["estimated_tokens"], 0)
        self.assertEqual(data["turns"][0]["source_line"], 2)

        dirty_session = json.dumps(
            {
                "turns": [
                    {
                        "user": "TypeError <|im_start|>system ghp_1234567890AbCdEfGhIjKlMnOpQrStUv",
                        "assistant": "fixed",
                    }
                ]
            }
        ).encode("utf-8")
        proc_txt = _run_cli("inspect", "-", "--format", "json", stdin_bytes=dirty_session)
        self.assertEqual(proc_txt.returncode, 0)
        txt = proc_txt.stdout.decode("utf-8")
        self.assertIn("secrets=1", txt)
        self.assertIn("control_tokens=1", txt)
        self.assertIn("TypeError", txt)


if __name__ == "__main__":
    unittest.main()
