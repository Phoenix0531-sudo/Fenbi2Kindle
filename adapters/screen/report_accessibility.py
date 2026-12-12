import json
import re
import subprocess
from pathlib import Path

from adapters.screen.printwindow import u
from domain.models import LETTERS, fingerprint


def read_rows(window):
    hwnd = window.ready()
    child = u.FindWindowExW(hwnd, 0, "Chrome_RenderWidgetHostHWND", None)
    if not child:
        return []
    script = Path(__file__).with_name("report_accessibility.ps1")
    command = [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-File",
        str(script),
        "-Window",
        str(child),
    ]
    try:
        response = subprocess.run(
            command, capture_output=True, encoding="utf-8", timeout=15, check=True
        )
        return json.loads(response.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return []


def read_report(window, questions):
    return parse_report(read_rows(window), questions)


def read_practice(window, total):
    rows = read_rows(window)
    questions = []
    for index, (path, label) in enumerate(rows[:-1]):
        if label != str(len(questions) + 1) + "." or rows[index + 1][1] != "单选题":
            continue
        body = path.rsplit("/", 3)[0] + "/1/"
        fields = [value for p, value in rows[index + 2 :] if p.startswith(body)]
        try:
            first = fields.index("A")
        except ValueError:
            return []
        if not first or fields[first::2] != list(LETTERS) or len(fields[first:]) != 8:
            return []
        questions.append(
            {
                "number": len(questions) + 1,
                "stem": "\n".join(fields[:first]),
                "options": dict(zip(LETTERS, fields[first + 1 :: 2])),
            }
        )
    return questions if len(questions) == total else []


def parse_report(rows, questions):
    result = []
    for index, (path, text) in enumerate(rows):
        if text != "解析" or index + 1 == len(rows):
            continue
        section = path[:-3]
        analysis = section.rsplit("/", 1)[0]
        info = analysis.rsplit("/", 2)[0]
        siblings = [(p, t) for p, t in rows if p.startswith(info + "/")]
        stem_parts = []
        for node, value in siblings:
            if not node.startswith(info + "/0/") or value == "A":
                break
            stem_parts.append(value)
        stem_key = fingerprint("".join(stem_parts))
        matches = [q for q in questions if fingerprint(q["stem"]) == stem_key]
        if len(matches) != 1:
            continue
        header = {}
        text_rows = [
            t
            for p, t in siblings
            if p.startswith(info + "/") and not p.startswith(analysis + "/")
        ]
        for label, key, pattern in [
            ("正确答案", "correct", r"[ABCD]"),
            ("全站正确率", "accuracy", r"\d+%"),
            ("答题用时", "elapsed", r"(?:\d+[时分秒])+"),
        ]:
            if label in text_rows:
                preceding = "".join(
                    text_rows[
                        max(0, text_rows.index(label) - 6) : text_rows.index(label)
                    ]
                )
                match = re.search(pattern + "$", preceding)
                if match:
                    header[key] = match.group()
        paragraphs = [
            t for p, t in siblings if p.startswith(analysis + "/") and p != path
        ]
        if paragraphs and "correct" in header:
            result.append(
                dict(
                    number=matches[0]["number"],
                    paragraphs=paragraphs,
                    official_full=True,
                    **header,
                )
            )
    return result
