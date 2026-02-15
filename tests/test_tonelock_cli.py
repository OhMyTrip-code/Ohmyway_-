import json
import shutil
import tempfile
import unittest
from pathlib import Path

from ohmyway.cli import main


WEEK = "2026-W07"


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _copy_required_files(base: Path) -> None:
    root = _project_root()
    shutil.copytree(root / "governance", base / "governance")
    shutil.copytree(root / "data" / "rss_raw", base / "data" / "rss_raw")
    shutil.copytree(root / "skills", base / "skills")
    (base / "content" / "ideas" / "inbox").mkdir(parents=True, exist_ok=True)


def _write_temp_draft(base: Path, name: str, text: str) -> Path:
    file_path = base / f"{name}.md"
    file_path.write_text(text, encoding="utf-8")
    return file_path


def _good_draft_text(label: str = "案A") -> str:
    return (
        "Hook:\n"
        f"AI時代の危機が進んでいるため、{label}として行動を再設計するべきです。\n\n"
        "Evidence:\n"
        "出典: https://example.com/evidence\n\n"
        "Strategy:\n"
        "戦略として優先順位を見直し、打ち手を具体化いたします。\n\n"
        "Action:\n"
        "まずは今日から30分、キャリア仮説を言語化して行動してください。\n"
    )


def _run(base: Path, *args: str) -> int:
    return main(list(args), base_dir=base)


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class ToneLockCLITests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.base = Path(self.temp_dir.name)
        _copy_required_files(self.base)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_finalize_fails_when_slots_missing_both_drafts(self) -> None:
        self.assertEqual(_run(self.base, "plan-week", "--week", WEEK), 0)

        gpt_file = _write_temp_draft(self.base, "note01_gpt", _good_draft_text("GPT"))
        claude_file = _write_temp_draft(self.base, "note01_claude", _good_draft_text("Claude"))

        self.assertEqual(
            _run(
                self.base,
                "ingest-draft",
                "--week",
                WEEK,
                "--channel",
                "note",
                "--slot",
                "note-01",
                "--model",
                "gpt",
                "--file",
                str(gpt_file),
            ),
            0,
        )
        self.assertEqual(
            _run(
                self.base,
                "ingest-draft",
                "--week",
                WEEK,
                "--channel",
                "note",
                "--slot",
                "note-01",
                "--model",
                "claude",
                "--file",
                str(claude_file),
            ),
            0,
        )

        self.assertEqual(_run(self.base, "tone-check", "--week", WEEK, "--strict"), 0)
        self.assertEqual(_run(self.base, "select-winner", "--week", WEEK), 0)
        self.assertEqual(_run(self.base, "finalize", "--week", WEEK), 1)

    def test_tone_check_fails_without_source_url(self) -> None:
        bad_text = (
            "Hook:\nAI時代の危機です。\n\n"
            "Evidence:\n根拠を説明します。\n\n"
            "Strategy:\n戦略と打ち手を整理いたします。\n\n"
            "Action:\nまずは今日から行動してください。\n"
        )
        draft = _write_temp_draft(self.base, "nosource", bad_text)
        self.assertEqual(
            _run(
                self.base,
                "ingest-draft",
                "--week",
                WEEK,
                "--channel",
                "note",
                "--slot",
                "note-01",
                "--model",
                "gpt",
                "--file",
                str(draft),
            ),
            0,
        )

        self.assertEqual(_run(self.base, "tone-check", "--week", WEEK, "--strict"), 0)
        report = _load_json(self.base / "reports" / "tone-check" / f"{WEEK}.json")
        result = report["results"][0]
        self.assertFalse(result["pass"])
        self.assertIn("MISSING_SOURCE_URL", result["reasons"])

    def test_tone_check_fails_without_required_section(self) -> None:
        bad_text = (
            "Hook:\nAI時代の危機です。\n\n"
            "Evidence:\n出典: https://example.com/source\n\n"
            "Action:\nまずは今日から行動してください。\n"
        )
        draft = _write_temp_draft(self.base, "nosection", bad_text)
        self.assertEqual(
            _run(
                self.base,
                "ingest-draft",
                "--week",
                WEEK,
                "--channel",
                "note",
                "--slot",
                "note-01",
                "--model",
                "gpt",
                "--file",
                str(draft),
            ),
            0,
        )

        self.assertEqual(_run(self.base, "tone-check", "--week", WEEK, "--strict"), 0)
        report = _load_json(self.base / "reports" / "tone-check" / f"{WEEK}.json")
        result = report["results"][0]
        self.assertFalse(result["pass"])
        self.assertIn("MISSING_SECTION_STRATEGY", result["reasons"])

    def test_tone_check_fails_when_x_exceeds_char_limit(self) -> None:
        long_body = "あ" * 400
        bad_text = (
            "Hook:\nAI時代の危機です。\n\n"
            "Evidence:\n出典: https://example.com/source\n\n"
            "Strategy:\n戦略として優先順位を見直します。\n\n"
            f"Action:\nまずは行動してください。{long_body}\n"
        )
        draft = _write_temp_draft(self.base, "toolongx", bad_text)
        self.assertEqual(
            _run(
                self.base,
                "ingest-draft",
                "--week",
                WEEK,
                "--channel",
                "x",
                "--slot",
                "x-01",
                "--model",
                "gpt",
                "--file",
                str(draft),
            ),
            0,
        )

        self.assertEqual(_run(self.base, "tone-check", "--week", WEEK, "--strict"), 0)
        report = _load_json(self.base / "reports" / "tone-check" / f"{WEEK}.json")
        result = report["results"][0]
        self.assertFalse(result["pass"])
        self.assertIn("X_CHAR_LIMIT_EXCEEDED", result["reasons"])

    def test_tone_check_is_deterministic_for_same_input(self) -> None:
        draft = _write_temp_draft(self.base, "deterministic", _good_draft_text())
        self.assertEqual(
            _run(
                self.base,
                "ingest-draft",
                "--week",
                WEEK,
                "--channel",
                "note",
                "--slot",
                "note-01",
                "--model",
                "gpt",
                "--file",
                str(draft),
            ),
            0,
        )

        self.assertEqual(_run(self.base, "tone-check", "--week", WEEK, "--strict"), 0)
        first = _load_json(self.base / "reports" / "tone-check" / f"{WEEK}.json")["results"][0]

        self.assertEqual(_run(self.base, "tone-check", "--week", WEEK, "--strict"), 0)
        second = _load_json(self.base / "reports" / "tone-check" / f"{WEEK}.json")["results"][0]

        self.assertEqual(first["deterministic_pass"], second["deterministic_pass"])
        self.assertEqual(first["semantic_score"], second["semantic_score"])
        self.assertEqual(first["reasons"], second["reasons"])

    def test_two_operators_are_evaluated_with_same_criteria(self) -> None:
        gpt = _write_temp_draft(self.base, "operator_a", _good_draft_text("A"))
        claude = _write_temp_draft(self.base, "operator_b", _good_draft_text("B"))

        self.assertEqual(
            _run(
                self.base,
                "ingest-draft",
                "--week",
                WEEK,
                "--channel",
                "note",
                "--slot",
                "note-01",
                "--model",
                "gpt",
                "--file",
                str(gpt),
            ),
            0,
        )
        self.assertEqual(
            _run(
                self.base,
                "ingest-draft",
                "--week",
                WEEK,
                "--channel",
                "note",
                "--slot",
                "note-01",
                "--model",
                "claude",
                "--file",
                str(claude),
            ),
            0,
        )

        self.assertEqual(_run(self.base, "tone-check", "--week", WEEK, "--strict"), 0)
        report = _load_json(self.base / "reports" / "tone-check" / f"{WEEK}.json")
        self.assertEqual(len(report["results"]), 2)
        for result in report["results"]:
            self.assertTrue(result["deterministic_pass"])
            self.assertTrue(result["pass"])


if __name__ == "__main__":
    unittest.main()
