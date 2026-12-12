import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from adapters.store.sqlite import SQLite
from application.load_analysis import Review
from application.start_session import Practice
from domain.rules import parse_submission


class FullRound(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = SQLite(Path(self.tmp.name) / "test.db")
        self.screen, self.inputs, self.vision = Mock(), Mock(), Mock()
        self.app = Practice(self.screen, self.inputs, self.vision, self.store)
        self.review = Review(self.app)
        self.total = 6
        self.items = [
            {
                "stem": f"第{i}道模拟测试题干以验证识别结果与客户端题目完全一致。",
                "options": {"A": "甲", "B": "乙", "C": "丙", "D": "丁"},
            }
            for i in range(1, self.total + 1)
        ]
        self.actual = {}
        self.at = 1
        self.page = "practice"
        self.vision.navigation.side_effect = lambda _: {
            "page": self.page,
            "total": self.total,
            "answered": len(self.actual),
        }
        self.screen.question_strips.side_effect = lambda f: iter(self.items)
        self.vision.questions.side_effect = lambda item: [item]
        self.vision.visible_number.side_effect = lambda f, region: self.at
        self.screen.card_closed.return_value = False
        self.screen.report_analyses.return_value = []
        self.screen.practice_questions.return_value = []
        self.screen.active.side_effect = lambda f, n: self.at
        self.inputs.cell.side_effect = lambda n: setattr(self, "at", n)
        self.vision.verify_question.side_effect = lambda f, check: check(
            dict(self.items[self.at - 1], selected=self.actual.get(self.at))
        )
        self.screen.confirmed_click.side_effect = lambda before, after, choice: (
            self.actual.get(self.at) == choice
        )
        self.screen.option_point.side_effect = lambda frame, choice: choice
        self.inputs.click.side_effect = self.click

    def click(self, target):
        if target in ("A", "B", "C", "D"):
            self.actual[self.at] = target
        if target == "submit":
            self.page = "confirm"
        if target == "confirm":
            self.page = "report"

    def answer(self):
        self.app.select("test")
        for i in range(1, self.total + 1):
            self.app.save_answer("test", i, i, "B")
        return self.app.prepare_submit(
            "test", 8, {str(i): "B" for i in range(1, self.total + 1)}
        )

    def test_full_round_and_report(self):
        s = self.app.sync(self.answer())
        self.assertEqual(s["synced_upto"], self.total)
        self.assertEqual(list(self.actual.values()), ["B"] * self.total)
        self.screen.cards.return_value = ["right"] * self.total
        self.vision.report.return_value = {
            "total": self.total,
            "answered": self.total,
            "correct": self.total,
            "elapsed": "10分",
        }
        s = self.review.submit(s)
        self.vision.analyse_view.return_value = {
            "items": [
                {
                    "number": i,
                    "correct": "B",
                    "paragraphs": [
                        "本题考查测试",
                        "A项错误",
                        "B项正确",
                        "C项错误",
                        "D项错误",
                        "故正确答案为B。",
                    ],
                }
                for i in range(1, self.total + 1)
            ]
        }
        s = self.review.analyse(s)
        self.assertTrue(s["analysis_done"])
        self.assertEqual(s["analyses"]["6"]["per_option"]["B"], "B项正确")
        self.assertEqual(s, self.store.load())

    def test_resume_after_click(self):
        self.actual[1] = "B"
        self.app.sync(self.answer())
        self.assertEqual(
            sum(c.args == ("B",) for c in self.inputs.click.call_args_list), 5
        )

    def test_sync_resumes_after_process_restarts(self):
        s = self.answer()
        deliver = self.inputs.click.side_effect

        def stop_after_delivery(key):
            deliver(key)
            if self.at == 3 and key == "B":
                raise OSError("interrupted after click delivery")

        self.inputs.click.side_effect = stop_after_delivery
        with self.assertRaisesRegex(OSError, "interrupted"):
            self.app.sync(s)
        self.assertEqual(self.store.load()["synced_upto"], 2)
        self.assertEqual(self.actual, {1: "B", 2: "B", 3: "B"})
        self.inputs.click.side_effect = deliver
        self.inputs.click.reset_mock()
        reopened = SQLite(self.store.path)
        app = Practice(self.screen, self.inputs, self.vision, reopened)
        self.assertEqual(app.sync(reopened.load())["synced_upto"], self.total)
        self.assertEqual(self.inputs.click.call_count, 3)
        self.assertEqual(len(self.actual), self.total)

    def test_report_retry_does_not_confirm_again(self):
        s = self.app.sync(self.answer())
        stats = {
            "total": self.total,
            "answered": self.total,
            "correct": self.total,
            "elapsed": "10分",
        }
        self.vision.report.side_effect = [ValueError("recognition failed"), stats]
        self.screen.cards.return_value = ["right"] * self.total
        with self.assertRaisesRegex(ValueError, "recognition failed"):
            self.review.submit(s)
        checkpoint = self.store.load()
        self.assertTrue(checkpoint["confirm_pending"])
        repeated = self.app.prepare_submit(
            "test", checkpoint["seq"], checkpoint["answers"]
        )
        self.assertEqual(
            self.review.submit(self.app.sync(repeated))["state"], "SUBMITTED"
        )
        self.assertEqual(
            self.inputs.click.call_args_list.count(unittest.mock.call("confirm")), 1
        )

    def test_wrong_highlight_aborts(self):
        s = self.answer()
        self.screen.active.side_effect = lambda f, n: None
        self.vision.visible_number.side_effect = lambda f, region: None
        with self.assertRaisesRegex(ValueError, "跳转失败"):
            self.app.sync(s)
        self.assertFalse(self.actual)

    def test_mismatch_aborts(self):
        s = self.answer()
        self.items[0]["stem"] = (
            "这是完全不同的题干内容用来验证跨练习时禁止同步到错误的题目"
        )
        with self.assertRaisesRegex(ValueError, "内容不符"):
            self.app.sync(s)
        self.assertFalse(self.actual)

    def test_incomplete_capture(self):
        self.total += 1
        with self.assertRaisesRegex(ValueError, "识别异常"):
            self.app.select("test")
        self.assertEqual(self.store.load()["state"], "SELECTING")

    def test_stale_answer_and_incomplete_submission(self):
        self.app.select("test")
        self.app.save_answer("test", 2, 1, "A")
        self.assertEqual(self.app.save_answer("test", 1, 1, "B")["answers"], {"1": "A"})
        with self.assertRaisesRegex(ValueError, "未齐"):
            self.app.prepare_submit("test", 3, {"1": "A"})
        with self.assertRaises(ValueError):
            parse_submission("1A,1B")
        self.assertFalse(self.actual)
