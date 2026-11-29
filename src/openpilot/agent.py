import asyncio
import hashlib
import json
from collections.abc import Callable
from uuid import uuid4

from .config import Settings
from .models import Action, Decision, Kind, Level, Result, State
from .permissions import COMMANDS, CONTROL, READ, Permissions
from .planner import Planner
from .privacy import safe_text
from .providers import provider_error
from .router import Router
from .sessions import Sessions
from .verification import check
from .workspace import change_details, file_diff


class Agent:
    def __init__(self, planner: Planner, router: Router, permissions: Permissions, sessions: Sessions,
                 settings: Settings, emit: Callable[[str, dict], None], ident: str):
        self.planner = planner
        self.router = router
        self.permissions = permissions
        self.sessions = sessions
        self.settings = settings
        self.emit = emit
        self.id = ident
        self.state = State.IDLE
        self.report = ""
        stored = sessions.get(ident)
        self.actions = stored["actions"]
        self.initial_tokens = stored["tokens"]
        self.history = sessions.events(ident, 100)
        self.gate = asyncio.Event()
        self.gate.set()
        self.pending: tuple[str, asyncio.Future] | None = None

    def publish(self, event: str, data: dict) -> None:
        self.emit(event, {"session": self.id, **data})
        if self.settings.activity_logging and event in {"action.result", "agent.plan"}:
            if event == "action.result" and data.get("route") == "database":
                data = {**data, "detail": "Read-only database action."}
            self.sessions.event(self.id, event, data)

    def transition(self, state: State, report: str | None = None) -> None:
        self.state = state
        if report is not None:
            self.report = report
        tokens = self.initial_tokens + self.planner.tokens
        self.sessions.set_state(self.id, state, self.report, tokens, self.actions)
        self.publish("agent.visual", {"state": state})
        self.publish("agent.state", {"state": state, "report": self.report, "actions": self.actions,
                                    "tokens": tokens, "unreported_calls": self.planner.unreported_calls})

    def pause(self) -> None:
        self.gate.clear()
        if self.pending and not self.pending[1].done():
            self.approve(self.pending[0], False)
        self.transition(State.PAUSED)

    def resume(self) -> None:
        self.gate.set()

    def stop(self) -> None:
        self.router.terminal.cancel()
        if self.router.context.database:
            self.router.context.database.cancel()
        self.permissions.revoke()
        if self.pending and not self.pending[1].done():
            self.pending[1].set_result(False)

    def approve(self, ident: str, decision: bool) -> None:
        if not self.pending or self.pending[0] != ident or self.pending[1].done():
            raise LookupError("That confirmation has expired.")
        self.pending[1].set_result(decision)

    async def confirmation(self, action: Action, route: str, fingerprint: str) -> bool:
        details = self.router.details(action, route)
        generation = self.permissions.generation
        token = uuid4().hex
        self.pending = (token, asyncio.get_running_loop().create_future())
        self.transition(State.WAITING_CONFIRMATION)
        if route in {"terminal", "workspace"}:
            self.publish("agent.visual", {"state": "WAITING_PERMISSION"})
        self.publish("agent.confirmation", {
            "id": token, "action": action.model_dump(mode="json"), "tool": route,
            "context": fingerprint, "details": details,
        })
        try:
            granted = await self.pending[1]
        finally:
            self.pending = None
            self.publish("agent.confirmation_closed", {"id": token})
        return (
            granted and self.gate.is_set() and generation == self.permissions.generation
            and self.router.details(action, route) == details
        )

    async def snapshot(self, *, visual: bool = False):
        terminal = self.router.terminal.last_output
        if self.router.full_access and any(
            self.permissions.granted("terminal", kind) for kind in COMMANDS
        ):
            terminal = f"Working directory: {self.router.terminal_cwd}\n{terminal[-3000:]}"
        context = await self.router.context.capture(
            terminal,
            image=visual or self.permissions.scope.preview or bool(
                self.planner.vision and self.planner.vision.config.vision_verified),
        )
        self.publish("agent.context", context.model_dump(mode="json"))
        return context

    async def run(self, objective: str, *, planning_only: bool = False) -> State:
        try:
            async with asyncio.timeout(self.settings.max_duration):
                return await self._run(objective, planning_only)
        except asyncio.CancelledError:
            self.transition(State.STOPPED, "Agent stopped.")
            raise
        except TimeoutError:
            self.transition(State.FAILED, "Task reached its time limit.")
        except Exception as error:
            self.transition(State.FAILED, provider_error(error))
        return self.state

    def tools(self) -> list[str]:
        kinds = self.router.available()
        if self.permissions.scope.level == Level.READ_ONLY:
            kinds = [kind for kind in kinds if kind in READ | CONTROL]
        return [kind for kind in kinds if self.permissions.granted(kind)
                and (kind not in COMMANDS or self.permissions.granted("terminal"))]

    async def _run(self, objective: str, planning_only: bool) -> State:
        attempts: set[str] = set()
        failures = 0
        self.transition(State.OBSERVING)
        before = await self.snapshot()
        if not before.sources:
            raise PermissionError("Authorize a browser origin, window, monitor or workspace first.")
        if planning_only:
            self.transition(State.PLANNING)
            plan = await self.planner.plan(objective, before, self.tools())
            self.publish("agent.plan", plan.model_dump(mode="json"))
            self.transition(State.IDLE, "\n".join(plan.steps))
            return self.state
        for _ in range(self.settings.max_actions):
            await self.gate.wait()
            if self.initial_tokens + self.planner.tokens >= self.settings.max_tokens:
                raise RuntimeError("The reported token budget has been reached.")
            if failures >= self.settings.max_retries:
                if self.router.computer_only:
                    self.transition(State.FAILED, self.history[-1]["error"])
                    return self.state
                self.pause()
                self.publish("agent.notice", {"text": "Repeated failures. Review the context, resume or stop."})
                await self.gate.wait()
                failures = 0
                before = await self.snapshot()
            self.transition(State.PLANNING)
            try:
                if self.planner.vision and before.image and self.planner.last_image != before.fingerprint:
                    self.publish("agent.visual", {"state": "ANALYZING"})
                action = await self.planner.choose(objective, before, self.history, self.tools())
                if self.router.computer_only and action.kind not in self.tools():
                    raise PermissionError("Choose an action supported by the selected surface.")
                if not self.gate.is_set():
                    await self.gate.wait()
                    before = await self.snapshot()
                    continue
                if action.kind == Kind.FAIL:
                    self.transition(State.FAILED, safe_text(action.text or action.reason))
                    return self.state
                if action.kind == Kind.PAUSE:
                    self.pause()
                    self.publish("agent.notice", {"text": safe_text(action.text or action.reason)})
                    continue
                if self.router.computer_only and action.kind == Kind.SCREENSHOT:
                    if self.permissions.decide(action, before, "core") != Decision.ALLOW:
                        raise PermissionError("The permission policy denied the screenshot.")
                    if before.image is not None:
                        raise RuntimeError("Use the screenshot already provided.")
                    before = await self.snapshot(visual=True)
                    failures = 0
                    continue
                if action.kind == Kind.FINISH:
                    before = await self.snapshot()
                    if action.expected.kind not in {"ok", "changed", "unchanged"} and check(
                        action.expected, before, before,
                        (self.router.last_database if action.expected.kind == "text" and self.router.last_database
                         else Result(ok=True, data=self.router.terminal.latest)),
                    ):
                        self.transition(State.VERIFYING)
                        verdict = await self.planner.verify(objective, before, self.history)
                        if verdict.met and before.fingerprint == (await self.snapshot()).fingerprint:
                            self.transition(State.COMPLETED, safe_text(verdict.report))
                            return self.state
                    raise RuntimeError("Fresh evidence did not verify the complete objective.")
                route = self.router.route(action)
                point = action.target.point if action.target else None
                observed = await self.snapshot(visual=self.router.computer_only and before.point_source == "browser"
                                               and point is not None)
                if before.fingerprint != observed.fingerprint or (
                    self.router.computer_only and point is not None and before.screen_hash != observed.screen_hash
                ):
                    before = observed
                    raise LookupError("The interface changed before the action.")
                if action.kind == Kind.CONFIRM:
                    self.pause()
                    self.publish("agent.notice", {"text": safe_text(action.text or action.reason)})
                    continue
                serial = action.model_dump(mode="json", exclude={"id", "reason", "expected", "risk"})
                key = hashlib.sha256(json.dumps((route, before.fingerprint, serial), sort_keys=True).encode()).hexdigest()
                if key in attempts:
                    raise RuntimeError("This action was already attempted in the same state.")
                decision = self.permissions.decide(action, before, route)
                if decision == Decision.DENY:
                    raise PermissionError("The permission policy denied the action.")
                details = self.router.details(action, route)
                if decision == Decision.ASK:
                    if not await self.confirmation(action, route, before.fingerprint):
                        self.pause()
                        self.publish("agent.notice", {"text": "Action denied. Resume to replan or stop."})
                        attempts.add(key)
                        continue
                    observed = await self.snapshot()
                    if (before.fingerprint != observed.fingerprint
                            or self.router.details(action, route) != details):
                        before = observed
                        raise LookupError("The approval expired because the action context changed.")
                if route == "desktop" and not self.router.computer_only:
                    desktop = self.router.context.desktop
                    try:
                        desktop.active()
                    except PermissionError:
                        if decision != Decision.ASK:
                            raise
                        self.publish("agent.notice", {"text": "Focus the authorized window within four seconds."})
                        await asyncio.sleep(4)
                        desktop.active()
                    latest = await self.snapshot()
                    if latest.fingerprint != before.fingerprint:
                        before = latest
                        raise LookupError("The desktop changed before execution.")
                attempts.add(key)
                self.actions += 1
                self.transition(State.EXECUTING)
                visual = (
                    "TERMINAL_RUNNING" if route == "terminal" else
                    "TYPING" if action.kind == Kind.TYPE_TEXT else
                    "NAVIGATING" if action.kind in {Kind.NAVIGATE, Kind.SWITCH_TAB} else "EXECUTING"
                )
                self.publish("agent.visual", {"state": visual})
                self.publish("agent.action", {"kind": action.kind, "reason": safe_text(action.reason),
                                             "route": route, "target": serial["target"]})
                async with asyncio.timeout(action.timeout + (1 if route == "terminal" else 0)):
                    result = await self.execute(action, route, decision == Decision.ASK, details)
                self.transition(State.VERIFYING)
                if route == "desktop" and not self.router.computer_only:
                    self.router.context.desktop.active()
                after = await self.snapshot()
                verified = check(action.expected, before, after, result)
                event = {"action": action.kind, "route": route, "target": serial["target"], "verified": verified,
                         "detail": safe_text(result.detail, 3500), "data": result.data,
                         "evidence": action.expected.model_dump(mode="json") if verified else None}
                if self.router.computer_only and action.target and action.target.element:
                    control = next((item for item in before.elements if item.ref == action.target.element), None)
                    if control:
                        event["control"] = control.name
                self.history.append(event)
                self.publish("action.result", event)
                if not verified:
                    raise RuntimeError("The observed result did not match the action expectation.")
                failures = 0
                before = after
            except (PermissionError, LookupError, RuntimeError, TimeoutError, ValueError, OSError) as error:
                self.transition(State.RECOVERING)
                detail = provider_error(error)
                self.history.append({"error": detail})
                self.publish("action.result", {"verified": False, "detail": detail})
                if isinstance(error, PermissionError) and "Focus left" in str(error):
                    self.transition(State.STOPPED, detail)
                    return self.state
                failures += 1
                before = await self.snapshot()
            except Exception as error:
                if not type(error).__module__.startswith("playwright."):
                    raise
                failures += 1
                self.transition(State.RECOVERING)
                detail = "Browser action failed. Inspect the current interface."
                self.history.append({"error": detail})
                self.publish("action.result", {"verified": False, "detail": detail})
                before = await self.snapshot()
        self.transition(State.FAILED, "Task reached its action limit.")
        return self.state

    async def execute(self, action: Action, route: str, approved: bool, details: dict) -> Result:
        if action.kind != Kind.WRITE:
            return await self.router.execute(action, route, approved)
        workspace = self.router.context.workspace
        path = action.target.path
        before = workspace.current(path)
        after = (action.text or "").encode()
        if details != change_details(path, before, after):
            raise RuntimeError("The file changed before execution.")
        workspace.write(path, after, before)
        self.sessions.checkpoint(self.id, path, before, after)
        return Result(ok=True, detail=file_diff(path, before, after),
                      data={"path": path, "verified": workspace.read(path) == after})
