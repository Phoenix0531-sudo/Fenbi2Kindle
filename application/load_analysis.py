from domain.rules import structure_analysis


class Review:
    def __init__(self, practice):
        self.app = practice
        self.screen, self.inputs = practice.screen, practice.inputs
        self.vision, self.store = practice.vision, practice.store

    def submit(self, s):
        frame = self.screen.capture()
        page = self.vision.navigation(frame)["page"]
        if page == "resume" and s.get("confirm_pending"):
            self.inputs.click("resume")
            self.inputs.wait(0.8)
            frame = self.screen.capture()
            page = self.vision.navigation(frame)["page"]
        if page == "practice":
            if s.get("confirm_pending"):
                s = dict(s, confirm_pending=False)
                self.store.save(s)
                s = self.app.sync(s)
            self.inputs.click("submit")
            self.inputs.wait(1.5)
            frame = self.screen.capture()
            page = self.vision.navigation(frame)["page"]
        if page == "missing":
            self.inputs.click("cancel")
            self.inputs.wait(0.8)
            s = dict(s, synced_upto=0, confirm_pending=False)
            self.store.save(s)
            raise ValueError("交卷提示漏答，已取消。点重试仅补录有差异的答案")
        if page == "confirm":
            s = dict(s, confirm_pending=True)
            self.store.save(s)
            self.inputs.click("confirm")
            self.inputs.wait(3)
            frame = self.screen.capture()
            page = self.vision.navigation(frame)["page"]
        if page != "report":
            raise ValueError("仍未出现粉笔报告，请检查交卷提示后重试")
        stats = self.vision.report(frame, s["total"])
        if stats["answered"] != s["total"]:
            raise ValueError("粉笔报告显示漏答，请核对官方报告")
        card_frame = self.app.card_frame(frame)
        distribution = self.screen.cards(card_frame, s["total"])
        if (
            set(distribution) <= {"right", "wrong"}
            and distribution.count("right") == stats["correct"]
            and stats["answered"] == s["total"]
        ):
            stats["distribution"] = distribution
        else:
            stats["distribution"] = self.vision.report_card(
                card_frame, s["total"], stats["correct"]
            )
        return self.app.transition(s, "SUBMITTED", result=stats, analyses={})

    def analyse(self, s):
        if s["state"] == "SUBMITTED":
            s = self.app.transition(s, "ANALYZING")
        if s.get("analysis_done"):
            return s
        analyses = dict(s["analyses"])
        for raw in self.screen.report_analyses(s["questions"]):
            key = str(raw["number"])
            right = s["result"]["distribution"][raw["number"] - 1] == "right"
            if (raw["correct"] == s["answers"][key]) == right:
                analyses[key] = structure_analysis(raw)
        done = sum(a["complete"] for a in analyses.values()) == s["total"]
        s = dict(s, analyses=analyses, analysis_done=done)
        self.store.save(s)
        if done:
            return s
        self.inputs.key("HOME")
        self.inputs.wait(1)
        frame = self.screen.capture()
        context = 0
        for _ in range(s["total"] * 12 + 12):
            view = self.vision.analyse_view(frame, s["questions"], context)
            if view.get("collapse") is not None:
                self.inputs.click(view["collapse"])
                self.inputs.wait(0.6)
                collapsed = self.screen.capture()
                if self.screen.position(collapsed) != self.screen.position(frame):
                    frame = collapsed
                    continue
            for raw in view["items"]:
                context = raw["number"]
                key = str(raw["number"])
                old = analyses.get(key)
                if old and old["complete"]:
                    continue
                if old:
                    raw = dict(
                        raw,
                        correct=raw["correct"] or old["correct"],
                        accuracy=raw.get("accuracy") or old["accuracy"],
                        elapsed=raw.get("elapsed") or old["elapsed"],
                        paragraphs=list(
                            dict.fromkeys(old["paragraphs"] + raw["paragraphs"])
                        ),
                    )
                candidate = structure_analysis(raw)
                is_right = s["result"]["distribution"][raw["number"] - 1] == "right"
                if (
                    candidate["correct"]
                    and (candidate["correct"] == s["answers"][key]) != is_right
                ):
                    continue
                analyses[key] = candidate
            done = sum(a["complete"] for a in analyses.values()) == s["total"]
            s = dict(s, analyses=analyses, analysis_done=done)
            self.store.save(s)
            if done:
                return s
            self.inputs.scroll(-2)
            self.inputs.wait(0.6)
            following = self.screen.capture()
            if self.screen.position(frame) == self.screen.position(following):
                break
            frame = following
        raise ValueError("部分解析未能完整核对，可重试读取解析")
