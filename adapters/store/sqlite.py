import json
import sqlite3
import time
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot(id INTEGER PRIMARY KEY,payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS session(id TEXT PRIMARY KEY,module TEXT NOT NULL,paper_title TEXT,state TEXT NOT NULL,total INTEGER,created_at INTEGER,updated_at INTEGER);
CREATE TABLE IF NOT EXISTS question(session_id TEXT,number INTEGER,stem TEXT,options_json TEXT,correct TEXT,PRIMARY KEY(session_id,number));
CREATE TABLE IF NOT EXISTS answer(session_id TEXT,number INTEGER,choice TEXT,synced BOOLEAN DEFAULT 0,PRIMARY KEY(session_id,number));
CREATE TABLE IF NOT EXISTS analysis(session_id TEXT,number INTEGER,point TEXT,per_option_json TEXT,conclusion TEXT,PRIMARY KEY(session_id,number));
CREATE TABLE IF NOT EXISTS action_log(id INTEGER PRIMARY KEY AUTOINCREMENT,session_id TEXT,ts INTEGER,action TEXT,params_json TEXT,screenshot_path TEXT,result TEXT,duration_ms INTEGER);
CREATE TABLE IF NOT EXISTS uimap_calibration(element TEXT PRIMARY KEY,x INTEGER,y INTEGER,calibrated_at INTEGER,confidence REAL);
"""


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class SQLite:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript(SCHEMA)

    def load(self):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT payload FROM snapshot ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return json.loads(row[0]) if row else {"state": "IDLE", "seq": 0}

    def save(self, s):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO snapshot(payload) VALUES (?)", (encode(s),))
            sid, now = s.get("id"), int(time.time())
            if not sid:
                return
            db.execute(
                """INSERT INTO session VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET
                          state=excluded.state,total=excluded.total,updated_at=excluded.updated_at""",
                (
                    sid,
                    s["module"],
                    s["module"] + "专项练习",
                    s["state"],
                    s.get("total"),
                    now,
                    now,
                ),
            )
            for q in s.get("questions", []):
                n = q["number"]
                a = s.get("analyses", {}).get(str(n), {})
                db.execute(
                    "INSERT OR REPLACE INTO question VALUES(?,?,?,?,?)",
                    (sid, n, q["stem"], encode(q["options"]), a.get("correct")),
                )
                if str(n) in s["answers"]:
                    db.execute(
                        "INSERT OR REPLACE INTO answer VALUES(?,?,?,?)",
                        (sid, n, s["answers"][str(n)], n <= s["synced_upto"]),
                    )
                if a.get("complete"):
                    db.execute(
                        "INSERT OR REPLACE INTO analysis VALUES(?,?,?,?,?)",
                        (sid, n, a["point"], encode(a["per_option"]), a["conclusion"]),
                    )

    def log(self, session_id, record):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO action_log(session_id,ts,action,params_json,screenshot_path,result,duration_ms) VALUES(?,?,?,?,?,?,?)",
                (
                    session_id,
                    record["ts"],
                    record["action"],
                    encode(record["params"]),
                    record["screenshot"],
                    str(record["result"]),
                    record["duration_ms"],
                ),
            )
            db.execute(
                "DELETE FROM action_log WHERE ts < ?", (time.time() - 30 * 86400,)
            )
