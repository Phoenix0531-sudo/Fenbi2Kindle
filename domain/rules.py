import re

from domain.models import LETTERS


def parse_submission(value):
    result = {}
    for item in value.split(","):
        if not re.fullmatch(r"[1-9][0-9]*[ABCD]", item) or item[:-1] in result:
            raise ValueError("提交答案格式错误")
        result[item[:-1]] = item[-1]
    return result


def structure_analysis(raw):
    point, options, conclusion = [], {}, []
    current = point
    for p in raw["paragraphs"]:
        p = p.strip()
        if not p:
            continue
        m = re.match(r"^([ABCD])\s*(?:项|选项|[、.．：:])", p)
        if m:
            current = options.setdefault(m[1], [])
        elif p.startswith(
            (
                "故正确答案",
                "故本题",
                "因此，本题",
                "正确答案为",
                "故答案",
                "所以正确答案",
            )
        ):
            current = conclusion
        current.append(p)
    return {
        "number": raw["number"],
        "correct": raw["correct"],
        "point": "\n".join(point),
        "per_option": {k: "\n".join(v) for k, v in options.items()},
        "conclusion": "\n".join(conclusion),
        "elapsed": raw.get("elapsed", ""),
        "accuracy": raw.get("accuracy", ""),
        "paragraphs": raw["paragraphs"],
        "complete": bool(
            raw["correct"] and point and conclusion and set(options) == set(LETTERS)
        ),
    }
