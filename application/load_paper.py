from domain.models import fingerprint, validate_question


def collect(self, frame, total):
    items = {}
    strips = self.screen.question_strips(frame)
    strip = next(strips, None)
    for _ in range(max(24, total * 12)):
        if strip is None:
            self.inputs.scroll(-3)
            self.inputs.wait(0.85)
            try:
                strip = strips.send(self.screen.capture())
            except StopIteration:
                break
            continue
        for raw in self.vision.questions(strip):
            q = validate_question(dict(raw, selected=None))
            fp = fingerprint(q["stem"])
            previous = items.get(fp)
            if previous and previous["options"] != q["options"]:
                raise ValueError("重叠截图中同一题的选项不一致，请重试")
            if not previous:
                items[fp] = {
                    "number": len(items) + 1,
                    "stem": q["stem"],
                    "options": q["options"],
                }
        if len(items) > total:
            raise ValueError("识别题量超过答题卡总数，请重试")
        try:
            strip = next(strips)
        except StopIteration:
            break
    if len(items) != total:
        raise ValueError(f"识别异常，请重试（识别 {len(items)} 题，粉笔 {total} 题）")
    self.inputs.key("HOME")
    return list(items.values())
