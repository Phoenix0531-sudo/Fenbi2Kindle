"""Print local session checkpoints without operating Fenbi or exposing question text."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="查看练习状态迁移、作答数及同步断点")
    parser.add_argument("--db", type=Path, default=Path("data/fenbi2kindle.db"))
    args = parser.parse_args()
    with closing(
        sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        for n, raw in db.execute("SELECT id,payload FROM snapshot ORDER BY id"):
            s = json.loads(raw)
            print(
                n,
                s.get("id", "M1"),
                s["state"],
                len(s.get("answers", {})),
                s.get("synced_upto", 0),
            )


if __name__ == "__main__":
    main()
