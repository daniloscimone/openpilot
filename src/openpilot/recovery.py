import hashlib
import json
from dataclasses import dataclass

from pydantic import ValidationError

from .models import Action, ContextSnapshot, Element, Kind, Target
from .providers import InvalidModelResponse, ProviderHTTPError, provider_error

REPEATABLE = {Kind.WAIT, Kind.VERIFY, Kind.INSPECT_BROWSER, Kind.MOVE_MOUSE, Kind.SCROLL}
UNCERTAIN = {
    Kind.CLICK, Kind.DOUBLE_CLICK, Kind.RIGHT_CLICK, Kind.DRAG, Kind.PRESS_KEY, Kind.HOTKEY,
    Kind.TYPE_TEXT, Kind.SELECT, Kind.CHECK, Kind.UNCHECK, Kind.TERMINAL, Kind.WRITE, Kind.MKDIR,
}


class RecoveryError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Recovery:
    code: str
    detail: str
    terminal: bool = False
    delay: float = 0


def classify(error: Exception, phase: str) -> Recovery:
    if isinstance(error, RecoveryError):
        return Recovery(error.code, str(error), error.code == "uncertain_effect")
    if isinstance(error, ProviderHTTPError):
        return Recovery("provider_http", provider_error(error), not error.retryable, error.delay)
    if isinstance(error, PermissionError):
        return Recovery("permission_denied", provider_error(error), terminal=True)
    if isinstance(error, ValidationError):
        issue = error.errors(include_input=False, include_context=False, include_url=False)[0]
        fields = ".".join(str(field) for field in issue["loc"] if isinstance(field, int)
                          or (isinstance(field, str) and field in Action.model_fields))
        return Recovery("invalid_action", f"Invalid action ({fields or 'parameters'}, {issue['type']}).")
    if isinstance(error, (json.JSONDecodeError, InvalidModelResponse)):
        return Recovery("invalid_json", "The model did not return a valid JSON object.")
    if isinstance(error, TimeoutError) or type(error).__name__ == "TimeoutError":
        return Recovery("operation_timeout", f"Timed out during {phase}.")
    if type(error).__module__.startswith("playwright."):
        return Recovery("browser_operation", "Chromium could not complete the operation.")
    if isinstance(error, LookupError):
        return Recovery("stale_observation", provider_error(error))
    return Recovery("invalid_action" if phase in {"planning", "review"} else "operation_failed",
                    provider_error(error))


def selected(snapshot: ContextSnapshot, ref: str | None) -> Element | None:
    return next((element for element in snapshot.elements if element.ref == ref), None)


def rebind_browser(action: Action, before: ContextSnapshot, fresh: ContextSnapshot) -> Action:
    """Keep an observed browser target only while its document and control identity survive."""
    if not before.document or before.document != fresh.document:
        raise RecoveryError("stale_observation", "The browser document changed before the action.")
    refs = {}

    def rebind(target: Target | None) -> Target | None:
        if not target or not target.element:
            return target
        old = selected(before, target.element)
        new = next((item for item in fresh.elements if old and old.identity and item.identity == old.identity), None)
        if not old or not new or (old.role, old.name, old.value, old.checked, old.risk) != (
            new.role, new.name, new.value, new.checked, new.risk,
        ):
            raise RecoveryError("stale_observation", "The selected browser control changed. Choose it again.")
        refs[old.ref] = new.ref
        return target.model_copy(update={"element": new.ref})

    if any(target and target.point is not None for target in (action.target, action.destination)):
        if not before.screen_hash or before.screen_hash != fresh.screen_hash:
            raise RecoveryError("stale_observation", "The image changed before the coordinate action.")
    target, destination = rebind(action.target), rebind(action.destination)
    expected = action.expected
    if expected.element in refs:
        expected = expected.model_copy(update={"element": refs[expected.element]})
    return action.model_copy(update={"target": target, "destination": destination, "expected": expected})


def action_keys(action: Action, route: str, snapshot: ContextSnapshot) -> tuple[str, str]:
    serial = action.model_dump(mode="json", exclude={"id", "reason", "expected", "risk", "timeout"})
    control = selected(snapshot, action.target.element if action.target else None)
    if control and control.identity:
        serial["target"] = control.identity
    drop = selected(snapshot, action.destination.element if action.destination else None)
    if drop and drop.identity:
        serial["destination"] = drop.identity
    identity = (snapshot.document or snapshot.fingerprint, serial)
    # This stream is persisted to protect resume. Do not include input text or command arguments.
    effect = (route, action.kind, snapshot.url, snapshot.window,
              (control.role, control.name) if control else None)
    return tuple(hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
                 for value in (identity, effect))
