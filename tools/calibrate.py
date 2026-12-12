"""Run from the repository root with python -m tools.calibrate."""

import argparse
import sqlite3
import time
import tomllib
from contextlib import closing
from pathlib import Path

from adapters.screen.printwindow import Window
from adapters.store.sqlite import SQLite


def main():
    parser = argparse.ArgumentParser(
        description="保存彩色窗口截图，核对窗口内坐标与答题卡识别"
    )
    parser.add_argument("--total", type=int, default=15)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    layout = tomllib.loads((root / "adapters/uimap/uimap.toml").read_text("utf8"))
    window = Window(layout)
    frame = window.capture()
    directory = root / "data"
    directory.mkdir(exist_ok=True)
    image = directory / "calibration.png"
    frame.save(image)
    cells = window.cards(frame, args.total)
    print(f"{image} · {frame.size} · {cells}")
    SQLite(directory / "fenbi2kindle.db")
    with closing(sqlite3.connect(directory / "fenbi2kindle.db")) as db, db:
        for key, value in layout.items():
            if isinstance(value, list) and len(value) == 2:
                db.execute(
                    "INSERT OR REPLACE INTO uimap_calibration VALUES(?,?,?,?,?)",
                    (key, *value, int(time.time()), None),
                )


if __name__ == "__main__":
    main()
