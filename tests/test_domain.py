import unittest
from pathlib import Path

from domain.models import fingerprint, validate_question
from domain.rules import structure_analysis
from domain.state_machine import advance


class Rules(unittest.TestCase):
    def test_fingerprint_ignores_formatting(self):
        self.assertEqual(fingerprint("《政 治》。（理）论"), "政治理论")

    def test_rejects_incomplete_option_set(self):
        with self.assertRaises(ValueError):
            validate_question(
                {"stem": "题干" * 15, "options": {"A": "甲"}, "selected": None}
            )

    def test_rejects_illegal_transition(self):
        with self.assertRaises(ValueError):
            advance({"state": "IDLE"}, "SUBMITTED")

    def test_analysis_fragment_stays_pending(self):
        a = structure_analysis(
            {"number": 1, "correct": None, "paragraphs": ["本题考查测试", "A项错误"]}
        )
        self.assertFalse(a["complete"])

    def test_kindle_bundle(self):
        path = Path(__file__).resolve().parents[1] / "web/index.html"
        self.assertLessEqual(path.stat().st_size, 30 * 1024)
        script = path.read_text("utf8").split("<script>")[1].split("</script>")[0]
        self.assertNotRegex(script, r"\b(let|const|Promise|fetch|async)\b|=>|`")
