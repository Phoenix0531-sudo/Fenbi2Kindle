import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock

from adapters.store.sqlite import SQLite
from application.start_session import Practice
from domain.models import fingerprint


class FirstQuestion(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = SQLite(Path(temp.name)/'test.db')
        self.screen, self.inputs, self.vision = Mock(), Mock(), Mock()
        self.app = Practice(self.screen,self.inputs,self.vision,self.store)
        self.question = dict(stem='本题为模拟测试题干以验证识别结果与客户端题目一致。',
                             options=dict(A='甲',B='乙',C='丙',D='丁'),selected=None)
        self.vision.navigation.return_value = dict(page='practice',total=9)
        self.vision.question.return_value = self.question
        self.screen.first_active.return_value = True
        self.screen.card_closed.return_value = False
        self.app.select()
        self.inputs.reset_mock()

    def test_sync_and_replay(self):
        self.vision.question.side_effect = [self.question, dict(self.question, selected='D')]
        self.assertTrue(self.app.sync(1,'D')['synced'])
        self.assertEqual(self.app.sync(1,'D')['total'],9)
        self.inputs.key.assert_called_once_with('D')
        self.assertEqual(self.store.load()['choice'],'D')

    def test_missed_jump(self):
        self.screen.first_active.return_value = False
        with self.assertRaisesRegex(ValueError,'跳转失败'):
            self.app.sync(1,'C')
        self.inputs.key.assert_not_called()
        self.assertFalse(self.store.load()['synced'])

    def test_changed_paper(self):
        self.vision.question.return_value = dict(self.question,stem=self.question['stem'][::-1])
        with self.assertRaisesRegex(ValueError,'内容不符'):
            self.app.sync(1,'A')
        self.inputs.key.assert_not_called()

    def test_resume_after_key_before_checkpoint(self):
        self.store.save(dict(self.store.load(),state='SYNCING',seq=3,choice='B',synced=False))
        self.vision.question.return_value = dict(self.question,selected='B')
        self.assertTrue(self.app.sync(3,'B')['synced'])
        self.inputs.key.assert_not_called()

    def test_fingerprint(self):
        self.assertEqual(fingerprint('《政 治》。（理）论'), '政治理论')
