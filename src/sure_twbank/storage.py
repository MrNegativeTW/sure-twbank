import json
import secrets
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict


class Storage:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS drafts (
                    id TEXT PRIMARY KEY, owner TEXT NOT NULL, digest TEXT NOT NULL,
                    bank TEXT NOT NULL, document TEXT NOT NULL, account TEXT,
                    selected TEXT, status TEXT NOT NULL DEFAULT 'draft', import_id TEXT,
                    UNIQUE(owner, digest)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS one_submission
                    ON drafts(digest, account) WHERE status <> 'draft';
                CREATE TABLE IF NOT EXISTS preferences (
                    owner TEXT, bank TEXT, card TEXT, account TEXT NOT NULL,
                    PRIMARY KEY(owner, bank, card)
                );
            """)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def save(self, owner, digest, bank, statement):
        with self.connection() as db:
            identifier = secrets.token_urlsafe(24)
            db.execute("""INSERT INTO drafts(id,owner,digest,bank,document) VALUES(?,?,?,?,?)
                          ON CONFLICT(owner,digest) DO NOTHING""",
                       (identifier, owner, digest, bank, json.dumps(asdict(statement), ensure_ascii=False)))
            return db.execute("SELECT id FROM drafts WHERE owner=? AND digest=?", (owner, digest)).fetchone()[0]

    def get(self, owner, identifier):
        with self.connection() as db:
            result = db.execute("SELECT * FROM drafts WHERE owner=? AND id=?", (owner, identifier)).fetchone()
        if result:
            data = dict(result)
            data["document"] = json.loads(data["document"])
            return data

    def preference(self, owner, bank, card):
        with self.connection() as db:
            row = db.execute("SELECT account FROM preferences WHERE owner=? AND bank=? AND card=?",
                             (owner, bank, card)).fetchone()
            return row[0] if row else None

    def claim(self, owner, identifier, account, selection, bank, card):
        with self.connection() as db:
            try:
                changed = db.execute("""UPDATE drafts SET account=?, selected=?, status='submitting'
                                        WHERE id=? AND owner=? AND status='draft'""",
                                     (account, json.dumps(selection), identifier, owner)).rowcount
            except sqlite3.IntegrityError:
                return False
            if changed:
                db.execute("INSERT OR REPLACE INTO preferences VALUES(?,?,?,?)", (owner, bank, card, account))
            return bool(changed)

    def record(self, owner, identifier, status, import_id=None):
        with self.connection() as db:
            db.execute("UPDATE drafts SET status=?,import_id=COALESCE(?,import_id) WHERE owner=? AND id=?",
                       (status, import_id, owner, identifier))
