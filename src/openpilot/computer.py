import asyncio
import sys
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

from .agent import Agent
from .applications import RECENT_PDF, Application, ApplicationManager, application_request
from .browser import origin
from .browser_manager import BrowserManager, InstalledBrowser, browser_name, unique_native_window
from .config import ProviderConfig, save_settings
from .context import ContextEngine
from .desktop import Desktop, mac_permissions
from .destinations import (
    DestinationResolver,
    explicit_url,
    public_search,
    same_destination,
    verified_login_origin,
)
from .hardware import hardware, resource_policy
from .installation import install_update, task_lease
from .intent_resolution import IntentResolutionEngine, Surface
from .model_center import ModelCenter
from .models import (
    Action,
    ContextSnapshot,
    Decision,
    Expectation,
    Kind,
    Level,
    Mode,
    Result,
    Scope,
    State,
)
from .permissions import CONTROL, READ, Permissions
from .planner import Planner
from .privacy import history_safe, safe_text
from .providers import Provider, provider_error, set_credential
from .recovery import selected
from .router import BROWSER, DESKTOP, Router
from .screen import KEY_CODES, Screen, main_monitor
from .service import Service
from .terminal import Terminal
from .updates import check_release
from .verification import check

CORE = {Kind.WAIT, Kind.FINISH, Kind.FAIL}
BROWSER_ACTIONS = (BROWSER | CORE) - {Kind.HOTKEY, Kind.SWITCH_TAB}
SCREEN_ACTIONS = (DESKTOP | CORE) - {Kind.INSPECT_BROWSER, Kind.HOTKEY}
FRONTEND_METHODS = {
    "system.hello", "system.doctor", "system.update", "agent.status", "agent.stop", "agent.approve", "agent.pause",
    "objective.submit", "computer.model.set", "computer.preferences",
    "computer.context", "computer.resume", "computer.handoff", "computer.trace", "computer.recheck",
    "sessions.list", "sessions.recap",
    "model.inventory", "model.inspect", "model.recommend", "model.benchmark", "model.vision", "model.verifier",
    "hardware.get", "routing.get", "routing.set", "model.install", "model.remove",
    "local.status", "local.start", "local.install.plan", "local.install", "local.catalog",
    "local.models", "local.select", "local.pull", "model.install.plan", "provider.test",
    "native.applications", "native.application", "native.windows", "native.window", "browser.inventory",
    "browser.preference", "browser.tabs", "browser.select_tab", "computer.permissions", "settings.motion",
    "settings.updates", "history.list", "history.remember", "history.settings", "history.clear",
    "sessions.export", "sessions.delete", "sessions.fork", "sessions.new", "skills.list", "mcp.list",
    "terminal.manual.open", "terminal.manual.write", "terminal.manual.close",
    "workspace.select", "engineering.submit", "database.local", "skills.select",
}


class ComputerPermissions(Permissions):
    def decide(self, action: Action, context: ContextSnapshot, route: str) -> Decision:
        if route == "core":
            allowed = action.kind in CORE or (action.kind == Kind.SCREENSHOT and self.scope.mode == Mode.BROWSER)
        elif route == "browser" and self.scope.mode == Mode.BROWSER:
            allowed = action.kind in BROWSER_ACTIONS and "browser" in context.sources
        elif route == "desktop" and self.scope.mode == Mode.DESKTOP:
            allowed = action.kind in SCREEN_ACTIONS and context.point_source == "desktop"
        else:
            allowed = False
        if not allowed or not self.granted(action.kind, route):
            return Decision.DENY
        if action.kind not in READ | CONTROL and self.scope.level == Level.READ_ONLY:
            return Decision.DENY
        if action.kind not in READ | CONTROL and self.scope.level == Level.ASK_PERMISSION:
            return Decision.ASK
        if route == "desktop" and context.window is not None and action.kind not in READ | CONTROL:
            target = selected(context, action.target.element if action.target else None)
            if action.kind in {Kind.MOVE_MOUSE, Kind.SCROLL} or (
                self.scope.level == Level.FULL_ACCESS and action.kind == Kind.CLICK and target and not target.risk
                and action.risk == "ordinary"
            ):
                return Decision.ALLOW
            return Decision.ASK
        if route == "browser" and urlsplit(context.url).hostname not in {"localhost", "127.0.0.1", "::1"}:
            target = selected(context, action.target.element if action.target else None)
            if action.kind in {Kind.CLICK, Kind.DOUBLE_CLICK, Kind.RIGHT_CLICK, Kind.PRESS_KEY, Kind.DRAG} and (
                action.risk != "ordinary" or not target or target.risk
            ):
                return Decision.ASK
        return Decision.ALLOW


class ComputerRouter(Router):
    computer_only = True
    browser_vision = False

    def available(self) -> list[str]:
        if self.context.browser and self.browser_vision:
            return sorted(BROWSER_ACTIONS | {Kind.SCREENSHOT})
        return sorted(BROWSER_ACTIONS if self.context.browser else SCREEN_ACTIONS)

    def route(self, action: Action) -> str:
        if action.kind == Kind.PRESS_KEY and (len(action.keys) != 1 or action.keys[0].lower() not in KEY_CODES):
            raise PermissionError("Use a navigation or editing key.")
        return super().route(action)

    async def execute(self, action: Action, route: str, approved: bool):
        local_fixture = urlsplit(self.context.scope.browser_url or "").hostname in {"localhost", "127.0.0.1", "::1"}
        return await super().execute(action, route, approved=approved or route == "browser" and local_fixture)


class EngineeringPermissions(Permissions):
    def granted(self, *tools: str) -> bool:
        return not ("terminal" in tools and not self.scope.workspace) and super().granted(*tools)

    def decide(self, action: Action, context: ContextSnapshot, route: str) -> Decision:
        decision = super().decide(action, context, route)
        if decision == Decision.ALLOW and (action.risk != "ordinary" or action.kind in {Kind.TERMINAL, Kind.TEST}):
            return Decision.ASK
        return decision


class ComputerService(Service):
    def __init__(self, emit, **kwargs):
        def report(method: str, data: dict) -> None:
            if method == "agent.context":
                data = {key: data[key] for key in ("session", "url", "title", "application")}
            elif method == "agent.action":
                data = {key: data[key] for key in ("session", "kind", "route", "reason")}
            elif method == "agent.confirmation":
                action = data["action"]
                data = {"id": data["id"], "tool": data["tool"], "action": action["kind"],
                        "reason": action["reason"], "details": data.get("details")}
            elif method not in {"agent.state", "browser.state", "computer.pointer", "local.progress",
                                "model.download", "task.phase", "model.request", "agent.activity",
                                "agent.confirmation_closed", "update.progress", "pty.output", "pty.finished"}:
                return
            emit(method, data)

        super().__init__(report, **kwargs)
        self.initializing: asyncio.Task | None = None
        self.model_operation: asyncio.Task | None = None
        self.selected_provider: Provider | None = None
        self.routed_config: ProviderConfig | None = None
        self.recent_pages: dict[str, str] = {}
        self.model_center = ModelCenter(self.ollama)
        self.resources: dict | None = None
        self.pending_login: tuple[str, str] | None = None
        self.applications = ApplicationManager()
        self.browsers = BrowserManager(self.applications)
        self.native_window: tuple[int, int, str] | None = None
        self.offered_windows: dict[int, tuple[int, str]] = {}

    def status(self) -> dict:
        actual = self.selected_provider.config if self.selected_provider else self.settings.reasoning
        return {**super().status(), "provider": actual.provider, "model": actual.model,
                "initializing": self.initializing is not None, "model_busy": self.model_operation is not None,
                "surface": self.settings.computer_surface, "web_search": self.settings.web_search,
                "browser_preference": self.settings.browser_preference, "native_browser": self.browsers.session_app,
                "updates": {"enabled": self.settings.update_checks, "auto_install": self.settings.automatic_updates,
                            "channel": self.settings.update_channel,
                            "offline": self.settings.offline},
                "history": {"persistent": self.settings.persistent_history, "limit": self.settings.history_limit},
                "native_pointer": self.settings.native_pointer,
                "verification": self.settings.verification, "verbose": self.settings.verbose}

    async def stop(self) -> None:
        if self.initializing and self.initializing is not asyncio.current_task():
            self.initializing.cancel()
            await asyncio.gather(self.initializing, return_exceptions=True)
        if self.model_operation and self.model_operation is not asyncio.current_task():
            self.model_operation.cancel()
            await asyncio.gather(self.model_operation, return_exceptions=True)
        self.pending_login = None
        if self.pty.active:
            await self.pty.close()
        await super().stop()

    async def call(self, method: str, params: dict):
        if method not in FRONTEND_METHODS:
            raise LookupError("This command is unavailable in openpilot.")
        return await super().call(method, params)

    async def _call(self, method: str, params: dict):
        if method == "objective.submit":
            with task_lease():
                self.initializing = asyncio.create_task(
                    self.submit_control(params["objective"], params.get("surface", self.settings.computer_surface)),
                )
                try:
                    return await self.initializing
                except asyncio.CancelledError:
                    if asyncio.current_task().cancelling():
                        raise
                    return {"handled": "stopped"}
                finally:
                    self.initializing = None
        if method == "system.update":
            if self.settings.offline:
                raise PermissionError("Update checks are disabled in offline mode.")
            channel = params.get("channel", self.settings.update_channel)
            if "confirm" in params:
                self.idle()
                return await self.run_model_operation(install_update(
                    channel, params["confirm"], lambda data: self.emit("update.progress", data),
                ))
            return await check_release(channel)
        if method == "settings.updates":
            self.idle()
            if set(params) - {"update_channel", "update_checks", "automatic_updates", "offline", "confirm"}:
                raise ValueError("Unknown update preference.")
            if "automatic_updates" in params and type(params["automatic_updates"]) is not bool:
                raise ValueError("Choose whether to install updates automatically.")
            if params.get("automatic_updates") and params.get("confirm") != "AUTO UPDATE":
                raise PermissionError("Confirm automatic installation of updates.")
            changes = {key: value for key, value in params.items() if key != "confirm"}
            if changes.get("update_channel", self.settings.update_channel) != self.settings.update_channel:
                changes["automatic_updates"] = False
            if changes.get("automatic_updates"):
                changes["update_checks"] = True
            elif changes.get("update_checks") is False:
                changes["automatic_updates"] = False
            self.settings = type(self.settings).model_validate({**self.settings.model_dump(), **changes})
            save_settings(self.settings)
            return self.status()
        if method.startswith("history."):
            if method == "history.list":
                values = self.db.input_history(self.settings.history_limit) if self.settings.persistent_history else []
                return {"entries": values, "limit": self.settings.history_limit}
            if method == "history.remember":
                value = params.get("value")
                if (self.settings.persistent_history and not self.pending_login
                        and not (self.agent and self.busy and self.agent.state == State.WAITING_USER)
                        and isinstance(value, str) and history_safe(value)):
                    self.db.remember_input(value, self.settings.history_limit)
                return {}
            if method == "history.clear":
                if params.get("confirm") != "CLEAR HISTORY":
                    raise PermissionError("Confirm clearing input history.")
                self.db.clear_input_history()
                return {}
            if set(params) - {"persistent_history", "history_limit"}:
                raise ValueError("Unknown history preference.")
            self.settings = type(self.settings).model_validate({**self.settings.model_dump(), **params})
            save_settings(self.settings)
            return self.status()
        if method == "sessions.new":
            self.idle()
            if self.pending_login:
                raise PermissionError("Finish or stop sign-in before starting a new session.")
            self.agent = self.selected = self.native_window = None
            self.browsers.session_app = self.browsers.authorized = None
            self.disconnect_database()
            self.scope = Scope()
            return self.status()
        if method in {"workspace.select", "database.local", "engineering.submit"}:
            return await self.engineering_command(method, params)
        if method.startswith("terminal.manual."):
            if method == "terminal.manual.close":
                await self.pty.close()
                return {"active": False}
            if method == "terminal.manual.write":
                self.pty.write(params["bytes"])
                return {"active": True}
            self.idle()
            if self.pending_login or self.scope.level == Level.READ_ONLY:
                raise PermissionError("Pause sign-in or change the read-only session before opening a shell.")
            path = params.get("path")
            if not isinstance(path, str) or params.get("confirm") != path or not Path(path).is_absolute():
                raise PermissionError("Confirm the absolute path for the manual shell.")
            directory = Path(path).resolve(strict=True)
            if not directory.is_dir():
                raise ValueError("Choose a directory for the manual shell.")
            await self.pty.open(directory, "default")
            return {"active": True, "directory": str(directory)}
        if method in {"native.applications", "native.application", "native.windows", "native.window",
                      "browser.inventory", "browser.preference", "browser.tabs", "browser.select_tab"}:
            return await self.surface_command(method, params)
        if method == "computer.permissions":
            self.idle()
            if "level" in params:
                level = Level(params["level"])
                if level == Level.FULL_ACCESS and params.get("confirm") != "FULL ACCESS":
                    raise PermissionError("Confirm Full Access for this session.")
                self.scope = self.scope.model_copy(update={"level": level})
            return {"level": self.scope.level}
        if method == "settings.motion":
            if set(params) - {"animations", "reduced_motion", "motion_speed", "terminal_fps", "theme", "native_pointer"}:
                raise ValueError("Unknown motion preference.")
            return await super()._call("settings.set", params) if params else self.status()
        if method == "computer.resume":
            if self.busy and self.agent.state in {State.WAITING_USER, State.PAUSED}:
                if params.get("id") not in (None, self.agent.id):
                    raise LookupError("Resume the task currently waiting for you.")
                self.agent.resume()
                return {"id": self.agent.id}
            if self.pending_login:
                return await self.resume_login()
            return await self.resume_control(params.get("id") or self.selected)
        if method == "computer.handoff":
            if not self.busy or not self.agent.router.context.browser:
                raise LookupError("Start a browser task before handing it off.")
            ident = self.agent.id
            await self.stop()
            return {"id": ident}
        if method == "computer.recheck":
            self.idle()
            if not self.agent or self.agent.id != self.selected or not self.agent.router.context.browser:
                raise LookupError("Open the previous browser session to recheck a result.")
            context = self.agent.router.context
            before = context.last_snapshot
            fresh = await context.capture()
            evidence = next((item.get("evidence") for item in reversed(self.agent.history)
                             if item.get("verified") and item.get("evidence")), None)
            if not evidence or not before or before.document != fresh.document:
                raise LookupError("No recorded evidence is available on the current document.")
            expected = Expectation.model_validate(evidence)
            return {"evidence": expected.kind, "verified": check(expected, before, fresh, Result(ok=True))}
        if method == "computer.trace":
            ident = params.get("id") or self.selected
            if not ident:
                return {"activity": []}
            session = self.db.get(ident)
            return {
                "session": ident, "status": session["state"], "actions": session["actions"], "tokens": session["tokens"],
                "activity": [item for item in self.db.events(ident, 500) if item["kind"] == "agent.activity"][-60:],
            }
        if method == "model.inventory":
            return await self.model_center.discover()
        if method == "model.recommend":
            return await self.model_center.recommend(
                self.settings.resource_profile, params.get("workload", "browser"), params.get("family"),
            )
        if method in {"model.inspect", "model.benchmark", "model.vision", "model.verifier"}:
            return await self.model_command(method, params)
        if method in {"local.pull", "model.install", "model.remove", "local.install"}:
            self.idle()
            result = await self.run_model_operation(super()._call(method, params))
            self.reset_route()
            return result
        if method == "system.doctor":
            data = await super()._call(method, params)
            catalog, device = await asyncio.gather(self.model_center.discover(), asyncio.to_thread(hardware))
            return {**data, "version": self.status()["version"], "python_executable": sys.executable,
                    "python_environment": sys.prefix, "runtimes": catalog["runtimes"],
                    "local_models": [{"name": item["model"], "declared": item["reported_capabilities"],
                                      "verified": item["verified"]} for item in catalog["models"]],
                    "catalog_offline": catalog["offline"],
                    "provider": self.settings.reasoning.provider, "model": self.settings.reasoning.model,
                    "surface": self.settings.computer_surface, "routing": self.settings.routing_policy,
                    "resources": resource_policy(self.settings.resource_profile, device),
                    "next_steps": diagnostics_steps(data, self.settings.reasoning.model)}
        if method == "computer.context":
            if not self.agent or not (snapshot := self.agent.router.context.last_snapshot):
                return {"sources": []}
            data = snapshot.model_dump(mode="json", include={"sources", "url", "title", "application"})
            return {**data, "actions": self.agent.actions, "tokens": self.agent.planner.tokens}
        if method == "computer.preferences":
            self.idle()
            if set(params) - {"computer_surface", "web_search", "bookmarks", "verification", "verbose",
                              "ollama_autostart"}:
                raise ValueError("Unknown computer preference.")
            if "bookmarks" in params and (
                not isinstance(params["bookmarks"], dict)
                or any(not isinstance(value, str) or not explicit_url(value)
                       for value in params["bookmarks"].values())
            ):
                raise ValueError("Bookmarks require valid web addresses.")
            settings = type(self.settings).model_validate({**self.settings.model_dump(), **params})
            save_settings(settings)
            self.settings = settings
            return self.status()
        if method == "computer.model.set":
            return await self.set_model(params)
        if method in {"routing.set", "local.select"}:
            result = await super()._call(method, params)
            self.reset_route()
            return result
        return await super()._call(method, params)

    async def engineering_command(self, method: str, params: dict) -> dict:
        self.idle()
        if self.pending_login:
            raise PermissionError("Finish or stop sign-in first.")
        if method == "workspace.select":
            path = params.get("path")
            if not isinstance(path, str) or not Path(path).is_absolute() or path != params.get("confirm"):
                raise PermissionError("Confirm an absolute workspace directory.")
            root = Path(path).resolve(strict=True)
            if not root.is_dir():
                raise ValueError("Select a workspace directory.")
            self.change_scope({"workspace": root, "mode": Mode.CODING, "cloud_context": False,
                               "browser_url": None, "window": None, "monitor": None})
            return {"workspace": str(root)}
        if method == "database.local":
            operation = params.get("operation")
            if operation in {"status", "disconnect", "playground", "schema"}:
                return await super()._call(f"database.{operation}", {})
            if operation == "connect":
                path = params.get("path")
                if not isinstance(path, str) or not Path(path).is_absolute() or params.get("confirm") != path:
                    raise PermissionError("Confirm an absolute SQLite file path.")
                return await super()._call("database.connect", {"path": path})
            raise ValueError("Choose status, disconnect, playground, schema or connect.")
        if not (self.scope.workspace or self.database):
            raise PermissionError("Select a workspace or a read-only SQLite database first.")
        self.scope = Scope(mode=Mode.CODING, workspace=self.scope.workspace, level=self.scope.level)
        permissions = EngineeringPermissions(self.scope)
        lease = task_lease()
        lease.__enter__()
        try:
            result = await self.start(params["objective"], permissions=permissions)
        except BaseException:
            lease.__exit__(None, None, None)
            raise
        self.task.add_done_callback(lambda _: lease.__exit__(None, None, None))
        return result

    async def surface_command(self, method: str, params: dict):
        self.idle()
        if method == "browser.inventory":
            return {"installed": await self.browsers.inventory(), "testing": bool(self.browser and self.browser.connected),
                    "preferred": self.settings.browser_preference}
        if method == "browser.preference":
            value = params.get("browser")
            if not isinstance(value, str) or not value:
                raise ValueError("Choose a browser from /browser list.")
            if value not in {"auto", "native", "default", "testing"}:
                selected = self.browsers.select(await self.browsers.discover(), explicit=value)
                if selected is None:
                    raise LookupError("Choose a browser from /browser list.")
                value = selected.application.id
            self.settings = type(self.settings).model_validate({**self.settings.model_dump(), "browser_preference": value})
            self.native_window = self.browsers.authorized = self.browsers.session_app = None
            save_settings(self.settings)
            return {"preferred": value}
        if method.startswith("browser."):
            if self.browsers.session_app or self.native_window or not self.browser or not self.browser.connected:
                raise LookupError("Tab selection is available in the testing browser. Use /windows for native windows.")
            if self.pending_login:
                raise PermissionError("Resume after completing sign-in before selecting a tab.")
            if method == "browser.tabs":
                return self.browser.user_tabs()
            url = await self.browser.select_tab(int(params["id"]))
            return {"url": url}
        if method == "native.applications":
            return [{**asdict(app), "path": str(app.path)} for app in await self.applications.discover()]
        if method == "native.application":
            app = self.applications.match(params["name"], await self.applications.discover())
            if app is None:
                raise LookupError("That application is unavailable. Check /apps for installed names.")
            if params.get("operation") == "inspect":
                return {"name": app.name, "version": app.version, **await self.applications.state(app)}
            if params.get("operation") == "quit":
                state = await self.applications.state(app)
                pid = params.get("pid")
                if type(pid) is not int or pid not in state.get("pids", []) or params.get("confirm") != f"QUIT {pid}":
                    raise PermissionError("Confirm the running application and process ID before quitting.")
                await asyncio.to_thread(self.applications.adapter.quit, app, pid)
                return {"requested": app.name, "state": await self.applications.state(app)}
            if params.get("operation") in {"open", "switch"}:
                if params["operation"] == "switch" and (await self.applications.state(app))["running"] is not True:
                    raise LookupError("Choose a running application to switch to.")
                return await self.open_application(app)
            raise ValueError("Choose open, switch or inspect.")
        observed = await asyncio.to_thread(self.applications.adapter.windows)
        if method == "native.windows":
            self.offered_windows = {item["id"]: (item["pid"], item["app"]) for item in observed}
            return observed
        ident = params.get("id")
        item = next((window for window in observed if window["id"] == ident), None)
        if type(ident) is not int or item is None or self.offered_windows.get(ident) != (item["pid"], item["app"]):
            raise LookupError("List the windows again before selecting one.")
        operation = params.get("operation", "use")
        if operation == "inspect":
            if self.native_window != (ident, item["pid"], item["app"]):
                raise PermissionError("Authorize this window with /windows use before inspecting it.")
            controls = await asyncio.to_thread(self.applications.adapter.inspect, ident)
            return [control.model_dump(mode="json") for control in controls]
        if operation in {"focus", "move"}:
            bounds = params.get("bounds", [])
            if operation == "move" and (not isinstance(bounds, list) or len(bounds) != 4
                    or any(type(value) is not int or abs(value) > 16000 for value in bounds)
                    or any(value < 100 for value in bounds[2:])):
                raise ValueError("Enter X Y WIDTH HEIGHT with positive window dimensions of at least 100.")
            await asyncio.to_thread(self.applications.adapter.window_command, ident, operation, tuple(bounds))
            fresh = await asyncio.to_thread(self.applications.adapter.windows)
            return next((window for window in fresh if (window["id"], window["pid"]) == (ident, item["pid"])), {})
        if operation != "use":
            raise ValueError("Select use or inspect for a window.")
        self.native_window = (ident, item["pid"], item["app"])
        self.browsers.session_app = None
        self.browsers.authorized = None
        for browser in await self.browsers.discover():
            if ident in {entry["id"] for entry in (await self.applications.state(browser.application))["windows"]}:
                self.browsers.session_app = browser.application.id
                self.browsers.authorized = (browser.application.id, ident, item["pid"])
                break
        return item

    async def open_application(self, app: Application, browser: InstalledBrowser | None = None,
                               url: str | None = None) -> dict:
        if self.pending_login:
            raise PermissionError("Finish or stop the sign-in task before changing applications.")
        self.native_window = None
        self.browsers.authorized = None
        state = (await self.browsers.open(browser, url) if browser else await self.applications.open(app, url))
        if browser is None:
            self.browsers.session_app = None
        if self.native_auto_allowed():
            self.native_window = unique_native_window(state.get("windows", []))
            if browser and self.native_window:
                window, pid, _ = self.native_window
                self.browsers.authorized = (app.id, window, pid)
        italian = self.settings.language == "it"
        message = (f"{app.name} è in esecuzione." if italian else f"{app.name} is running.")
        if state["running"] is not True or url:
            message = (f"Richiesta di apertura inviata a {app.name}." if italian else
                       f"Sent the open request to {app.name}.")
        return {"handled": "application", "application": app.name, "id": app.id, "url": url,
                "application_state": state, "browser_message": message}

    async def native_open_request(self, objective: str, surface: Surface) -> dict | None:
        if surface == "screen":
            return None
        request = application_request(objective)
        if request:
            name, site = request
            if site is None and surface == "auto" and RECENT_PDF.fullmatch(name.removeprefix("the ")):
                filename = await self.applications.open_recent_pdf()
                message = (f"Richiesta di apertura inviata per {filename}." if self.settings.language == "it" else
                           f"Sent the open request for {filename}.")
                return {"handled": "application", "browser_message": message}
            explicit = browser_name(name)
            if explicit:
                browser = self.browsers.select(await self.browsers.discover(), explicit=explicit)
                url = await DestinationResolver(self.settings.bookmarks).resolve(site) if site else None
                return await self.open_application(browser.application, browser, url)
            if surface == "auto" and site is None:
                apps = await self.applications.discover()
                if app := self.applications.match(name, apps):
                    choices = await self.browsers.discover([app])
                    return await self.open_application(app, choices[0] if choices else None)
        return None

    async def open_website(self, destination: str | None) -> dict:
        if self.settings.browser_preference == "testing" or (
                self.browser and self.browser.connected and self.settings.browser_preference == "auto"
                and not self.browsers.session_app):
            return {**await self.open_browser(destination), "handled": "browser"}
        selected = self.browsers.select(await self.browsers.discover(), preferred=self.settings.browser_preference)
        if selected is None:
            raise LookupError("No native browser was found. Choose /browser testing to use managed Chromium.")
        return await self.open_application(selected.application, selected, destination)

    def native_auto_allowed(self) -> bool:
        if self.scope.level != Level.FULL_ACCESS:
            return False
        permissions = mac_permissions()
        return permissions["screen"] and permissions["accessibility"]

    async def discover_native_browser_window(self) -> None:
        """Reuse only a unique visible window under the user's Full Access grant."""
        if self.native_window or not self.native_auto_allowed():
            return
        preference = self.settings.browser_preference
        if preference == "testing" and not self.browsers.session_app:
            return
        choices = await self.browsers.discover()
        if self.browsers.session_app:
            choices = [item for item in choices if item.application.id == self.browsers.session_app]
        elif preference == "default":
            choices = [item for item in choices if item.default]
        elif preference not in {"auto", "native"}:
            choices = [item for item in choices if preference in {item.name, item.application.id}]
        candidates = []
        for browser in choices:
            state = await self.applications.state(browser.application)
            candidates.extend((browser, window) for window in state.get("windows", []))
        target = unique_native_window([window for _, window in candidates])
        if target is None:
            return
        browser = next(browser for browser, window in candidates
                       if (window["id"], window["pid"], window["app"]) == target)
        self.native_window = target
        self.browsers.session_app = browser.application.id
        self.browsers.authorized = (browser.application.id, target[0], target[1])

    async def native_task(self, objective: str) -> dict:
        selected = self.native_window
        if selected is None:
            raise LookupError("Use /windows to select a native window, or /browser testing for structured browser control.")
        window, pid, name = selected
        permissions = mac_permissions()
        if not (permissions["screen"] and permissions["accessibility"]):
            raise PermissionError("Grant Screen Recording and Accessibility to the launcher in macOS Settings.")
        pointer = (self.pointer("screen") if self.settings.native_pointer and not self.settings.reduced_motion else None)
        desktop = Desktop(window, None, pointer=pointer, speed=self.settings.motion_speed)
        desktop.identity = (pid, name)
        scope = Scope(mode=Mode.DESKTOP, window=window, level=self.scope.level)
        await self.prepare_route()
        desktop.target()
        await asyncio.to_thread(self.applications.adapter.window_command, window, "focus")
        return self.launch_control(objective, scope, desktop=desktop)

    def reset_route(self) -> None:
        self.selected_provider = None
        self.routed_config = None
        self.resources = None

    async def run_model_operation(self, operation) -> dict:
        self.model_operation = asyncio.create_task(operation)
        try:
            return await self.model_operation
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            return {"cancelled": True}
        finally:
            self.model_operation = None

    async def model_command(self, method: str, params: dict) -> dict:
        self.idle()
        catalog = await self.model_center.discover()
        name = params.get("model") or self.settings.reasoning.model
        choices = [item for item in catalog["models"] if item["model"] == name]
        choice = next((item for item in choices if item["endpoint"] == self.settings.reasoning.base_url),
                      choices[0] if choices else None)
        if method == "model.inspect":
            if choice:
                return {**choice, "offline": catalog["offline"]}
            config = self.settings.reasoning
            if name and name == config.model and config.provider != "ollama":
                return {"model": name, "runtime": config.provider, "local_endpoint": config.local,
                        "vision_verified": config.vision_verified, "reported_capabilities": []}
            raise LookupError("The selected model is not in the local catalog.")
        if not choice or catalog["offline"]:
            raise LookupError("Start Ollama and choose an installed model.")
        config = ProviderConfig(model=choice["model"], endpoint=choice["endpoint"], timeout=120)
        if method == "model.verifier":
            self.settings = self.settings.model_copy(update={
                "provider_profiles": {**self.settings.provider_profiles, "local-review": config},
                "model_roles": {**self.settings.model_roles, "verification": "local-review"},
            })
            save_settings(self.settings)
            return {"verification": choice["model"]}
        if method == "model.vision":
            if "vision" not in choice["reported_capabilities"]:
                raise RuntimeError("This local model does not declare vision support.")
            self.settings = self.settings.model_copy(update={"vision": config})
            save_settings(self.settings)
            return {"vision": choice["model"]}
        provider = Provider(config, runtime={
            "emit": self.emit, "ollama_stream": True, "ollama_tools": True, "ollama_context": 2048,
        })
        return await self.run_model_operation(self.model_center.benchmark(
            provider, emit=self.emit, vision=params.get("vision") is True,
            repeats=max(1, min(3, int(params.get("repeats", 1)))),
            matrix=params.get("matrix") is True,
        ))

    async def set_model(self, params: dict) -> dict:
        self.idle()
        config = ProviderConfig.model_validate(params["config"])
        if not config.model or not config.base_url:
            raise RuntimeError("Enter the model ID and its endpoint.")
        if config.provider == "ollama" and not config.local:
            raise PermissionError("Use a loopback Ollama endpoint for a local model.")
        if not config.local and params.get("share_context") is not True:
            raise PermissionError("Select the API model for computer control before submitting a task.")
        secret = params.get("secret", "")
        if not isinstance(secret, str) or len(secret) > 4096:
            raise RuntimeError("Use an API key of at most 4,096 characters.")
        config = config.model_copy(update={"vision_verified": False})
        if secret:
            await asyncio.to_thread(set_credential, config, secret)
        updated = self.settings.model_copy(update={
            "reasoning": config, "computer_api": None if config.local else api_target(config),
        })
        save_settings(updated)
        self.settings = updated
        self.reset_route()
        return self.status()

    async def submit_control(self, objective: str, surface: Surface) -> dict:
        self.idle()
        if self.pty.active:
            raise RuntimeError("Close the manual shell before submitting a task.")
        if not isinstance(objective, str) or not objective.strip() or len(objective) > 12000:
            raise RuntimeError("Enter a task of at most 12,000 characters.")
        if surface not in ("auto", "browser", "screen"):
            raise RuntimeError("Choose Auto, Browser or Screen for the task.")
        if self.pending_login:
            raise PermissionError("Complete sign-in and use /resume before submitting another task.")
        native = await self.native_open_request(objective, surface)
        if native:
            return native
        current = await self.browser.select_current_page() if self.browser and self.browser.connected else None
        active = ("browser" if self.browsers.session_app or current else
                  "screen" if self.native_window or self.scope.mode == Mode.DESKTOP else None)
        self.emit("task.phase", {"phase": "understanding"})
        task = await IntentResolutionEngine(None, self.prepare_route).resolve(objective, surface, current=current,
                                                                               active_surface=active)
        intent = task.intent
        if intent.operation == "resume":
            return await self.resume_control(self.selected, current=current)
        self.emit("task.phase", {"phase": "resolving", "surface": intent.surface})
        if intent.surface == "screen":
            if self.native_window and surface != "screen":
                return await self.native_task(task.objective)
            await self.prepare_route()
            return self.screen_task(task.objective)
        search = public_search if self.settings.web_search else None
        resolver = DestinationResolver(self.settings.bookmarks, search)
        destination = await resolver.resolve(
            intent.destination, recent=tuple(self.recent_pages.items()), login=intent.operation == "login",
        ) if intent.destination else None
        if intent.operation == "open":
            return await self.open_website(destination)
        if intent.operation == "act" and not destination and (not current or self.browsers.session_app):
            await self.discover_native_browser_window()
        if self.settings.browser_preference != "testing" and (
            self.native_window or self.browsers.session_app
            or self.settings.browser_preference not in {"auto", "default"}
        ):
            if intent.operation == "act" and not destination and self.browsers.session_app:
                await self.discover_native_browser_window()
                if self.native_window:
                    return await self.native_task(task.objective)
            raise LookupError("Select the native browser window with /windows, or choose /browser testing for this task.")
        if destination:
            parts = urlsplit(destination)
            reuse = current and not (parts.query or parts.fragment) and same_destination(current, destination) and (
                parts.path in {"", "/"} or parts.path == urlsplit(current).path
            )
            if not reuse:
                self.emit("task.phase", {"phase": "initializing", "surface": "browser"})
                opened = await self.open_browser(destination)
                if opened["browser_warning"]:
                    return {**opened, "handled": "browser"}
                current = await self.browser.select_current_page()
                if not current or not same_destination(current, destination):
                    raise PermissionError("The page redirected to another site. Check the destination in Chromium.")
            title = safe_text(await self.browser.page.title(), 160)
            if title:
                self.recent_pages[title] = current
                if len(self.recent_pages) > 12:
                    del self.recent_pages[next(iter(self.recent_pages))]
        if not current:
            raise LookupError("Name a website to open, or send the task from an openpilot. browser page.")
        if intent.operation == "login":
            self.emit("task.phase", {"phase": "login", "surface": "browser"})
            login = await self.browser.open_login(lambda url: verified_login_origin(url, destination or current))
            self.pending_login = (current, login)
            handoff = ("Accesso richiesto.\nCompleta l’autenticazione nel browser.\nPoi usa /resume."
                       if self.settings.language == "it" else
                       "Login required.\nComplete authentication in your browser.\nPress Resume when ready.")
            return {**self.status(),
                    "handled": "browser", "browser_warning": None, "browser_message": handoff, "handoff": True}
        scope = Scope(mode=Mode.BROWSER, browser_url=current, level=self.scope.level)
        await self.prepare_route()
        return self.launch_control(task.objective, scope, browser=self.browser)

    async def resume_login(self) -> dict:
        self.idle()
        original, login = self.pending_login
        if not self.browser or not self.browser.connected:
            raise LookupError("The sign-in browser was closed. Stop the sign-in task to continue.")
        current = await self.browser.select_current_page(original)
        if not current or current == login:
            raise PermissionError("Finish sign-in and return to the original site before resuming.")
        await self.browser.require_manual_authentication()
        self.pending_login = None
        message = ("Il browser è tornato al sito di partenza." if self.settings.language == "it" else
                   "The browser returned to the original site.")
        return {**self.change_scope({"browser_url": current, "mode": Mode.BROWSER}),
                "handled": "browser", "browser_warning": None, "browser_message": message}

    async def prepare_route(self) -> Provider | None:
        policy = self.settings.routing_policy
        configured = self.settings.reasoning
        if self.resources is None:
            device = await asyncio.to_thread(hardware)
            self.resources = resource_policy(self.settings.resource_profile, device)
        if policy in {"automatic", "local-first", "local-only"} and (
            not configured.model or not configured.local
        ):
            selection = await self.model_center.recommend(self.settings.resource_profile, "browser")
            candidate = None if selection["offline"] else selection["recommended"]
            self.routed_config = ProviderConfig(model=candidate["model"], endpoint=candidate["endpoint"]) if candidate else None
        model = self.routed_config or configured
        if model.model:
            await self.ensure_model_server(model)
        provider = self.provider()
        if provider and provider.config.provider == "ollama" and not provider.runtime.get("local_verified"):
            info = await provider.installed_model()
            if info["remote"]:
                raise PermissionError("Choose a model with weights installed on this computer.")
            provider.runtime["local_verified"] = True
        return provider

    def screen_task(self, objective: str, *, previous: str | None = None) -> dict:
        self.emit("task.phase", {"phase": "initializing", "surface": "screen"})
        monitor, display = main_monitor()
        scope = Scope(mode=Mode.DESKTOP, monitor=monitor, preview=True, level=self.scope.level)
        return self.launch_control(objective, scope, desktop=Screen(monitor, display, self.pointer("screen")),
                                   previous=previous)

    async def resume_control(self, ident: str | None, *, current: str | None = None) -> dict:
        self.idle()
        if not ident:
            raise LookupError("Choose a previous session to resume.")
        session = self.db.get(ident)
        scope = Scope.model_validate_json(session["scope"])
        if session["state"] == State.COMPLETED:
            raise RuntimeError("That task is complete. Send a follow-up request.")
        if scope.mode != Mode.BROWSER or not scope.browser_url:
            raise PermissionError("Resume is available for browser tasks with a recorded origin.")
        if not self.browser or not self.browser.connected:
            opened = await self.open_browser(scope.browser_url)
            if opened["browser_warning"]:
                raise LookupError(opened["browser_warning"])
        current = current or await self.browser.select_current_page()
        if current and origin(scope.browser_url) == origin(current):
            await self.prepare_route()
            session_scope = Scope(mode=Mode.BROWSER, browser_url=current, level=self.scope.level)
            return self.launch_control(session["objective"], session_scope, browser=self.browser, previous=ident)
        raise PermissionError("Open the original site in Chromium before resuming its task.")

    def provider(self) -> Provider | None:
        config = self.routed_config or self.settings.reasoning
        if not config.model or not config.base_url:
            return None
        if not config.local and self.settings.computer_api != api_target(config):
            return None
        if (self.settings.routing_policy == "local-only" and not config.local
                or self.settings.routing_policy == "cloud-only" and config.local):
            return None
        if config.provider == "ollama":
            if not config.local or config.model.casefold().endswith((":cloud", "-cloud")):
                return None
            if config.timeout == ProviderConfig.model_fields["timeout"].default:
                config = config.model_copy(update={"timeout": 120})
        if self.selected_provider is None or self.selected_provider.config != config:
            runtime = {key: self.resources[key] for key in ("ollama_context", "keep_alive")
                       if self.resources and key in self.resources}
            self.selected_provider = Provider(config, runtime={
                **runtime, "ollama_think": False, "ollama_stream": True, "ollama_tools": True, "emit": self.emit,
            })
        return self.selected_provider

    def pointer(self, surface: str):
        def moved(x: float, y: float) -> None:
            self.emit("computer.pointer", {"surface": surface, "x": x, "y": y})

        return moved

    def launch_control(self, objective: str, scope: Scope, *, browser=None, desktop=None,
                       previous: str | None = None) -> dict:
        config = self.routed_config or self.settings.reasoning
        if not config.model or not config.base_url:
            raise LookupError("Choose a model with Ctrl+O before starting a task.")
        if not config.local and self.settings.computer_api != api_target(config):
            raise PermissionError("Choose the API model with Ctrl+O to send this task’s observations to it.")
        if config.provider == "ollama" and (not config.local or config.model.casefold().endswith((":cloud", "-cloud"))):
            raise PermissionError("Choose an installed Ollama model or configure an API model.")
        scope = scope.model_copy(update={"cloud_context": not config.local})
        self.scope = scope
        context = ContextEngine(scope, browser, desktop, None, focused_browser=browser is not None)
        router = ComputerRouter(context, Terminal(self.emit))
        provider = self.provider()
        if provider is None:
            raise PermissionError("Select a permitted local or API model.")
        config = provider.config
        planner = Planner(provider, computer_only=True)
        saved = previous or self.db.create(safe_text(objective, 12000), scope, config.provider, config.model)
        self.selected = saved
        agent = Agent(planner, router, ComputerPermissions(scope), self.db, self.settings, self.emit, saved)
        self.agent = agent

        async def run() -> None:
            agent.transition(State.OBSERVING)
            if browser:
                browser.controlled = True
                browser.pointer = self.pointer("browser")
            try:
                async with asyncio.timeout(self.settings.max_duration):
                    await self.ensure_model_server(config)
                    vision = config.vision_verified
                    if config.provider == "ollama":
                        info = await provider.installed_model()
                        if info["remote"]:
                            raise PermissionError("Choose an Ollama model with weights installed on this computer.")
                        vision = vision or "vision" in info["reported_capabilities"]
                    alternate = self.settings.vision
                    if (not vision and alternate and alternate.local and alternate.model
                            and alternate != config and self.settings.routing_policy != "cloud-only"):
                        await self.ensure_model_server(alternate)
                        candidate = Provider(alternate, runtime={
                            "ollama_stream": True, "keep_alive": 0, "ollama_context": 2048, "emit": self.emit,
                        })
                        if alternate.provider == "ollama":
                            info = await candidate.installed_model()
                            vision = not info["remote"] and "vision" in info["reported_capabilities"]
                        else:
                            vision = alternate.vision_verified
                        if vision:
                            provider.runtime["keep_alive"] = 0
                            candidate.config = alternate.model_copy(update={"vision_verified": True})
                            planner.vision = candidate
                    review_config = self.settings.provider_profiles.get(self.settings.model_roles.get("verification", ""))
                    if (review_config and review_config.local and review_config.model != config.model
                            and self.settings.routing_policy != "cloud-only"):
                        verifier = Provider(review_config, runtime={
                            "ollama_stream": True, "ollama_tools": True, "keep_alive": 0,
                            "ollama_context": 2048, "emit": self.emit,
                        })
                        try:
                            if review_config.provider == "ollama" and not (await verifier.installed_model())["remote"]:
                                provider.runtime["keep_alive"] = 0
                                planner.verifier = verifier
                        except (RuntimeError, OSError):
                            agent.events.publish("verification.fallback", "planner")
                    if desktop:
                        context.omit_desktop_pixels = not vision
                    router.browser_vision = bool(browser and vision)
                    with task_lease():
                        await agent.run(objective)
            except asyncio.CancelledError:
                raise
            except TimeoutError:
                agent.transition(State.FAILED, "Task reached its time limit.")
            except Exception as error:
                agent.transition(State.FAILED, provider_error(error))
            finally:
                if browser:
                    try:
                        await browser.clear_pointer()
                    finally:
                        browser.controlled = False
                if isinstance(desktop, Screen):
                    desktop.marker.hide()

        self.task = asyncio.create_task(run())
        if self.emergency is None and desktop:
            self.emergency = asyncio.create_task(self.watch_emergency())
        return {"id": saved, "surface": "browser" if browser else "screen"}


def api_target(config: ProviderConfig) -> str:
    return "|".join((config.provider, config.base_url, config.model, config.credential_profile))


def diagnostics_steps(data: dict, model: str) -> list[str]:
    messages = []
    if not data["bun"] or not data["opentui"]:
        messages.append("Run setup from the source checkout to prepare Bun and OpenTUI.")
    if not data["chromium"]:
        messages.append("Install Chromium with python -m playwright install chromium.")
    if not model:
        messages.append("Use Ctrl+O to choose an installed model or configure an API model.")
    permissions = data["macos_permissions"]
    if permissions["supported"] and (not permissions["screen"] or not permissions["accessibility"]):
        messages.append("Enable Screen Recording and Accessibility for your terminal to control the Mac.")
    return messages
