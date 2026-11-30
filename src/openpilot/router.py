import asyncio
import json
from pathlib import Path

from .context import ContextEngine
from .models import Action, Kind, Level, Mode, Result
from .permissions import COMMANDS, CONTROL, FILES
from .terminal import Command, Terminal, command_for
from .workspace import change_details

DATABASE = {Kind.DB_SCHEMA, Kind.DB_QUERY, Kind.DB_EXPLAIN}
OBSERVE = {Kind.SCREENSHOT, Kind.INSPECT_BROWSER, Kind.VERIFY, Kind.WAIT}
DESKTOP = {Kind.CLICK, Kind.DOUBLE_CLICK, Kind.RIGHT_CLICK, Kind.MOVE_MOUSE, Kind.TYPE_TEXT,
           Kind.PRESS_KEY, Kind.HOTKEY, Kind.SCROLL, Kind.DRAG}
BROWSER = DESKTOP | {
    Kind.SELECT, Kind.CHECK, Kind.UNCHECK, Kind.NAVIGATE, Kind.BACK, Kind.FORWARD, Kind.REFRESH, Kind.SWITCH_TAB,
}


class Router:
    computer_only = False

    def __init__(self, context: ContextEngine, terminal: Terminal):
        self.context = context
        self.terminal = terminal
        self.full_access = context.scope.level == Level.FULL_ACCESS
        self.terminal_cwd = context.workspace.root if context.workspace else None
        if self.full_access:
            self.terminal_cwd = context.scope.workspace or Path.cwd()
        self.last_database: Result | None = None

    def available(self) -> list[str]:
        found = OBSERVE | CONTROL
        if self.context.database:
            found |= DATABASE
        if self.context.workspace and self.context.scope.mode in {Mode.CODING, Mode.HYBRID}:
            found |= FILES | COMMANDS
        if self.full_access:
            found |= COMMANDS
            found -= {Kind.CONFIRM}
        if self.context.browser and self.context.scope.mode in {Mode.BROWSER, Mode.HYBRID}:
            found |= BROWSER
        if self.context.desktop and self.context.desktop.can_control and self.context.scope.mode in {Mode.DESKTOP, Mode.HYBRID}:
            found |= DESKTOP
        return sorted(found)

    def route(self, action: Action) -> str:
        kind = action.kind
        if kind not in self.available():
            raise PermissionError("This tool is unavailable in the authorized environment.")
        if self.context.database and kind in DATABASE:
            return "database"
        if kind in OBSERVE | CONTROL:
            return "core"
        if self.context.workspace and kind in FILES:
            return "workspace"
        if self.terminal_cwd and kind in COMMANDS:
            return "terminal"
        observed = self.context.last_snapshot
        if action.target and action.target.point is not None:
            if self.context.browser and observed and observed.point_source == "browser" and kind in BROWSER:
                return "browser"
            if self.context.desktop and observed and observed.point_source == "desktop" and kind in DESKTOP:
                return "desktop"
            raise PermissionError("The coordinates have no matching authorized screenshot.")
        if self.context.browser and kind in BROWSER:
            return "browser"
        if self.context.desktop and kind in DESKTOP:
            return "desktop"
        raise PermissionError("The action has no authorized target.")

    def details(self, action: Action, route: str) -> dict:
        workspace = self.context.workspace
        if route == "terminal":
            return self.command(action).describe()
        if route == "workspace" and action.kind == Kind.WRITE and workspace:
            path = action.target.path if action.target else None
            if not path:
                raise ValueError("Select a workspace file.")
            before = workspace.current(path)
            after = (action.text or "").encode()
            return change_details(path, before, after)
        return {}

    def command(self, action: Action) -> Command:
        if self.terminal_cwd is None:
            raise PermissionError("Select a workspace for terminal commands.")
        return command_for(action, self.terminal_cwd, full_access=self.full_access)

    async def execute(self, action: Action, route: str, approved: bool) -> Result:
        match route:
            case "browser":
                return await self.context.browser.execute(action, approved=approved or self.full_access)
            case "desktop":
                return await self.context.desktop.execute(action)
            case "workspace":
                return self.context.workspace.execute(action)
            case "database":
                db = self.context.database
                if action.kind == Kind.DB_SCHEMA:
                    data = await asyncio.to_thread(db.schema)
                else:
                    data = await asyncio.to_thread(db.query, action.text or "",
                                                   explain=action.kind == Kind.DB_EXPLAIN,
                                                   limit=30, timeout=action.timeout)
                result = Result(ok=True, detail=json.dumps(data, ensure_ascii=False)[:7000],
                                data={"read_only": True, "rows": len(data.get("rows", []))})
                self.last_database = result
                return result
            case "terminal":
                return await self.terminal.run(
                    self.command(action), action.timeout,
                    authorization=("full access" if self.full_access else
                                   "approved once" if approved else "workspace scope"),
                )
            case _:
                if action.kind == Kind.WAIT:
                    await asyncio.sleep(action.seconds)
                return Result(ok=True)
