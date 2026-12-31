"""Durable SQLite build queue: survives restarts, keeps history."""
import json, sqlite3, time, uuid
from contextlib import contextmanager
from pathlib import Path

class BuildQueue:
    def __init__(self, db_path="data/build_queue.sqlite3"):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as c:
            c.execute("""CREATE TABLE IF NOT EXISTS build_jobs(id TEXT PRIMARY KEY,user_id INTEGER NOT NULL,project_id TEXT,kind TEXT NOT NULL,payload TEXT NOT NULL,status TEXT NOT NULL,created REAL NOT NULL,updated REAL NOT NULL,lease_until REAL,attempts INTEGER NOT NULL DEFAULT 0,error TEXT,result TEXT)""")
            if "priority" not in [r["name"] for r in c.execute("PRAGMA table_info(build_jobs)")]:
                c.execute("ALTER TABLE build_jobs ADD COLUMN priority INTEGER NOT NULL DEFAULT 0")
            c.execute("CREATE INDEX IF NOT EXISTS ix_build_status ON build_jobs(status,created)")

    @contextmanager
    def _db(self):
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    def enqueue(self, user_id, kind, payload, project_id=None, priority=0):
        now, jid = time.time(), uuid.uuid4().hex[:12]
        with self._db() as c:
            c.execute("INSERT INTO build_jobs(id,user_id,project_id,kind,payload,status,created,updated,priority) "
                      "VALUES(?,?,?,?,?,'pending',?,?,?)",
                      (jid, int(user_id), project_id, kind, json.dumps(payload), now, now, priority))
        return jid

    def get(self, job_id):
        with self._db() as c:
            row = c.execute("SELECT * FROM build_jobs WHERE id=?", (job_id,)).fetchone()
            return dict(row) if row else None

    def mark(self, job_id, status, error=None):
        with self._db() as c:
            c.execute("UPDATE build_jobs SET status=?,error=?,updated=?,lease_until=NULL,"
                      "attempts=attempts+(?='running') WHERE id=?",
                      (status, str(error)[:8000] if error else None, time.time(), status, job_id))

    def recover(self, max_attempts=3, force=False):
        """force=True at process start: nothing can still be running in a single-process bot."""
        now = time.time()
        where = "status='running'" + ("" if force else " AND lease_until<?")
        extra = () if force else (now,)
        with self._db() as c:
            c.execute(f"UPDATE build_jobs SET status='failed',error='too many restarts',updated=? "
                      f"WHERE {where} AND attempts>=?", (now, *extra, max_attempts))
            return c.execute(f"UPDATE build_jobs SET status='pending',lease_until=NULL,updated=? WHERE {where}",
                             (now, *extra)).rowcount

    def pending(self):
        with self._db() as c:
            return [dict(r) for r in c.execute(
                "SELECT * FROM build_jobs WHERE status='pending' ORDER BY priority DESC,created")]

    def claim(self, lease_seconds=900):
        now = time.time()
        with self._db() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM build_jobs WHERE status='pending' ORDER BY priority DESC,created LIMIT 1").fetchone()
            if not row:
                return None
            c.execute("UPDATE build_jobs SET status='running',attempts=attempts+1,updated=?,lease_until=? WHERE id=?",
                      (now, now + lease_seconds, row["id"]))
            return dict(row)

    def complete(self, job_id, result):
        with self._db() as c:
            c.execute("UPDATE build_jobs SET status='success',result=?,updated=?,lease_until=NULL WHERE id=?",
                      (json.dumps(result), time.time(), job_id))

    def fail(self, job_id, error, retry=True, max_attempts=3):
        row = self.get(job_id)
        if row:
            self.mark(job_id, "pending" if retry and row["attempts"] < max_attempts else "failed", error)

    def counts(self):
        with self._db() as c:
            return dict(c.execute("SELECT status,COUNT(*) FROM build_jobs GROUP BY status").fetchall())

    def list(self, user_id=None, limit=50):
        with self._db() as c:
            rows = (c.execute("SELECT * FROM build_jobs ORDER BY created DESC LIMIT ?", (limit,)) if user_id is None
                    else c.execute("SELECT * FROM build_jobs WHERE user_id=? ORDER BY created DESC LIMIT ?", (int(user_id), limit)))
            return [dict(r) for r in rows]
