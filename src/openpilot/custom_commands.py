from pathlib import Path
from string import Template

from .config import home
from .privacy import safe_text
from .skills import NAME
from .workspace import Workspace


def catalog(workspace: Path | None) -> dict[str, tuple[str, str]]:
    sources = [home() / "commands"]
    if workspace:
        sources.append(workspace / ".openpilot/commands")
    result = {}
    for root in sources:
        if not root.is_dir() or root.is_symlink():
            continue
        reader = Workspace(root)
        for name in reader.list()[:80]:
            if not name.endswith(".md") or not NAME.fullmatch(name[:-3]):
                continue
            try:
                source = reader.read(name).decode()
                first, metadata, body = source.split("---", 2)
            except (OSError, ValueError):
                continue
            if first.strip() or not body.strip():
                continue
            line = next((line for line in metadata.splitlines() if line.startswith("description:")), "")
            description = safe_text(line.partition(":")[2].strip(" \"'"), 180)
            if description:
                result.setdefault(name[:-3], (description, safe_text(body.strip(), 8000)))
    return result


def render(workspace: Path | None, name: str, arguments: str) -> str:
    result = catalog(workspace).get(name)
    if not result:
        raise LookupError("Custom command is unavailable.")
    return Template(result[1]).safe_substitute(ARGUMENTS=arguments[:2000])
