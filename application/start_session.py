from domain.models import LETTERS, fingerprint, validate_question
from domain.state_machine import advance
from ports.practice import ScreenSource, InputSink, StateStore, VisionEngine


class Practice:
    def __init__(self, screen: ScreenSource, inputs: InputSink, vision: VisionEngine, store: StateStore):
        self.screen, self.inputs, self.vision, self.store = screen, inputs, vision, store

    def select(self):
        s = self.store.load()
        if s['state'] == 'IDLE':
            s = advance(s, 'SELECTING')
            self.store.save(s)
        if s['state'] == 'SELECTING':
            for _ in range(4):
                nav = self.vision.navigation(self.screen.capture())
                if nav['page'] == 'practice':
                    break
                if nav['page'] not in ('module', 'all'):
                    raise ValueError('请在粉笔打开政治理论专项练习列表')
                self.inputs.click(nav['page'])
                self.inputs.wait(1)
            else:
                raise ValueError('未进入练习')
            self.inputs.key('HOME')
            self.inputs.wait(1)
            frame = self.screen.capture()
            total = nav.get('total')
            total = 15 if total is None else total
            if self.screen.card_closed(frame):
                self.inputs.click('card_toggle')
                self.inputs.wait(.8)
                frame = self.screen.capture()
            if type(total) is not int or total < 1 or not self.screen.first_active(frame, total):
                raise ValueError('无法确认顶部为第一题')
            q = validate_question(self.vision.question(frame))
            s = advance(dict(s, total=total, stem=q['stem'], options=q['options']), 'PRACTICE_READY')
            self.store.save(s)
        if s['state'] == 'PRACTICE_READY':
            s = advance(s, 'ANSWERING')
            self.store.save(s)
        return s

    def observe_first(self, s):
        for _ in range(3):
            self.inputs.click('cell')
            self.inputs.wait(.8)
            frame = self.screen.capture()
            if self.screen.first_active(frame, s['total']):
                q = validate_question(self.vision.question(frame))
                if fingerprint(s['stem']) != fingerprint(q['stem']) or s['options'] != q['options']:
                    raise ValueError('第一题内容不符，已停止同步')
                return q['selected']
        raise ValueError('第 1 题跳转失败')

    def sync(self, seq, choice):
        s = self.store.load()
        if choice not in LETTERS or seq < s['seq'] or s['state'] not in ('ANSWERING', 'SYNCING'):
            raise ValueError('无效或过期的作答请求')
        if seq == s['seq']:
            if choice != s['choice']:
                raise ValueError('重复序号的答案不一致')
            if s['synced']:
                return s
        s = dict(s, choice=choice, seq=seq, synced=False)
        if s['state'] == 'ANSWERING':
            s = advance(s, 'SYNCING')
        self.store.save(s)
        for attempt in range(4):
            if self.observe_first(s) == choice:
                s = dict(s, synced=True)
                self.store.save(s)
                return s
            if attempt < 3:
                self.inputs.click('focus')
                self.inputs.key(choice)
                self.inputs.wait(.6)
        raise ValueError('粉笔未显示所选答案，请重试')
