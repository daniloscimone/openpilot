import math
import re
import sqlite3
import tempfile
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .config import home
from .privacy import safe_text

SECRET_IDENTIFIER = re.compile(r"(?:password|secret|credential|(?:api|private|access|session)[_-]?(?:key|token))", re.I)

READ_OPS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_RECURSIVE}
SAFE_PRAGMAS = {"table_xinfo", "index_list", "index_xinfo", "foreign_key_list"}
SAFE_FUNCTIONS = {
    "abs", "avg", "cast", "char", "coalesce", "count", "date", "datetime", "glob", "group_concat",
    "hex", "ifnull", "instr", "julianday", "length", "like", "lower", "ltrim", "max", "min", "nullif",
    "printf", "quote", "replace", "round", "rtrim", "strftime", "substr", "substring", "sum",
    "time", "total", "trim", "typeof", "unicode", "unixepoch", "upper",
}


@dataclass(frozen=True)
class AdapterInfo:
    name: str
    version: str
    authentication: str
    operations: tuple[str, ...]
    permissions: tuple[str, ...]
    transport: str
    read_only: bool


def adapter_registry() -> tuple[AdapterInfo, ...]:
    return (AdapterInfo("sqlite", sqlite3.sqlite_version, "OS file permissions",
                        ("schema", "query", "explain", "health", "cancel"),
                        ("explicit file grant", "query-only"), "local SQLite file", True),)


class SQLiteReader:
    def __init__(self, path: Path):
        if not path.is_absolute() or path.is_symlink() or not path.is_file():
            raise PermissionError("Select a regular SQLite file by absolute path.")
        self.path = path.resolve(strict=True)
        if self.path.is_relative_to(home().resolve()):
            raise PermissionError("The application data directory cannot be connected.")
        info = self.path.stat()
        if info.st_nlink != 1:
            raise PermissionError("Select a SQLite file with a single link.")
        self.identity = info.st_dev, info.st_ino
        with self.path.open("rb") as handle:
            if handle.read(16) != b"SQLite format 3\0":
                raise ValueError("The selected file does not have a SQLite header.")
        self.cancelled = threading.Event()
        self.lock = threading.Lock()
        self.schema()

    def info(self) -> dict:
        return {"adapter": "sqlite", "name": safe_text(self.path.name, 150), "read_only": True}

    def cancel(self):
        self.cancelled.set()

    @staticmethod
    def authorizer(schema: bool):
        def authorize(operation, first, second, database, source):
            if operation == sqlite3.SQLITE_READ:
                if database != "main" and (database is not None or second != ""):
                    return sqlite3.SQLITE_DENY
                if not schema and (
                    (first or "").lower() in {"sqlite_master", "sqlite_schema"}
                    or SECRET_IDENTIFIER.search(first or "") or SECRET_IDENTIFIER.search(second or "")
                ):
                    return sqlite3.SQLITE_DENY
            if operation in READ_OPS:
                return sqlite3.SQLITE_OK
            if operation == sqlite3.SQLITE_FUNCTION and (second or first or "").lower() in SAFE_FUNCTIONS:
                return sqlite3.SQLITE_OK
            if schema and operation == sqlite3.SQLITE_PRAGMA and first in SAFE_PRAGMAS:
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        return authorize

    @contextmanager
    def _connection(self, *, schema: bool = False, timeout: float = 2):
        with self.lock:
            info = self.path.stat()
            if self.path.is_symlink() or (info.st_dev, info.st_ino) != self.identity:
                raise PermissionError("The selected database file changed. Reconnect to inspect it.")
            self.cancelled.clear()
            started = time.monotonic()
            deadline = started + min(max(timeout, 0.1), 4)
            connection = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True, timeout=0.35,
                                         isolation_level=None)
            try:
                connection.execute("PRAGMA query_only=ON")
                connection.execute("PRAGMA trusted_schema=OFF")
                connection.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 4 * 1024 * 1024)
                connection.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 16000)
                connection.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 128)
                connection.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH, 100)
                connection.set_progress_handler(
                    lambda: int(self.cancelled.is_set() or time.monotonic() >= deadline), 500,
                )
                connection.set_authorizer(self.authorizer(schema))
                yield connection
            except sqlite3.OperationalError as error:
                raise RuntimeError(safe_text(str(error), 200)) from None
            except sqlite3.DatabaseError as error:
                raise PermissionError("SQLite denied the statement or could not read the database.") from error
            finally:
                connection.close()

    def schema(self) -> dict:
        with self._connection(schema=True) as connection:
            objects = connection.execute(
                "SELECT name,type,tbl_name FROM main.sqlite_schema "
                "WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name LIMIT 65"
            ).fetchall()
            tables = []
            for name, kind, table in objects:
                if kind not in {"table", "view"}:
                    continue
                literal = "'" + name.replace("'", "''") + "'"
                columns = connection.execute(f"PRAGMA main.table_xinfo({literal})").fetchmany(65)
                indexes = connection.execute(f"PRAGMA main.index_list({literal})").fetchmany(31)
                relations = connection.execute(f"PRAGMA main.foreign_key_list({literal})").fetchmany(31)
                tables.append({
                    "name": name, "kind": kind,
                    "columns": [{"name": row[1], "type": row[2], "not_null": bool(row[3]),
                                 "primary_key": row[5]} for row in columns],
                    "indexes": [{"name": row[1], "unique": bool(row[2])} for row in indexes],
                    "relations": [{"target": row[2], "from": row[3], "to": row[4]} for row in relations],
                })
        return {**self.info(), "tables": tables[:40], "truncated": len(tables) > 40 or len(objects) == 65}

    def query(self, sql: str, *, explain: bool = False, limit: int = 100, timeout: float = 2) -> dict:
        if not sql.strip() or len(sql) > 16000 or type(limit) is not int or not 1 <= limit <= 200:
            raise ValueError("Enter one SQLite statement and a row limit between 1 and 200.")
        started = time.monotonic()
        with self._connection(timeout=timeout) as connection:
            cursor = connection.execute(("EXPLAIN QUERY PLAN " if explain else "") + sql)
            if not cursor.description:
                raise PermissionError("Only statements that return read-only results are supported.")
            columns = [safe_text(item[0], 120) for item in cursor.description]
            rows = cursor.fetchmany(limit + 1)
        return {
            "columns": columns,
            "rows": [[safe_text(value, 500) if isinstance(value, str) else
                      f"[{len(value)} bytes]" if isinstance(value, bytes) else
                      str(value) if isinstance(value, float) and not math.isfinite(value) else value for value in row]
                     for row in rows[:limit]],
            "truncated": len(rows) > limit, "elapsed_seconds": round(time.monotonic() - started, 4),
        }


class DatabasePlayground:
    def __init__(self):
        self.directory = tempfile.TemporaryDirectory(prefix="openpilot-db-")
        self.file = Path(self.directory.name) / "playground.sqlite3"
        with sqlite3.connect(self.file) as db:
            db.executescript("""
                CREATE TABLE projects(id INTEGER PRIMARY KEY, title TEXT NOT NULL);
                CREATE TABLE samples(
                    id INTEGER PRIMARY KEY, project_id INTEGER REFERENCES projects(id),
                    measurement_mm REAL NOT NULL
                );
                CREATE INDEX samples_project ON samples(project_id);
                INSERT INTO projects VALUES (1, 'Gauge calibration'), (2, 'Bench readings');
                INSERT INTO samples VALUES (1, 1, 15.2), (2, 1, 15.3), (3, 2, 9.7);
            """)
        self.reader = SQLiteReader(self.file)

    def close(self):
        self.directory.cleanup()


def open_sqlite(path: str) -> SQLiteReader:
    return SQLiteReader(Path(path).expanduser())
