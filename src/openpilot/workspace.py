import hashlib
import os
import secrets
import stat
from contextlib import contextmanager
from difflib import unified_diff
from pathlib import Path

from .models import Action, Kind, Result
from .privacy import safe_text

LIMIT = 65536
IGNORED = {".git", ".env", ".venv", "node_modules", "__pycache__", ".ssh", ".aws", ".gnupg"}


def visible_path(name: str) -> bool:
    lower = name.lower()
    return not (
        lower in IGNORED or lower.startswith(".env.") or lower.endswith(
            (".pem", ".key", ".p12", ".pfx", ".sqlite", ".sqlite3")
        ) or lower in {"credentials", "credentials.json", ".netrc", ".npmrc", ".pypirc"}
    )


def digest(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data is not None else None


class Workspace:
    def __init__(self, root: Path):
        self.root = root.resolve(strict=True)
        info = self.root.stat()
        self.identity = info.st_dev, info.st_ino

    @staticmethod
    def parts(raw: str, *, root_allowed: bool = False) -> tuple[str, ...]:
        path = Path(raw)
        if path.is_absolute() or ".." in path.parts or not all(map(visible_path, path.parts)):
            raise PermissionError("Path is outside the allowed workspace.")
        if not path.parts and not root_allowed:
            raise PermissionError("Select a file or subdirectory.")
        return path.parts

    @contextmanager
    def directory(self, parts: tuple[str, ...]):
        if os.name != "posix":
            raise RuntimeError("Scoped file handles require a POSIX filesystem.")
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        fd = os.open(self.root, flags)
        try:
            info = os.fstat(fd)
            if (info.st_dev, info.st_ino) != self.identity:
                raise PermissionError("Workspace identity changed. Select the directory again.")
            for part in parts:
                try:
                    child = os.open(part, flags, dir_fd=fd)
                except NotADirectoryError:
                    raise PermissionError("Workspace directories must be real directories.") from None
                os.close(fd)
                fd = child
            yield fd
        finally:
            os.close(fd)

    def list(self, raw: str = ".") -> tuple[str, ...]:
        with self.directory(self.parts(raw, root_allowed=True)) as fd, os.scandir(fd) as entries:
            return tuple(sorted(
                entry.name + ("/" if entry.is_dir(follow_symlinks=False) else "")
                for entry in entries if visible_path(entry.name) and not entry.is_symlink()
            )[:200])

    @staticmethod
    def read_at(parent: int, name: str, limit: int = LIMIT) -> bytes:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise PermissionError("Select a regular workspace file with a single link.")
            data = handle.read(limit + 1)
        if len(data) > limit:
            raise ValueError("File exceeds the workspace tool size limit.")
        return data

    def read(self, raw: str, *, limit: int = LIMIT) -> bytes:
        *parts, name = self.parts(raw)
        with self.directory(tuple(parts)) as parent:
            return self.read_at(parent, name, limit)

    def current(self, raw: str) -> bytes | None:
        try:
            return self.read(raw)
        except FileNotFoundError:
            return None

    def current_at(self, parent: int, name: str) -> bytes | None:
        try:
            return self.read_at(parent, name)
        except FileNotFoundError:
            return None

    def write(self, raw: str, data: bytes | None, expected: bytes | None, *, limit: int = LIMIT) -> None:
        *parts, name = self.parts(raw)
        with self.directory(tuple(parts)) as parent:
            if self.current_at(parent, name) != expected:
                raise RuntimeError("File changed after inspection.")
            if data is None:
                os.unlink(name, dir_fd=parent)
                return
            if len(data) > limit:
                raise ValueError("File exceeds the workspace tool size limit.")
            mode = stat.S_IMODE(os.stat(name, dir_fd=parent, follow_symlinks=False).st_mode) if expected is not None else 0o600
            mode &= 0o777
            temporary = f".openpilot-{secrets.token_hex(12)}.tmp"
            fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=parent)
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(data)
                if self.current_at(parent, name) != expected:
                    raise RuntimeError("File changed before writing.")
                if expected is None:
                    # Creating a new file must never replace one created concurrently.
                    os.link(temporary, name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
                else:
                    os.replace(temporary, name, src_dir_fd=parent, dst_dir_fd=parent)
            finally:
                try:
                    os.unlink(temporary, dir_fd=parent)
                except FileNotFoundError:
                    pass

    def execute(self, action: Action) -> Result:
        raw = action.target.path if action.target else "."
        if raw is None:
            raise ValueError("A workspace path is required.")
        if action.kind == Kind.LIST:
            return Result(ok=True, data={"files": self.list(raw)})
        if action.kind == Kind.READ:
            return Result(ok=True, detail=safe_text(self.read(raw).decode()), data={"path": raw})
        if action.kind == Kind.MKDIR:
            *parts, name = self.parts(raw)
            with self.directory(tuple(parts)) as parent:
                os.mkdir(name, dir_fd=parent)
                verified = stat.S_ISDIR(os.stat(name, dir_fd=parent, follow_symlinks=False).st_mode)
            return Result(ok=True, data={"path": raw, "verified": verified})
        raise ValueError("Invalid workspace action.")


def file_diff(raw: str, before: bytes | None, after: bytes | None) -> str:
    before_lines = (before or b"").decode().splitlines(keepends=True)
    after_lines = (after or b"").decode().splitlines(keepends=True)
    return safe_text("".join(unified_diff(before_lines, after_lines, f"a/{raw}", f"b/{raw}")))


def change_details(raw: str, before: bytes | None, after: bytes | None) -> dict:
    return {"path": raw, "diff": file_diff(raw, before, after),
            "before_sha256": digest(before), "after_sha256": digest(after)}
