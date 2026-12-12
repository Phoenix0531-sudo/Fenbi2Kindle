import re

LETTERS = tuple("ABCD")


class QuestionMismatch(ValueError):
    pass


def fingerprint(stem):
    return re.sub(r'[\s（()）。、；：，‘’“”《》"\']+', "", stem)[:40]


def fingerprint_option(text):
    # Preserve mathematical symbols, numbers and word order; OCR varies in quote width.
    return (
        re.sub(r"\s+", "", text)
        .translate(str.maketrans({c: '"' for c in "‘’“”\"'"}))
        .rstrip("。．.")
    )


def validate_question(q):
    if (
        not isinstance(q, dict)
        or not isinstance(q.get("stem"), str)
        or not 20 <= len(q["stem"].strip()) <= 600
    ):
        raise ValueError("题干识别异常，请重试")
    options = q.get("options")
    if (
        not isinstance(options, dict)
        or set(options) != set(LETTERS)
        or not all(isinstance(v, str) and v.strip() for v in options.values())
    ):
        raise ValueError("四个选项识别不完整，请重试")
    if q.get("selected") not in (None, *LETTERS) or "selected" not in q:
        raise ValueError("所选答案识别异常")
    return q
