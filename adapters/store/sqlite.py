from contextlib import closing
import json
import sqlite3


class SQLite:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS snapshot (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)')

    def load(self):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute('SELECT payload FROM snapshot ORDER BY id DESC LIMIT 1').fetchone()
        return json.loads(row[0]) if row else dict(state='IDLE', seq=0, choice=None, synced=False)

    def save(self, session):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('INSERT INTO snapshot(payload) VALUES (?)', (json.dumps(session, ensure_ascii=False),))
