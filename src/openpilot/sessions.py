import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from .models import Scope, State

ACTIVE = {
    State.OBSERVING, State.PLANNING, State.EXECUTING, State.VERIFYING,
    State.RECOVERING, State.REPLANNING, State.PAUSED, State.WAITING_CONFIRMATION, State.WAITING_USER,
}


class Sessions:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            PRAGMA journal_mode=WAL;
            PRAGMA foreign_keys=ON;
            CREATE TABLE IF NOT EXISTS sessions (
              id TEXT PRIMARY KEY, parent TEXT REFERENCES sessions(id) ON DELETE SET NULL,
              title TEXT NOT NULL, objective TEXT NOT NULL, scope TEXT NOT NULL,
              created TEXT NOT NULL, provider TEXT NOT NULL, model TEXT NOT NULL,
              state TEXT NOT NULL, report TEXT NOT NULL DEFAULT '', tokens INTEGER NOT NULL DEFAULT 0,
              actions INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS events (
              seq INTEGER PRIMARY KEY, session TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
              kind TEXT NOT NULL, data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS checkpoints (
              seq INTEGER PRIMARY KEY, session TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
              path TEXT NOT NULL, before BLOB, after BLOB NOT NULL, undone INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS input_history (
              seq INTEGER PRIMARY KEY, value TEXT NOT NULL UNIQUE
            );
        """)
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(sessions)")}
        if "updated" not in columns:
            try:
                self.db.execute("ALTER TABLE sessions ADD COLUMN updated TEXT")
            except sqlite3.OperationalError as error:
                if "duplicate column" not in str(error):
                    raise

    def close(self) -> None:
        self.db.close()

    def remember_input(self, value: str, limit: int) -> None:
        self.db.execute("BEGIN IMMEDIATE")
        try:
            self.db.execute("INSERT OR REPLACE INTO input_history(value) VALUES (?)", (value,))
            self.db.execute("DELETE FROM input_history WHERE seq IN (SELECT seq FROM input_history "
                            "ORDER BY seq DESC LIMIT -1 OFFSET ?)", (limit,))
        except BaseException:
            self.db.execute("ROLLBACK")
            raise
        self.db.execute("COMMIT")

    def input_history(self, limit: int) -> list[str]:
        return [row[0] for row in self.db.execute("SELECT value FROM input_history ORDER BY seq DESC LIMIT ?", (limit,))]

    def clear_input_history(self) -> None:
        self.db.execute("DELETE FROM input_history")

    def create(self, objective: str, scope: Scope, provider: str, model: str,
               *, parent: str | None = None, title: str | None = None) -> str:
        ident = uuid4().hex[:12]
        self.db.execute(
            """INSERT INTO sessions (id,parent,title,objective,scope,created,provider,model,state)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (ident, parent, title or objective[:80], objective, scope.model_dump_json(),
             datetime.now(UTC).isoformat(), provider, model, State.IDLE),
        )
        return ident

    def set_state(self, ident: str, state: State, report: str, tokens: int, actions: int) -> None:
        self.db.execute("UPDATE sessions SET state=?,report=?,tokens=?,actions=?,updated=? WHERE id=?",
                        (state, report, tokens, actions, datetime.now(UTC).isoformat(), ident))

    def event(self, ident: str, name: str, payload: dict) -> None:
        self.db.execute("INSERT INTO events(session,kind,data) VALUES(?,?,?)",
                        (ident, name, json.dumps(payload, ensure_ascii=False)))

    def events(self, ident: str, limit: int = 1000) -> list[dict]:
        rows = self.db.execute(
            "SELECT kind,data FROM (SELECT seq,kind,data FROM events WHERE session=? "
            "ORDER BY seq DESC LIMIT ?) ORDER BY seq", (ident, limit),
        )
        return [{"kind": row["kind"], **json.loads(row["data"])} for row in rows]

    def action_journal(self, ident: str) -> dict[str, str]:
        rows = self.db.execute(
            "SELECT data FROM events WHERE session=? AND kind='action.journal' ORDER BY seq", (ident,),
        )
        journal = {}
        for row in rows:
            record = json.loads(row["data"])
            journal[record["key"]] = record["outcome"]
        return journal

    def list(self, query: str = "") -> list[dict]:
        rows = self.db.execute(
            "SELECT id,parent,title,created,provider,model,state,report,tokens,actions FROM sessions "
            "WHERE instr(lower(title), lower(?)) OR instr(id, ?) ORDER BY created DESC LIMIT 100",
            (query, query),
        )
        return [dict(row) for row in rows]

    def get(self, ident: str) -> dict:
        row = self.db.execute("SELECT * FROM sessions WHERE id=?", (ident,)).fetchone()
        if not row:
            raise LookupError("Session not found.")
        return dict(row)

    def rename(self, ident: str, title: str) -> None:
        self.get(ident)
        self.db.execute("UPDATE sessions SET title=? WHERE id=?", (title[:120], ident))

    def delete(self, ident: str) -> None:
        self.get(ident)
        self.db.execute("DELETE FROM sessions WHERE id=?", (ident,))

    def fork(self, ident: str, scope: Scope, provider: str, model: str) -> str:
        base = self.get(ident)
        child = self.create(base["objective"], scope, provider, model,
                            parent=ident, title=f"{base['title']} (fork)")
        self.event(child, "session.parent_context", {
            "parent": ident, "report": base["report"], "actions": self.events(ident, 12),
        })
        return child

    def dashboard(self, period: str, selected: str | None) -> dict:
        now = datetime.now(UTC)
        starts = {
            "today": now.replace(hour=0, minute=0, second=0, microsecond=0),
            "week": now - timedelta(days=7),
            "month": now - timedelta(days=30),
        }
        if period not in {*starts, "session", "all"}:
            raise ValueError("Select session, today, week, month or all.")
        if period == "session":
            where, args = "s.id = ?", (selected,)
        elif period in starts:
            where, args = "s.created >= ?", (starts[period].isoformat(),)
        else:
            where, args = "1", ()
        session = dict(self.db.execute(f"""
            SELECT count(*) AS sessions,
                coalesce(sum(s.state = 'COMPLETED'), 0) AS completed,
                coalesce(sum(s.state = 'FAILED'), 0) AS failed,
                coalesce(sum(s.state = 'STOPPED'), 0) AS stopped,
                coalesce(sum(s.tokens), 0) AS tokens,
                coalesce(sum(s.actions), 0) AS actions,
                avg(CASE WHEN s.state IN ('COMPLETED','FAILED','STOPPED') AND s.updated IS NOT NULL
                    THEN (julianday(s.updated) - julianday(s.created)) * 86400 END) AS duration_seconds
            FROM sessions s WHERE {where}""", args).fetchone())
        grouped = self.db.execute(f"""
            SELECT json_extract(e.data, '$.action') AS tool,
                json_extract(e.data, '$.route') AS route,
                count(*) AS total, coalesce(sum(json_extract(e.data, '$.verified') = 1), 0) AS verified
            FROM events e JOIN sessions s ON s.id=e.session
            WHERE {where} AND e.kind = 'action.result' AND json_extract(e.data, '$.action') IS NOT NULL
            GROUP BY tool, route ORDER BY total DESC, tool LIMIT 100""", args)
        activity = [dict(row) for row in grouped]
        series = self.db.execute(f"""
            SELECT substr(s.created,1,10) AS date, count(*) AS sessions,
                sum(s.state = 'COMPLETED') AS completed, sum(s.tokens) AS tokens, sum(s.actions) AS actions
            FROM sessions s WHERE {where} GROUP BY date ORDER BY date DESC LIMIT 30""", args)
        models = self.db.execute(f"""
            SELECT s.provider, s.model, count(*) AS sessions, sum(s.tokens) AS tokens
            FROM sessions s WHERE {where} GROUP BY s.provider,s.model
            ORDER BY sessions DESC, s.model LIMIT 12""", args)
        return {
            **session, "period": period, "verified": sum(row["verified"] for row in activity),
            "tools": activity, "series": list(reversed([dict(row) for row in series])),
            "models": [dict(row) for row in models], "cost": None,
        }

    def checkpoint(self, ident: str, path: str, before: bytes | None, after: bytes) -> None:
        self.db.execute("INSERT INTO checkpoints(session,path,before,after) VALUES(?,?,?,?)",
                        (ident, path, before, after))

    def revision(self, ident: str, undone: bool):
        order = "ASC" if undone else "DESC"
        row = self.db.execute(
            f"SELECT * FROM checkpoints WHERE session=? AND undone=? ORDER BY seq {order} LIMIT 1",
            (ident, int(undone)),
        ).fetchone()
        if not row:
            raise LookupError("No file checkpoint is available.")
        return row

    def mark_revision(self, seq: int, undone: bool) -> None:
        self.db.execute("UPDATE checkpoints SET undone=? WHERE seq=?", (undone, seq))
