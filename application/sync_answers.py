from domain.models import (
    LETTERS,
    QuestionMismatch,
    fingerprint,
    fingerprint_option,
    validate_question,
)


def goto(self, number, total):
    self.card_frame()
    for _ in range(3):
        self.inputs.cell(number)
        self.inputs.wait(0.8)
        frame = self.screen.capture()
        active = self.screen.active(frame, total)
        printed = self.vision.visible_number(frame, self.screen.heading_region(frame))
        if printed == number or (printed is None and active == number):
            return frame
    raise ValueError(f"第 {number} 题跳转失败")


def read_choice(self, frame, question):
    def check(raw):
        observed = validate_question(raw)
        different = [
            k
            for k in LETTERS
            if fingerprint_option(observed["options"][k])
            != fingerprint_option(question["options"][k])
        ]
        if fingerprint(observed["stem"]) != fingerprint(question["stem"]):
            different.insert(0, "题干")
        if different:
            raise QuestionMismatch(
                f"第 {question['number']} 题内容不符（{'、'.join(different)}），已停止同步"
            )
        return observed["selected"]

    return self.vision.verify_question(self.screen.question_region(frame), check)


def sync(self, s):
    total = s["total"]
    if s.get("confirm_pending"):
        return s
    resumed_report = s["synced_upto"] == total
    nav = self.vision.navigation(self.screen.capture())
    if resumed_report and nav["page"] == "report":
        return s
    if nav["page"] == "resume":
        self.inputs.click("resume")
        self.inputs.wait(0.8)
    elif nav["page"] not in ("practice", "confirm"):
        raise ValueError("请切回本轮粉笔练习")
    if nav["page"] == "confirm":
        self.inputs.key("ESC")
        self.inputs.wait(0.6)
    official = self.screen.practice_questions(total)
    matching = len(official) == total and all(
        a["number"] == b["number"]
        and fingerprint_option(a["stem"]) == fingerprint_option(b["stem"])
        and all(
            fingerprint_option(a["options"][k]) == fingerprint_option(b["options"][k])
            for k in LETTERS
        )
        for a, b in zip(official, s["questions"])
    )
    for q in s["questions"][s["synced_upto"] :]:
        n = q["number"]
        choice = s["answers"][str(n)]
        for attempt in range(4):
            frame = self.goto(n, total)
            actual = (
                self.screen.selected_option(frame)
                if matching
                else self.read_choice(frame, q)
            )
            if actual == choice:
                s = dict(s, synced_upto=n)
                self.store.save(s)
                break
            if attempt == 3:
                raise ValueError(
                    f"第 {n} 题未同步：Kindle 选择 {choice}，粉笔仍显示 {actual or '未选'}；答案已保存"
                )
            self.inputs.click(self.screen.option_point(frame, choice))
            self.inputs.wait(0.6)
            if self.screen.confirmed_click(frame, self.screen.capture(), choice):
                s = dict(s, synced_upto=n)
                self.store.save(s)
                break
    nav = self.vision.navigation(self.screen.capture())
    if nav.get("answered") != total:
        differences = [
            q["number"]
            for q in s["questions"]
            if self.read_choice(self.goto(q["number"], total), q)
            != s["answers"][str(q["number"])]
        ]
        if differences:
            s = dict(s, synced_upto=min(differences) - 1)
            self.store.save(s)
            raise ValueError("答题卡仍有差异，请重试同步")
        raise ValueError("答题卡尚未确认全部作答，请重试")
    return s
