from dataclasses import dataclass

from .models import Action, ContextSnapshot, Decision, Kind, Level, Scope

READ = {Kind.SCREENSHOT, Kind.INSPECT_BROWSER, Kind.WAIT, Kind.VERIFY,
        Kind.LIST, Kind.READ, Kind.GIT_STATUS, Kind.GIT_DIFF, Kind.DB_SCHEMA, Kind.DB_QUERY, Kind.DB_EXPLAIN}
CONTROL = {Kind.FINISH, Kind.FAIL, Kind.PAUSE, Kind.CONFIRM}
FILES = {Kind.LIST, Kind.READ, Kind.WRITE, Kind.MKDIR}
COMMANDS = {Kind.GIT_STATUS, Kind.GIT_DIFF, Kind.TEST, Kind.TERMINAL}

SENSITIVE_WORDS = (
    "submit", "invia", "send", "delete", "elimina", "purchase", "pay ",
    "paga", "publish", "pubblica", "share", "condivid", "checkout", "confirm order",
)


@dataclass(frozen=True)
class Rule:
    tool: str
    decision: Decision


class Permissions:
    def __init__(self, scope: Scope, rules: tuple[Rule, ...] = ()):
        self.scope = scope
        self.rules = rules
        self.generation = 0

    def revoke(self) -> None:
        self.generation += 1
        self.rules = (Rule("*", Decision.DENY),)

    def granted(self, *tools: str) -> bool:
        return not any(
            rule.decision == Decision.DENY and (rule.tool == "*" or rule.tool in tools)
            for rule in self.rules
        )

    def decide(self, action: Action, context: ContextSnapshot, route: str) -> Decision:
        if not self.granted(action.kind, route):
            return Decision.DENY
        if self.scope.level == Level.FULL_ACCESS:
            return Decision.ALLOW
        if action.kind in CONTROL:
            return Decision.ALLOW
        if action.kind not in READ and self.scope.level == Level.READ_ONLY:
            return Decision.DENY
        if not self.scope.auto_execute or self.scope.level == Level.ASK_PERMISSION:
            return Decision.ASK if action.kind not in READ else Decision.ALLOW
        if any(
            rule.decision == Decision.ASK and rule.tool in ("*", action.kind, route)
            for rule in self.rules
        ):
            return Decision.ASK
        if action.risk != "ordinary" or action.kind in {Kind.TEST, Kind.TERMINAL}:
            return Decision.ASK
        if route == "desktop" and action.kind not in READ | {Kind.MOVE_MOUSE}:
            return Decision.ASK
        explicit = any(rule.decision == Decision.ALLOW and rule.tool in (action.kind, route)
                       for rule in self.rules)
        if action.kind in {Kind.WRITE, Kind.MKDIR} and not explicit:
            return Decision.ASK
        if route == "browser" and action.kind not in READ | {Kind.NAVIGATE, Kind.SWITCH_TAB, Kind.SCROLL}:
            ref = action.target.element if action.target else None
            element = next((el for el in context.elements if el.ref == ref), None)
            if not element or element.risk:
                return Decision.ASK
            if action.kind in {Kind.PRESS_KEY, Kind.HOTKEY, Kind.RIGHT_CLICK, Kind.DOUBLE_CLICK}:
                return Decision.ASK
            if action.kind == Kind.CLICK and element.role not in {"radio", "checkbox", "link"}:
                return Decision.ASK
            if action.kind == Kind.DRAG:
                return Decision.ASK
        return Decision.ALLOW
