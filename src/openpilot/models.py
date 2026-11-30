from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Mode(StrEnum):
    HYBRID = "hybrid"
    DESKTOP = "desktop"
    BROWSER = "browser"
    CODING = "coding"


class Level(StrEnum):
    READ_ONLY = "readonly"
    ASK_PERMISSION = "ask"
    AUTO_APPROVE = "auto"
    FULL_ACCESS = "full"


class Decision(StrEnum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"


class State(StrEnum):
    IDLE = "IDLE"
    OBSERVING = "OBSERVING"
    PLANNING = "PLANNING"
    EXECUTING = "EXECUTING"
    VERIFYING = "VERIFYING"
    RECOVERING = "RECOVERING"
    REPLANNING = "REPLANNING"
    BLOCKED = "BLOCKED"
    PAUSED = "PAUSED"
    WAITING_USER = "WAITING_USER"
    WAITING_CONFIRMATION = "WAITING_CONFIRMATION"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    STOPPED = "STOPPED"


class AuthenticationRequired(PermissionError):
    pass


class Kind(StrEnum):
    SCREENSHOT = "screenshot"
    INSPECT_BROWSER = "inspect_browser"
    CLICK = "click"
    DOUBLE_CLICK = "double_click"
    RIGHT_CLICK = "right_click"
    MOVE_MOUSE = "move_mouse"
    TYPE_TEXT = "type_text"
    PRESS_KEY = "press_key"
    HOTKEY = "hotkey"
    SCROLL = "scroll"
    DRAG = "drag_and_drop"
    SELECT = "select_option"
    CHECK = "check_checkbox"
    UNCHECK = "uncheck_checkbox"
    NAVIGATE = "navigate"
    BACK = "go_back"
    FORWARD = "go_forward"
    REFRESH = "refresh"
    SWITCH_TAB = "switch_tab"
    WAIT = "wait"
    VERIFY = "verify"
    CONFIRM = "request_confirmation"
    PAUSE = "pause"
    FINISH = "finish"
    FAIL = "fail"
    LIST = "filesystem.list"
    READ = "filesystem.read"
    WRITE = "filesystem.write"
    MKDIR = "filesystem.create_directory"
    GIT_STATUS = "git.status"
    GIT_DIFF = "git.diff"
    TEST = "tests.run"
    TERMINAL = "terminal.execute"
    DB_SCHEMA = "database.inspect_schema"
    DB_QUERY = "database.query"
    DB_EXPLAIN = "database.explain"


Short = Annotated[str, Field(min_length=1, max_length=500)]
Coordinate = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class Target(Model):
    element: str | None = Field(default=None, pattern=r"^e[0-9]{1,3}$")
    point: tuple[Coordinate, Coordinate] | None = None
    path: str | None = Field(default=None, max_length=1024)
    url: str | None = Field(default=None, max_length=2048)
    tab: int | None = Field(default=None, ge=0, le=32)

    @model_validator(mode="after")
    def unique(self):
        if sum(item is not None for item in (self.element, self.point, self.path, self.url, self.tab)) != 1:
            raise ValueError("Specify one target.")
        return self


class Expectation(Model):
    kind: Literal["ok", "changed", "unchanged", "visible", "value", "checked", "url", "path", "exit_code", "text"]
    value: str | bool | int | None = None
    element: str | None = Field(default=None, pattern=r"^e[0-9]{1,3}$")


class Action(Model):
    id: str = Field(default_factory=lambda: str(uuid4()), max_length=64)
    kind: Kind
    target: Target | None = None
    destination: Target | None = None
    text: str | None = Field(default=None, max_length=65536)
    keys: tuple[Short, ...] = Field(default=(), max_length=4)
    argv: tuple[Short, ...] = Field(default=(), max_length=20)
    delta: tuple[int, int] = (0, 0)
    seconds: float = Field(default=0.5, ge=0, le=10)
    expected: Expectation
    risk: Literal["ordinary", "sensitive", "critical"] = "ordinary"
    reason: Short
    timeout: float = Field(default=10, gt=0, le=120)

    @model_validator(mode="after")
    def parameters(self):
        required = {
            Kind.CLICK: "target", Kind.DOUBLE_CLICK: "target", Kind.RIGHT_CLICK: "target",
            Kind.MOVE_MOUSE: "target", Kind.DRAG: "target", Kind.NAVIGATE: "target",
            Kind.SWITCH_TAB: "target", Kind.SELECT: "target", Kind.CHECK: "target",
            Kind.UNCHECK: "target", Kind.READ: "target", Kind.WRITE: "target",
            Kind.MKDIR: "target",
        }
        if (field := required.get(self.kind)) and getattr(self, field) is None:
            raise ValueError(f"{self.kind} requires {field}.")
        if self.kind == Kind.DRAG and self.destination is None:
            raise ValueError("Drag requires a destination.")
        if self.kind in {Kind.TYPE_TEXT, Kind.SELECT, Kind.WRITE, Kind.DB_QUERY, Kind.DB_EXPLAIN} and self.text is None:
            raise ValueError("Text is required.")
        if self.kind in {Kind.HOTKEY, Kind.PRESS_KEY} and not self.keys:
            raise ValueError("A key is required.")
        if self.kind == Kind.TERMINAL and not self.argv:
            raise ValueError("An argument vector is required.")
        if max(map(abs, self.delta)) > 1200:
            raise ValueError("Scroll delta exceeds the action limit.")
        return self


class Scope(Model):
    mode: Mode = Mode.HYBRID
    level: Level = Level.AUTO_APPROVE
    workspace: Path | None = None
    window: int | None = Field(default=None, ge=1)
    monitor: int | None = Field(default=None, ge=0)
    browser_url: str | None = Field(default=None, max_length=2048)
    cloud_context: bool = False
    auto_execute: bool = True
    preview: bool = False

    @model_validator(mode="after")
    def workspace_exists(self):
        if self.workspace is not None:
            if not self.workspace.is_absolute() or not self.workspace.is_dir():
                raise ValueError("Select an existing absolute workspace path.")
        return self


class Element(Model):
    ref: str
    role: str
    name: str
    text: str = ""
    value: str | None = None
    checked: bool | None = None
    risk: bool = False
    frame: int = 0
    identity: str = Field(default="", exclude=True, repr=False)
    bounds: tuple[Coordinate, Coordinate, Coordinate, Coordinate] | None = None


class ContextSnapshot(Model):
    timestamp: str
    fingerprint: str
    sources: tuple[str, ...]
    title: str = ""
    url: str = ""
    text: str = ""
    elements: tuple[Element, ...] = ()
    window: int | None = None
    window_bounds: tuple[int, int, int, int] | None = None
    application: str = ""
    cursor: tuple[int, int] | None = None
    point_source: Literal["browser", "desktop"] | None = None
    attachments: tuple[dict, ...] = ()
    database: dict | None = None
    workspace: str = ""
    files: tuple[str, ...] = ()
    terminal: str = ""
    image: bytes | None = Field(default=None, exclude=True, repr=False)
    document: str = Field(default="", exclude=True, repr=False)
    screen_hash: str = Field(default="", exclude=True, repr=False)


class Result(Model):
    ok: bool
    detail: str = ""
    data: dict = Field(default_factory=dict)
