import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .config import home
from .privacy import safe_text

NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_FILE = 65536
MAX_TOTAL = 512 * 1024


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    root: Path
    instructions: str
    files: tuple[str, ...]
    origin: str

    def info(self):
        return {"name": self.name, "description": self.description, "origin": self.origin,
                "files": self.files, "license_file": next(
                    (name for name in self.files if Path(name).name.lower().startswith("license")), None),
                "contains_scripts": any(Path(name).suffix in {".sh", ".py", ".js", ".ts", ".rb", ".ps1"}
                                        for name in self.files)}


def files(root: Path):
    total = 0
    paths = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise PermissionError("Skill packages must contain regular files and directories.")
        if path.is_dir():
            continue
        size = path.stat().st_size
        total += size
        if size > MAX_FILE or total > MAX_TOTAL or len(paths) >= 80:
            raise ValueError("Skill package exceeds the size limit.")
        if ".git" in path.relative_to(root).parts:
            raise ValueError("Select a skill directory, not a Git checkout.")
        paths.append(path.relative_to(root).as_posix())
    return tuple(paths)


def inspect_skill(root: Path, origin: str) -> Skill:
    paths = files(root)
    if "SKILL.md" not in paths:
        raise LookupError("No SKILL.md found.")
    source = (root / "SKILL.md").read_text()
    parts = source.split("---", 2)
    if len(parts) != 3 or parts[0].strip():
        raise ValueError("Skill metadata requires YAML front matter.")
    metadata = {}
    for line in parts[1].splitlines():
        key, separator, value = line.partition(":")
        if separator and key.strip() in {"name", "description"}:
            metadata[key.strip()] = value.strip(" \"'")
    name = metadata.get("name", "")
    description = metadata.get("description", "")
    if not NAME.fullmatch(name) or len(name) > 64 or not description:
        raise ValueError("Use a valid skill name and a one-line description.")
    return Skill(name, description, root, safe_text(parts[2].strip(), MAX_FILE), paths, origin)


class SkillCatalog:
    def __init__(self, workspace: Path | None):
        self.workspace = workspace
        self.builtin = Path(__file__).resolve().parents[2] / ".opencode/skills/no-ai-slop"

    def list(self) -> dict[str, Skill]:
        found = {}
        sources = [(home() / "skills", "local")]
        if self.workspace:
            sources.append((self.workspace / ".openpilot/skills", "workspace"))
        candidates = [(self.builtin, "bundled")] if self.builtin.is_dir() else []
        for root, origin in sources:
            if root.is_dir() and not root.is_symlink():
                candidates.extend((path, origin) for path in sorted(root.iterdir())[:80]
                                  if path.is_dir() and not path.is_symlink())
        for candidate, origin in candidates:
            try:
                skill = inspect_skill(candidate, origin)
            except (OSError, ValueError, LookupError):
                continue
            found.setdefault(skill.name, skill)
        return found

    def install(self, source: Path, expected: str | None) -> dict:
        if not source.is_absolute() or not source.is_dir():
            raise ValueError("Select an absolute local skill directory.")
        skill = inspect_skill(source.resolve(), "local")
        if expected is None:
            return skill.info()
        if expected != skill.name:
            raise PermissionError("Confirm the skill name to install it.")
        directory = home() / "skills"
        directory.mkdir(exist_ok=True, mode=0o700)
        target = directory / skill.name
        if target.exists() or target.is_symlink() or skill.name in self.list():
            raise FileExistsError("The skill name is already registered.")
        with tempfile.TemporaryDirectory(dir=directory) as temporary:
            staging = Path(temporary) / skill.name
            staging.mkdir()
            for name in skill.files:
                path = staging / name
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(skill.root / name, path)
            validated = inspect_skill(staging, "local")
            if validated != Skill(skill.name, skill.description, staging, skill.instructions, skill.files, "local"):
                raise RuntimeError("The skill changed during installation.")
            staging.rename(target)
        return skill.info()
