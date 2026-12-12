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
    current = [point]
    for p in raw["paragraphs"]:
        p = p.strip()
        if not p:
            continue
        labels = re.match(r"^([A-D①-⑳]+)\s*(?:项|选项|[、.．：:]|正确|错误)", p)
        if labels:
            combined = re.match(
                r"^(?:[A-D①-⑳]+(?:[、和][A-D])*[一二三四]?(?:项|选项)?(?:正确|错误)[，、,]\s*)+",
                p,
            )
            keys = re.findall(r"[A-D①-⑳]", combined[0] if combined else labels[1])
            current = [options.setdefault(k, []) for k in dict.fromkeys(keys)]
        elif "正确答案为" in p or p.startswith(
            (
                "故正确答案",
                "故本题",
                "因此，本题",
                "正确答案为",
                "故答案",
                "所以正确答案",
            )
        ):
            current = [conclusion]
        for bucket in current:
            bucket.append(p)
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
            raw["correct"]
            and (point or raw.get("official_full"))
            and conclusion
            and (set(options) >= set(LETTERS) or set(options) >= set("①②③④"))
        ),
    }
