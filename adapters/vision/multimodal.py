import base64
import io
import json
from urllib.request import Request, urlopen

from domain.models import LETTERS, QuestionMismatch, validate_question

QUESTION = '{"stem":"完整题干","options":{"A":"全文","B":"全文","C":"全文","D":"全文"},"selected":null}'


def object_with(key, allowed):
    def check(v):
        if not isinstance(v, dict) or v.get(key) not in allowed:
            raise ValueError("识别格式异常")
        return v

    return check


def array_of(check):
    def valid(v):
        if not isinstance(v, list):
            raise TypeError("识别格式异常")
        return [check(item) for item in v]

    return valid


class Vision:
    def __init__(self, config, layout):
        self.layout = layout
        self.config = config
        self.failed_image = None

    def ask(self, image, prompt, validate):
        buf = io.BytesIO()
        image.save(buf, "PNG")
        data = buf.getvalue()
        url = "data:image/png;base64," + base64.b64encode(data).decode("ascii")
        content = [
            {
                "type": "text",
                "text": "只输出JSON。逐字抄录，不总结，不推测答案。" + prompt,
            },
            {"type": "image_url", "image_url": {"url": url}},
        ]
        models = self.config["models"]
        last_error = None
        for model in (models[0], models[1], models[1]):
            payload = {
                "model": model,
                "temperature": 0,
                "messages": [{"role": "user", "content": content}],
            }
            req = Request(
                self.config["url"],
                json.dumps(payload).encode(),
                {
                    "Authorization": "Bearer " + self.config["token"],
                    "Content-Type": "application/json",
                },
            )
            try:
                with urlopen(req, timeout=45) as res:
                    text = json.load(res)["choices"][0]["message"]["content"].strip()
                if text.startswith("```") and text.endswith("```"):
                    text = text.split("\n", 1)[1][:-3].strip()
                value = validate(json.loads(text))
                self.failed_image = None
                return value
            except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                if isinstance(exc, QuestionMismatch):
                    last_error = exc
        self.failed_image = data
        if last_error:
            raise last_error
        raise ValueError("识别异常，请直接看图")

    def navigation(self, frame):
        def valid(v):
            v = object_with(
                "page", ("practice", "report", "resume", "confirm", "missing", "other")
            )(v)
            if v["page"] == "practice":
                for key in ("total", "answered"):
                    n = v.get(key)
                    if n is not None and (type(n) is not int or n < 0 or n > 1000):
                        raise ValueError("答题卡识别异常")
            return v

        nav = self.ask(
            frame,
            '识别当前页面，返回 {"page":"…","answered":null,"total":null}。中央作答已暂停弹窗为resume，如弹窗提示还有未答题为missing，普通确认交卷弹窗为confirm，已交卷练习报告为report，正在作答且题目上方可见交卷按钮为practice，其余页面为other。仅practice填写答题卡标题旁数字x/N，answered=x，total=N；不可见填null。',
            valid,
        )
        if nav["page"] != "other":
            return nav
        panel = frame.crop(self.layout["module_panel"])
        return self.ask(
            panel,
            '这是专项练习列表局部图。若政治理论已展开，优先查看全部行：右侧为去练习返回 {"page":"all"}；右侧为继续上次且下一行马克思主义右侧为去练习，返回 {"page":"marxism"}。若政治理论折叠返回 {"page":"module"}，其余返回 {"page":"other"}。',
            object_with("page", ("module", "all", "marxism", "other")),
        )

    def visible_number(self, frame, region):
        def valid(v):
            n = v.get("printed")
            if n is not None and type(n) is not int:
                raise ValueError("题号无法核验")
            return n

        return self.ask(
            frame.crop(region),
            '只读图上明确印在单选题标签左侧的数字。返回 {"printed":数字}。不可见填null，禁止推断。',
            valid,
        )

    def questions(self, frame):
        return self.ask(
            frame,
            "按从上到下抄录所有完整可见的题。不要抄界面题号、题型标签，不要补被裁掉的文字。每题为 "
            + QUESTION
            + "，selected统一填null。返回JSON数组。",
            array_of(validate_question),
        )

    def question(self, frame, expected):
        return self.ask(
            frame,
            "请在本屏找到题干以「"
            + expected[:36]
            + "」开头的完整题，逐字抄录，返回 "
            + QUESTION
            + "。找不到完整匹配题返回 {}。selected为实际蓝色已选选项标签，没选填null。不要把题号和题型抄进题干，不要把选项标签抄进选项文字。",
            validate_question,
        )

    def verify_question(self, frame, check):
        return self.ask(
            frame,
            "只抄录截图中唯一的完整题。忽略题号和题型标签。返回 "
            + QUESTION
            + "。selected 为实际蓝色选项标签，无已选填null。按屏幕逐字抄录，包括选项末尾标点；不要自行改写或补字。",
            check,
        )

    def report(self, frame, total):
        def valid(v):
            if not isinstance(v, dict) or any(
                type(v.get(k)) is not int for k in ("total", "correct", "answered")
            ):
                raise ValueError("报告格式异常")
            if v["total"] != total or not 0 <= v["correct"] <= v["answered"] <= total:
                raise ValueError("报告统计异常")
            if not isinstance(v.get("elapsed"), str):
                raise TypeError("缺少报告用时")
            return v

        return self.ask(
            frame,
            '从已交卷报告的考试情况抄录 {"total":共计,"correct":答对,"answered":已答数,"elapsed":"总用时原文"}。数字为整数。',
            valid,
        )

    def report_card(self, frame, total, correct):
        def valid(v):
            if (
                not isinstance(v, list)
                or len(v) != total
                or any(x not in ("right", "wrong") for x in v)
                or v.count("right") != correct
            ):
                raise ValueError("报告答题卡与统计不一致")
            return v

        return self.ask(
            frame,
            "从已交卷界面读取正在展开的答题卡每一格颜色，按数字顺序返回 JSON 字符串数组。绿色 right，红色 wrong。不可见或无法确定则返回空数组。",
            valid,
        )

    def analyse_view(self, frame, questions, context):
        def valid(v):
            if not isinstance(v, dict) or not isinstance(v.get("items"), list):
                raise TypeError("解析格式异常")
            toggle = v.get("collapse")
            if toggle is not None and not (
                isinstance(toggle, list)
                and len(toggle) == 2
                and all(type(i) is int for i in toggle)
            ):
                raise ValueError("视频折叠位置不明")
            for a in v["items"]:
                if type(a.get("number")) is not int or not 1 <= a["number"] <= len(
                    questions
                ):
                    raise ValueError("解析题号异常")
                if (
                    a.get("correct") not in (*LETTERS, None)
                    or not isinstance(a.get("paragraphs"), list)
                    or not all(isinstance(p, str) for p in a["paragraphs"])
                ):
                    raise ValueError("解析内容异常")
            return v

        titles = [(q["number"], q["stem"][:40]) for q in questions]
        return self.ask(
            frame,
            '这是本轮粉笔报告。返回 {"collapse":null,"items":[]}。如可见已展开的解析视频区域且有明确收起箭头，collapse 给出该箭头在原图像素中的[x,y]；没有则null。绝不点播放器。按已显示题号或以下题干对照定位题目：'
            + json.dumps(titles, ensure_ascii=False)
            + "。屏首承接上屏第"
            + str(context)
            + '题，0表示未知。逐字抄录各题解析所有完整自然段，含考点、选项和结论。每条 {"number":题号,"correct":"实际显示正确答案字母，未出现填null","accuracy":"正确率或空串","elapsed":"用时或空串","paragraphs":["逐段全文"]}。看不清或无法定位就跳过。不要创作解析。',
            valid,
        )
