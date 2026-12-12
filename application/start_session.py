from application.load_paper import collect
from application.save_answer import save_answer
from application.submit_paper import prepare_submit
from application.sync_answers import goto, read_choice, sync
from domain.state_machine import advance
from ports.practice import InputSink, ScreenSource, StateStore, VisionEngine


class Practice:
    collect = collect
    save_answer = save_answer
    prepare_submit = prepare_submit
    goto = goto
    read_choice = read_choice
    sync = sync

    def __init__(
        self,
        screen: ScreenSource,
        inputs: InputSink,
        vision: VisionEngine,
        store: StateStore,
    ):
        self.screen, self.inputs, self.vision, self.store = (
            screen,
            inputs,
            vision,
            store,
        )

    def transition(self, s, state, **changes):
        s = advance(dict(s, **changes), state)
        self.store.save(s)
        return s

    def card_frame(self, frame=None):
        frame = self.screen.capture() if frame is None else frame
        if self.screen.card_closed(frame):
            self.inputs.click("card_toggle")
            self.inputs.wait(0.8)
            frame = self.screen.capture()
        return frame

    def select(self, session_id):
        s = self.store.load()
        if not s.get("id") or s["state"] == "IDLE":
            s = self.transition(
                {
                    "id": session_id,
                    "state": "IDLE",
                    "seq": 0,
                    "module": "政治理论",
                    "answers": {},
                    "synced_upto": 0,
                    "after_report": s.get("after_report", False),
                },
                "SELECTING",
            )
        if s["state"] == "SELECTING":
            for _ in range(5):
                nav = self.vision.navigation(self.screen.capture())
                if nav["page"] == "practice":
                    break
                if nav["page"] == "report" or (
                    s.get("after_report") and nav["page"] == "other"
                ):
                    self.inputs.click("back")
                    self.inputs.wait(1)
                    s = dict(s, after_report=False)
                    self.store.save(s)
                    continue
                if nav["page"] not in ("module", "all", "marxism", "resume"):
                    raise ValueError("请在粉笔打开政治理论专项练习列表")
                self.inputs.click(nav["page"])
                self.inputs.wait(1)
            else:
                raise ValueError("未进入练习")
            total = nav.get("total")
            total = 15 if total is None else total
            self.inputs.key("HOME")
            self.inputs.wait(1)
            frame = self.goto(1, total)
            if (
                self.vision.visible_number(frame, self.screen.heading_region(frame))
                != 1
            ):
                raise ValueError("无法确认顶部为第一题")
            items = self.screen.practice_questions(total) or self.collect(frame, total)
            s = self.transition(s, "PRACTICE_READY", total=total, questions=items)
        if s["state"] == "PRACTICE_READY":
            s = self.transition(s, "ANSWERING")
        return s

    def session(self, session_id):
        s = self.store.load()
        if not session_id or session_id != s.get("id"):
            raise ValueError("当前练习已变更，请刷新页面")
        return s
