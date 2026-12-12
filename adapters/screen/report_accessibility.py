import json
import re
import subprocess
from pathlib import Path

from adapters.screen.printwindow import u
from domain.models import fingerprint


def read_report(window, questions):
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
        return parse_report(json.loads(response.stdout), questions)
    except (OSError, subprocess.SubprocessError, ValueError):
        return []


def parse_report(rows, questions):
    result = []
    for index, (path, text) in enumerate(rows):
        if text != "解析" or index + 1 == len(rows):
            continue
        section = path[:-3]
        analysis = section.rsplit("/", 1)[0]
        info = analysis.rsplit("/", 2)[0]
        siblings = [(p, t) for p, t in rows if p.startswith(info + "/")]
        matches = [
            q
            for q in questions
            if any(fingerprint(t) == fingerprint(q["stem"]) for _, t in siblings)
        ]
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
                dict(number=matches[0]["number"], paragraphs=paragraphs, **header)
            )
    return result
