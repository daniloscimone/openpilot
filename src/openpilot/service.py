import asyncio
import base64
import io
import platform
import re
import secrets
import time
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from . import __version__
from .agent import Agent
from .browser import Browser, origin
from .config import ProviderConfig, Settings, home, load_settings, save_settings
from .context import ContextEngine
from .custom_commands import catalog, render
from .database import DatabasePlayground, SQLiteReader, adapter_registry, open_sqlite
from .desktop import Desktop, emergency_pressed, mac_permissions, monitors, windows
from .diagnostics import doctor
from .files.attachments import Attachments, read_attachment
from .files.registry import INPUT_LIMIT, Registry
from .hardware import hardware, resource_policy, toolchains
from .intent import browser_intent
from .local_models import library_tags, pull, registry_plan, remove
from .mcp_client import McpClient, McpStore, ServerConfig
from .model_router import ModelRouter
from .models import Decision, Kind, Level, Mode, Scope, State
from .ollama_runtime import MANAGED_ENDPOINT, SYSTEM_ENDPOINT, OllamaRuntime
from .permissions import Permissions, Rule
from .planner import Planner
from .preview import PreviewWindow
from .privacy import safe_text
from .providers import Provider, provider_error, set_credential
from .pty_terminal import ManualPty
from .router import Router
from .sessions import Sessions
from .skills import SkillCatalog
from .terminal import Terminal
from .updates import check_release
from .workspace import Workspace, file_diff


class Service:
    def __init__(self, emit: Callable[[str, dict], None], *, storage: Path | None = None,
                 settings: Settings | None = None):
        self.emit = emit
        self.settings = settings or load_settings()
        self.db = Sessions(storage or home() / "sessions.sqlite3")
        self.scope = Scope()
        self.rules: dict[str, Decision] = {}
        self.agent: Agent | None = None
        self.task: asyncio.Task | None = None
        self.browser: Browser | None = None
        self.browser_opening: asyncio.Task | None = None
        self.selected: str | None = None
        self.plan: tuple[str, Scope] | None = None
        self.skill_name: str | None = None
        self.full_challenge: str | None = None
        self.scope_pid: int | None = None
        self._lock = asyncio.Lock()
        self.emergency: asyncio.Task | None = None
        self.pty = ManualPty(emit)
        self.attachments = Attachments()
        self.ollama = OllamaRuntime(home(), emit)
        self.preview = PreviewWindow()
        self.database: SQLiteReader | None = None
        self.playground: DatabasePlayground | None = None

    @property
    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    def idle(self) -> None:
        if self.busy:
            raise RuntimeError("Stop the current task before changing its settings.")

    def status(self) -> dict:
        return {
            "version": __version__, "scope": self.scope.model_dump(mode="json"),
            "provider": self.settings.reasoning.provider, "model": self.settings.reasoning.model,
            "vision": self.settings.vision is not None or self.settings.reasoning.vision_verified,
            "state": self.agent.state if self.agent else State.IDLE,
            "busy": self.busy, "selected": self.selected, "rules": self.rules,
            "browser_opening": bool(self.browser_opening and not self.browser_opening.done()),
            "attachments": len(self.attachments.items),
            "database": self.database.info() if self.database else None, "language": self.settings.language,
            "theme": self.settings.theme, "motion": {
                "profile": self.settings.animations, "reduced": self.settings.reduced_motion,
                "startup": self.settings.startup_animation, "pilot": self.settings.pilot_core,
                "speed": self.settings.motion_speed, "terminal_fps": self.settings.terminal_fps,
                "dashboard": self.settings.dashboard_animation,
            }, "tokens": (self.agent.initial_tokens + self.agent.planner.tokens)
            if self.agent else 0,
        }

    async def close(self) -> None:
        await self.stop()
        await self.pty.close()
        await self.preview.close()
        await self.ollama.close()
        if self.playground:
            self.playground.close()
        if self.emergency:
            self.emergency.cancel()
            await asyncio.gather(self.emergency, return_exceptions=True)
        if self.browser:
            await self.browser.close()
        self.db.close()

    async def watch_emergency(self):
        while True:
            if self.busy and emergency_pressed(self.settings.emergency_modifiers):
                await self.stop()
            await asyncio.sleep(0.05)

    async def stop(self) -> None:
        if self.busy:
            assert self.agent and self.task
            self.agent.stop()
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            if self.agent.state != State.STOPPED:
                self.agent.transition(State.STOPPED, "Agent stopped.")

    def change_scope(self, values: dict) -> dict:
        self.idle()
        if set(values) - set(Scope.model_fields):
            raise ValueError("Unknown scope property.")
        merged = {**self.scope.model_dump(), **values}
        targets = {"workspace", "window", "monitor", "browser_url", "mode"}
        if values.get("level") == Level.FULL_ACCESS:
            merged["auto_execute"] = True
        elif merged["level"] == Level.FULL_ACCESS and values.get("auto_execute") is False:
            merged["level"] = Level.AUTO_APPROVE
        if "cloud_context" not in values and any(
            getattr(self.scope, key) != values[key] for key in targets & values.keys()
        ):
            merged["cloud_context"] = False
        updated = Scope.model_validate(merged)
        if "workspace" in values and updated.workspace:
            updated = updated.model_copy(update={"workspace": updated.workspace.resolve(strict=True)})
        if updated.browser_url:
            origin(updated.browser_url)
        if "window" in values:
            self.scope_pid = None
            if updated.window is not None:
                target = next((item for item in windows() if item["id"] == updated.window), None)
                if target is None:
                    raise LookupError("The selected window is unavailable.")
                self.scope_pid = target["pid"]
        self.scope = updated
        if values:
            self.full_challenge = None
            self.plan = None
        return self.status()

    async def open_browser(self, url: str | None) -> dict:
        self.idle()
        if url is not None:
            Scope(browser_url=url)
            origin(url)
        if not Permissions(self.scope, tuple(Rule(tool, decision) for tool, decision in self.rules.items())).granted("browser"):
            raise PermissionError("Browser access is denied.")
        opening = asyncio.create_task(self._open_browser(url))
        self.browser_opening = opening
        self.emit("browser.state", {"opening": True})
        try:
            async with asyncio.timeout(35):
                return await opening
        except TimeoutError:
            raise RuntimeError("The browser did not open in time. Try again.") from None
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            raise RuntimeError("Browser opening stopped.") from None
        finally:
            self.browser_opening = None
            self.emit("browser.state", {"opening": False})

    async def _open_browser(self, url: str | None) -> dict:
        if not self.browser or not self.browser.profile or not self.browser.connected:
            if self.browser:
                await self.browser.close()
            candidate = Browser(url, profile=home() / "browser-profile")
            await candidate.start()
            self.browser = candidate
        warning = await self.browser.open_for_user(url)
        return {**self.change_scope({"browser_url": url, "mode": Mode.BROWSER, "cloud_context": False}),
                "browser_warning": warning}

    async def submit_objective(self, objective: str) -> dict:
        if not isinstance(objective, str) or not objective.strip() or len(objective) > 12000:
            raise ValueError("Enter an objective of at most 12,000 characters.")
        intent = browser_intent(objective)
        if intent is None:
            return await self.start(objective)
        result = await self.open_browser(intent.url)
        if intent.follow_on and not result["browser_warning"]:
            try:
                return await self.start(intent.follow_on)
            except (PermissionError, LookupError, RuntimeError) as error:
                result["continuation_error"] = provider_error(error)
        return {**result, "handled": "browser"}

    async def router(self, *, start_browser: bool = True) -> Router:
        scope = self.scope
        policy = Permissions(scope, tuple(Rule(tool, decision) for tool, decision in self.rules.items()))
        browser = None
        desktop = None
        workspace = None
        if scope.mode in {Mode.HYBRID, Mode.BROWSER} and scope.browser_url and policy.granted("browser"):
            if self.browser and self.browser.url == scope.browser_url:
                browser = self.browser
            elif start_browser:
                candidate = Browser(scope.browser_url)
                await candidate.start()
                if self.browser:
                    await self.browser.close()
                self.browser = browser = candidate
        full_access = scope.level == Level.FULL_ACCESS
        monitor = scope.monitor
        if (full_access and scope.mode == Mode.DESKTOP and scope.window is None and monitor is None
                and self.settings.screen_context and mac_permissions()["screen"]):
            monitor = 0
        if (scope.mode in {Mode.HYBRID, Mode.DESKTOP} and (scope.window is not None or monitor is not None)
                and policy.granted("desktop", Kind.SCREENSHOT)):
            desktop = Desktop(scope.window, monitor, full_access=full_access)
            if scope.window is not None:
                item = desktop.target()
                if self.scope_pid != item["pid"]:
                    raise PermissionError("Select the authorized window again.")
                desktop.identity = (item["pid"], item["app"])
        if scope.workspace and scope.mode in {Mode.HYBRID, Mode.CODING} and policy.granted("workspace", Kind.LIST):
            workspace = Workspace(scope.workspace)
        database = self.database if policy.granted("database", Kind.DB_SCHEMA) else None
        return Router(ContextEngine(
            self.scope, browser, desktop, workspace,
            screen_context=self.settings.screen_context and policy.granted(Kind.SCREENSHOT),
            attachments=tuple(self.attachments.items.values()) if policy.granted("attachments") else (),
            database=database,
        ), Terminal(self.emit))

    async def start(self, objective: str, *, planning: bool = False, previous: str | None = None,
                    custom: str = "", permissions: Permissions | None = None) -> dict:
        self.idle()
        if self.pty.active:
            raise RuntimeError("Close the manual terminal before running the agent.")
        if not isinstance(objective, str) or not objective.strip() or len(objective) > 12000:
            raise ValueError("Enter an objective of at most 12,000 characters.")
        router = await self.router()
        route = ModelRouter(self.settings, self.scope).select(
            has_database=router.context.database is not None,
            images=any(item.preview.image for item in router.context.attachments),
        )
        config, vision = route.primary, route.vision
        for selected_model in (config, vision, route.verification):
            if selected_model:
                await self.ensure_model_server(selected_model)
        limits = await asyncio.to_thread(lambda: resource_policy(self.settings.resource_profile, hardware()))
        ident = previous or self.db.create(safe_text(objective, 12000), self.scope, config.provider, config.model)
        self.selected = ident
        skills = SkillCatalog(self.scope.workspace).list() if self.skill_name else {}
        skill = skills.get(self.skill_name) if self.skill_name else None
        planner = Planner(Provider(config, runtime=limits), Provider(vision, runtime=limits) if vision else None,
                          skill=skill.instructions[:8000] if skill else "", custom=custom,
                          attachments=router.context.attachments,
                          full_access=router.full_access,
                          verifier=Provider(route.verification, runtime=limits) if route.verification else None)
        self.emit("model.routed", {"policy": route.policy, "role": route.role, "model": config.model,
                                   "provider": config.provider, "vision": vision.model if vision else None,
                                   "verification": route.verification.model if route.verification else None,
                                   "resources": limits})
        self.agent = Agent(planner, router, permissions or Permissions(
            self.scope, tuple(Rule(tool, decision) for tool, decision in self.rules.items())),
                           self.db, self.settings, self.emit, ident)
        browser = router.context.browser
        agent = self.agent

        async def run() -> None:
            if browser:
                browser.controlled = True
            try:
                await agent.run(objective, planning_only=planning)
            finally:
                if browser and browser.profile:
                    browser.controlled = False

        self.task = asyncio.create_task(run())
        if self.emergency is None:
            self.emergency = asyncio.create_task(self.watch_emergency())
        if planning:
            self.plan = (objective, self.scope)
        return {"id": ident}

    async def resume(self, ident: str | None) -> dict:
        if self.busy and ident is None:
            self.agent.resume()
            return self.status()
        self.idle()
        saved = self.db.get(ident or self.selected or "")
        if saved["state"] == State.COMPLETED:
            raise ValueError("This session is complete. Fork it to start another task.")
        # Re-grant scope in the frontend each time. Persisted scope is an audit record.
        old = Scope.model_validate_json(saved["scope"])
        keys = ("workspace", "window", "monitor", "browser_url", "mode")
        if any(getattr(old, item) != getattr(self.scope, item) for item in keys):
            raise PermissionError("Re-authorize the recorded workspace, window, monitor and browser scope.")
        return await self.start(saved["objective"], previous=saved["id"])

    def disconnect_database(self):
        if self.database:
            self.database.cancel()
        self.database = None
        if self.playground:
            self.playground.close()
            self.playground = None

    def revoke_cloud_context(self):
        self.scope = self.scope.model_copy(update={"cloud_context": False})
        self.plan = None

    async def ensure_model_server(self, config: ProviderConfig) -> None:
        if config.provider == "ollama" and config.local:
            await self.ollama.recover(config.base_url, autostart=(
                config.base_url == MANAGED_ENDPOINT or self.settings.ollama_autostart
            ))

    async def local_config(self, endpoint: str, model: str = "") -> ProviderConfig:
        if endpoint not in (SYSTEM_ENDPOINT, MANAGED_ENDPOINT):
            raise PermissionError("Choose an Ollama server from the local setup menu.")
        config = ProviderConfig(provider="ollama", model=model, endpoint=endpoint)
        await self.ensure_model_server(config)
        return config

    async def call(self, method: str, params: dict):
        if method in {"system.hello", "agent.status"}:
            return self.status()
        if method == "database.cancel":
            if self.database:
                self.database.cancel()
            return {"cancelled": self.database is not None}
        if method == "agent.stop":
            if self.browser_opening and not self.browser_opening.done():
                self.browser_opening.cancel()
            await self.stop()
            return self.status()
        if method == "agent.approve":
            if not self.agent or type(params.get("allow")) is not bool:
                raise ValueError("A pending action and explicit decision are required.")
            self.agent.approve(params["id"], params["allow"])
            return self.status()
        if method == "agent.pause":
            if not self.busy:
                raise RuntimeError("No task is running.")
            self.agent.pause()
            return self.status()
        try:
            await asyncio.wait_for(self._lock.acquire(), timeout=5)
        except TimeoutError:
            raise RuntimeError("Another request is still running. Wait a moment and try again.") from None
        try:
            return await self._call(method, params)
        finally:
            self._lock.release()

    async def _call(self, method: str, params: dict):
        match method:
            case "system.update":
                return await check_release()
            case "objective.submit":
                return await self.submit_objective(params["objective"])
            case "system.doctor":
                from .cli import tui_entry

                return {**doctor(tui_entry()), "ipc_version": 1,
                        "database": self.db.db.execute("PRAGMA quick_check").fetchone()[0],
                        "provider_configured": bool(self.settings.reasoning.model)}
            case "scope.set":
                return self.change_scope(params)
            case "scope.full":
                self.idle()
                token = params.get("challenge")
                if token is None:
                    self.full_challenge = secrets.token_urlsafe(18)
                    return {"challenge": self.full_challenge, "scope": self.scope.model_dump(mode="json")}
                if not self.full_challenge or token != self.full_challenge or params.get("confirmation") != "FULL ACCESS":
                    raise PermissionError("Full Access confirmation is invalid.")
                return self.change_scope({"level": Level.FULL_ACCESS})
            case "scope.rule":
                self.idle()
                tool = params["tool"]
                if tool not in set(Kind) | {"browser", "desktop", "workspace", "terminal", "database", "attachments", "*"}:
                    raise ValueError("Select a registered tool or route.")
                if params.get("decision") == "clear":
                    self.rules.pop(tool, None)
                else:
                    self.rules[tool] = Decision(params["decision"])
                self.plan = None
                return self.status()
            case "scope.revoke":
                await self.pty.close()
                await self.stop()
                self.rules.clear()
                self.attachments.items.clear()
                self.disconnect_database()
                if self.browser:
                    await self.browser.close()
                    self.browser = None
                return self.change_scope({"level": Level.READ_ONLY, "workspace": None, "window": None,
                                          "monitor": None, "browser_url": None, "cloud_context": False})
            case "browser.open":
                return await self.open_browser(params["url"])
            case "browser.tabs" | "browser.use":
                self.idle()
                if not self.browser or not self.browser.profile:
                    raise LookupError("Open a browser with /browser <url>.")
                if not Permissions(self.scope, tuple(Rule(tool, decision) for tool, decision in self.rules.items())).granted("browser"):
                    raise PermissionError("Browser access is denied.")
                if method == "browser.tabs":
                    return self.browser.user_tabs()
                tab = params["tab"]
                if type(tab) is not int or tab < 1:
                    raise LookupError("Choose a tab from /browser tabs.")
                url = await self.browser.select_tab(tab)
                return self.change_scope({"browser_url": url, "mode": Mode.BROWSER, "cloud_context": False})
            case "browser.close":
                self.idle()
                if self.browser:
                    await self.browser.close()
                    self.browser = None
                return self.change_scope({"browser_url": None})
            case "desktop.windows":
                return windows()
            case "desktop.monitors":
                return monitors()
            case "workspace.list":
                if not self.scope.workspace:
                    raise PermissionError("Select a workspace first.")
                return Workspace(self.scope.workspace).list(params.get("path", "."))
            case "formats.list":
                return Registry().formats()
            case "attachments.list":
                return [item.metadata() for item in self.attachments.items.values()]
            case "attachments.add":
                self.idle()
                if not Permissions(self.scope, tuple(Rule(tool, decision) for tool, decision in self.rules.items())).granted("attachments"):
                    raise PermissionError("Attachment access is denied.")
                if "path" in params:
                    path = Path(params["path"]).expanduser()
                    raw = await asyncio.to_thread(read_attachment, path, self.scope.workspace)
                    name = path.name
                else:
                    binary = params.get("content", "")
                    if len(binary) > ((INPUT_LIMIT + 2) // 3) * 4:
                        raise ValueError("Attachment exceeds the input limit.")
                    raw = base64.b64decode(binary, validate=True)
                    name = params.get("name", "clipboard.png")
                value = await self.attachments.add(name, raw)
                self.revoke_cloud_context()
                return value
            case "attachments.remove":
                self.idle()
                item = self.attachments.get(params["id"])
                self.attachments.items.pop(item.id)
                self.plan = None
                return {"removed": item.id}
            case "attachments.preview":
                return self.attachments.inspect(params["id"])
            case "attachments.ocr":
                from .desktop import ocr

                if platform.system() != "Darwin":
                    raise PermissionError("Apple Vision OCR requires macOS.")
                item = self.attachments.get(params["id"])
                if not item.preview.image:
                    raise ValueError("Select an image for OCR.")
                return {"text": await asyncio.to_thread(ocr, item.preview.image)}
            case "attachments.compare":
                return await asyncio.to_thread(self.attachments.compare, params["first"], params["second"])
            case "attachments.convert":
                self.idle()
                if not self.scope.workspace or self.scope.level == Level.READ_ONLY:
                    raise PermissionError("Select a writable workspace for the converted file.")
                path = params["path"]
                formats = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG", ".webp": "WEBP"}
                target = formats.get(Path(path).suffix.lower())
                if not target or params.get("confirm") != path:
                    raise PermissionError("Confirm a new PNG, JPEG or WebP output path.")
                data = await asyncio.to_thread(self.attachments.convert, params["id"], target)
                workspace = Workspace(self.scope.workspace)
                workspace.write(path, data, None, limit=8 * 1024 * 1024)
                return {"path": path, "verified": workspace.read(path, limit=8 * 1024 * 1024) == data}
            case "database.adapters":
                return [asdict(adapter) for adapter in adapter_registry()]
            case "database.status":
                return self.database.info() if self.database else {"connected": False}
            case "database.connect":
                self.idle()
                reader = await asyncio.to_thread(open_sqlite, params["path"])
                self.disconnect_database()
                self.database = reader
                self.revoke_cloud_context()
                return self.database.info()
            case "database.playground":
                self.idle()
                self.disconnect_database()
                self.playground = await asyncio.to_thread(DatabasePlayground)
                self.database = self.playground.reader
                self.revoke_cloud_context()
                return {**self.database.info(), "environment": "temporary demo data"}
            case "database.disconnect":
                self.idle()
                self.disconnect_database()
                self.plan = None
                return {"connected": False}
            case "database.schema" | "database.query" | "database.explain":
                if not self.database:
                    raise PermissionError("Connect a SQLite file first.")
                policy = Permissions(self.scope, tuple(Rule(tool, decision) for tool, decision in self.rules.items()))
                if not policy.granted("database", Kind.DB_SCHEMA if method == "database.schema" else
                                      Kind.DB_EXPLAIN if method == "database.explain" else Kind.DB_QUERY):
                    raise PermissionError("Database access is denied.")
                if method == "database.schema":
                    return await asyncio.to_thread(self.database.schema)
                return await asyncio.to_thread(self.database.query, params["sql"],
                                               explain=method == "database.explain", limit=params.get("limit", 100))
            case "preview.open":
                if params.get("source") == "screen":
                    payload = await self._call("context.screen", {})
                    if not payload.get("png"):
                        raise PermissionError("Select an authorized capture source.")
                    await self.preview.show(name="Screen", png=payload["png"])
                else:
                    item = self.attachments.inspect(params["id"])
                    await self.preview.show(name=item["name"], png=item["png"], text=item["text"])
                return {"opened": True}
            case "context.get" | "context.screen":
                if self.busy and self.agent:
                    snap = self.agent.router.context.last_snapshot
                    if snap is None:
                        return {}
                else:
                    router = await self.router()
                    snap = await router.context.capture(image=method == "context.screen")
                payload = snap.model_dump(mode="json")
                if method == "context.screen":
                    if not snap.image:
                        raise PermissionError("Select an authorized capture source.")
                    payload["png"] = base64.b64encode(snap.image).decode()
                return payload
            case "tools.list":
                return (await self.router(start_browser=False)).available()
            case "agent.start" | "agent.plan":
                return await self.start(params["objective"], planning=method == "agent.plan")
            case "agent.execute":
                if not self.plan or self.plan[1] != self.scope or not self.agent or self.agent.state != State.IDLE:
                    raise PermissionError("Create and review a plan in the current scope first.")
                return await self.start(self.plan[0])
            case "agent.resume":
                return await self.resume(params.get("id"))
            case "dashboard.stats":
                return self.db.dashboard(params.get("period", "today"), self.selected)
            case "agent.cost":
                return {"reported_tokens": self.status()["tokens"], "cost": None,
                        "unreported_calls": self.agent.planner.unreported_calls if self.agent else 0}
            case "terminal.pty.open":
                self.idle()
                if not self.scope.workspace or self.scope.level == Level.READ_ONLY:
                    raise PermissionError("Select a writable workspace first.")
                if params.get("confirm") != "OPEN":
                    raise PermissionError("Confirm opening a manual shell with your OS user permissions.")
                await self.pty.open(self.scope.workspace, params.get("shell", "default"))
                return {"active": True}
            case "terminal.pty.write":
                self.pty.write(params["bytes"])
                return None
            case "terminal.pty.resize":
                self.pty.resize(int(params["columns"]), int(params["rows"]))
                return None
            case "terminal.pty.close":
                await self.pty.close()
                return {"active": False}
            case "terminal.status":
                if not self.agent:
                    return {"active": [], "output": "", "latest": {}}
                terminal = self.agent.router.terminal
                return {"active": list(terminal.active), "output": terminal.last_output, "latest": terminal.latest}
            case "settings.get":
                return self.settings.model_dump(mode="json")
            case "settings.set":
                visual = {"theme", "language", "animations", "reduced_motion", "startup_animation",
                          "pilot_core", "motion_speed", "terminal_fps", "dashboard_animation", "native_pointer"}
                if not set(params) <= visual:
                    self.idle()
                if set(params) - {"theme", "language", "max_actions", "max_duration", "max_retries",
                                  "max_tokens", "activity_logging", "screen_context", "emergency_modifiers",
                                  "animations", "reduced_motion", "startup_animation", "pilot_core",
                                  "motion_speed", "terminal_fps", "dashboard_animation", "native_pointer"}:
                    raise ValueError("Use the provider settings for model configuration.")
                updated = Settings.model_validate({**self.settings.model_dump(), **params})
                save_settings(updated)
                self.settings = updated
                return self.status()
            case "hardware.get":
                data = await asyncio.to_thread(hardware)
                return {**data, "tools": toolchains(), "runtime": resource_policy(self.settings.resource_profile, data)}
            case "routing.get":
                return {"policy": self.settings.routing_policy, "roles": self.settings.model_roles,
                        "resource_profile": self.settings.resource_profile,
                        "profiles": {name: model.model_dump(mode="json")
                                     for name, model in self.settings.provider_profiles.items()}}
            case "routing.set":
                self.idle()
                if set(params) - {"routing_policy", "resource_profile"}:
                    raise ValueError("Invalid routing preferences.")
                updated = Settings.model_validate({**self.settings.model_dump(), **params})
                save_settings(updated)
                self.settings = updated
                return await self._call("routing.get", {})
            case "provider.profile":
                self.idle()
                name = params["name"]
                if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", name):
                    raise ValueError("Use a lowercase profile name.")
                profiles = dict(self.settings.provider_profiles)
                roles = dict(self.settings.model_roles)
                if "config" in params:
                    config = ProviderConfig.model_validate({**params["config"], "vision_verified": False,
                                                           "credential_profile": name})
                    if params.get("secret"):
                        await asyncio.to_thread(set_credential, config, params["secret"])
                    profiles[name] = config
                elif params.get("remove"):
                    if params["remove"] != name:
                        raise PermissionError("Confirm the provider profile name.")
                    profiles.pop(name, None)
                    roles = {role: profile for role, profile in roles.items() if profile != name}
                elif "role" in params:
                    if name not in profiles or params["role"] not in {"general", "coding", "database", "vision", "verification"}:
                        raise ValueError("Select an existing profile and a supported role.")
                    roles[params["role"]] = name
                updated = Settings.model_validate({**self.settings.model_dump(),
                                                   "provider_profiles": profiles, "model_roles": roles})
                save_settings(updated)
                self.settings = updated
                return await self._call("routing.get", {})
            case "provider.set":
                self.idle()
                field = "vision" if params.get("vision") else "reasoning"
                config = ProviderConfig.model_validate({**params["config"], "vision_verified": False})
                if params.get("secret"):
                    await asyncio.to_thread(set_credential, config, params["secret"])
                changes = {field: config}
                if field == "reasoning" and not config.local and self.settings.routing_policy == "local-only":
                    changes["routing_policy"] = "manual"
                updated = self.settings.model_copy(update=changes)
                save_settings(updated)
                if config != getattr(self.settings, field):
                    self.revoke_cloud_context()
                self.settings = updated
                return self.status()
            case "local.status":
                return await self.ollama.status()
            case "local.install.plan":
                return self.ollama.plan()
            case "local.install":
                self.idle()
                await self.ollama.install(params["version"])
                return {"endpoint": MANAGED_ENDPOINT}
            case "local.start":
                self.idle()
                endpoint = params.get("endpoint", MANAGED_ENDPOINT)
                if endpoint not in {SYSTEM_ENDPOINT, MANAGED_ENDPOINT}:
                    raise ValueError("Choose the system or managed Ollama runtime.")
                await self.ollama.recover(endpoint, autostart=True)
                return {"endpoint": endpoint}
            case "local.catalog":
                return await library_tags(params["family"])
            case "local.models":
                config = await self.local_config(params["endpoint"])
                return [tag for tag in await Provider(config).models()
                        if not tag.casefold().endswith((":cloud", "-cloud"))]
            case "local.select" | "local.pull":
                self.idle()
                tag = params["model"]
                if tag.casefold().endswith((":cloud", "-cloud")):
                    raise PermissionError("Choose model weights installed on this computer.")
                if method == "local.pull" and params.get("confirm") != tag:
                    raise PermissionError("Confirm the exact model tag.")
                config = await self.local_config(params["endpoint"], tag)
                provider = Provider(config)
                if tag not in await provider.models():
                    if method == "local.select":
                        raise RuntimeError("Choose a model from the installed list.")
                    await pull(config, tag, self.emit)
                info = await provider.installed_model()
                if info.get("remote"):
                    raise PermissionError("Choose model weights installed on this computer.")
                if "completion" not in info["reported_capabilities"]:
                    raise RuntimeError("Choose a local model that supports chat completion.")
                previous = self.settings.reasoning
                if previous.provider == "ollama" and previous.base_url == config.base_url and previous.model == tag:
                    config = previous
                updated = self.settings.model_copy(update={"reasoning": config, "routing_policy": "local-only",
                                                          "computer_api": None})
                save_settings(updated)
                self.settings = updated
                self.plan = None
                return {"model": tag, "endpoint": config.base_url}
            case "provider.models":
                field = "vision" if params.get("vision") else "reasoning"
                config = getattr(self.settings, field)
                if not config:
                    raise ValueError("Configure a provider first.")
                await self.ensure_model_server(config)
                return await Provider(config).models()
            case "model.install.plan":
                return await registry_plan(params["model"])
            case "model.install" | "model.remove":
                self.idle()
                tag = params["model"]
                if tag != params.get("confirm"):
                    raise PermissionError("Confirm the exact model tag.")
                await self.ensure_model_server(self.settings.reasoning)
                if method == "model.install":
                    return await pull(self.settings.reasoning, tag, self.emit)
                return await remove(self.settings.reasoning, tag)
            case "provider.info":
                await self.ensure_model_server(self.settings.reasoning)
                return await Provider(self.settings.reasoning).installed_model()
            case "provider.benchmark":
                self.idle()
                runs = min(5, max(1, int(params.get("runs", 3))))
                provider = Provider(self.settings.reasoning)
                if not provider.config.local:
                    raise PermissionError("This baseline benchmark is for a configured local model.")
                await self.ensure_model_server(provider.config)
                samples = []
                for _ in range(runs):
                    started = time.monotonic()
                    result = await provider.probe()
                    samples.append({**result, "round_trip_seconds": round(time.monotonic() - started, 3)})
                return {"model": provider.config.model, "samples": samples, "ttft_seconds": None}
            case "provider.test":
                self.idle()
                field = "vision" if params.get("vision") else "reasoning"
                profile = params.get("profile")
                config = self.settings.provider_profiles.get(profile) if profile else getattr(self.settings, field)
                if not config:
                    raise ValueError("Configure a provider first.")
                image = None
                answer = "connected"
                if params.get("image"):
                    from PIL import Image

                    answer = secrets.choice(("red", "green", "blue", "yellow"))
                    buffer = io.BytesIO()
                    Image.new("RGB", (64, 64), answer).save(buffer, format="PNG")
                    image = buffer.getvalue()
                await self.ensure_model_server(config)
                result = await Provider(config, runtime={"ollama_context": 2048}).probe(image, answer)
                if image:
                    tested = config.model_copy(update={"vision_verified": result["vision"]})
                    changed = {"provider_profiles": {**self.settings.provider_profiles, profile: tested}} if profile else {field: tested}
                    updated = self.settings.model_copy(update=changed)
                    save_settings(updated)
                    self.settings = updated
                return result
            case "sessions.list":
                return self.db.list(params.get("query", ""))
            case "sessions.new":
                self.idle()
                self.selected = None
                self.agent = None
                self.plan = None
                self.skill_name = None
                self.attachments.items.clear()
                self.disconnect_database()
                self.full_challenge = None
                if self.scope.level == Level.FULL_ACCESS:
                    self.scope = self.scope.model_copy(update={"level": Level.AUTO_APPROVE})
                return self.status()
            case "custom.list":
                return [{"name": name, "description": value[0]} for name, value in catalog(self.scope.workspace).items()]
            case "custom.preview":
                name = params["name"]
                return {"name": name, "instructions": render(self.scope.workspace, name, params.get("args", ""))}
            case "custom.run":
                name = params["name"]
                rendered = render(self.scope.workspace, name, params.get("args", ""))
                if params.get("confirmed_text") != rendered:
                    raise PermissionError("Review the current custom command contents.")
                return await self.start(f"Carry out the reviewed /{name} command for the current scope.",
                                        custom=rendered)
            case "mcp.list":
                return [config.model_dump(mode="json") for config in McpStore().load().values()]
            case "mcp.add":
                self.idle()
                config = ServerConfig.model_validate(params["config"]).normalized().model_copy(update={"enabled": False})
                if params.get("confirm") != config.name:
                    return config.model_dump(mode="json")
                store = McpStore()
                items = store.load()
                if config.name in items:
                    raise ValueError("Remove the previous server configuration first.")
                items[config.name] = config
                store.save(items)
                return config.model_dump(mode="json")
            case "mcp.enable" | "mcp.disable" | "mcp.remove" | "mcp.tools" | "mcp.call":
                self.idle()
                store = McpStore()
                items = store.load()
                config = items.get(params.get("name", ""))
                if config is None:
                    raise LookupError("MCP server not found.")
                if method in {"mcp.tools", "mcp.call"}:
                    if method == "mcp.call" and (self.scope.level == Level.READ_ONLY or
                            params.get("confirm") != params.get("tool")):
                        raise PermissionError("Confirm the specific MCP tool call.")
                    async with McpClient(config) as client:
                        if method == "mcp.tools":
                            return await client.tools()
                        return await client.call(params["tool"], params["arguments"])
                if method in {"mcp.enable", "mcp.remove"} and params.get("confirm") != config.name:
                    raise PermissionError("Confirm the MCP server name.")
                if method == "mcp.remove":
                    del items[config.name]
                else:
                    items[config.name] = config.model_copy(update={"enabled": method == "mcp.enable"})
                store.save(items)
                return {"name": config.name, "operation": method}
            case "skills.list":
                query = params.get("query", "").casefold()
                return [item.info() for item in SkillCatalog(self.scope.workspace).list().values()
                        if query in (item.name + " " + item.description).casefold()]
            case "skills.info" | "skills.select":
                name = params["name"]
                item = SkillCatalog(self.scope.workspace).list().get(name)
                if not item:
                    raise LookupError("Skill not found.")
                if method == "skills.select":
                    self.idle()
                    self.skill_name = name
                return item.info()
            case "skills.install":
                self.idle()
                return SkillCatalog(self.scope.workspace).install(Path(params["path"]), params.get("confirm"))
            case "sessions.compact":
                self.idle()
                ident = params.get("id") or self.selected or ""
                self.db.get(ident)
                events = self.db.events(ident, 250)
                results = [event for event in events if event["kind"] == "action.result"]
                compact = {
                    "verified": [{"action": event.get("action"), "target": event.get("target"),
                                  "evidence": event.get("evidence")}
                                 for event in results if event.get("verified")][-30:],
                    "errors": [event.get("detail", "")[:300] for event in results
                               if not event.get("verified")][-8:],
                }
                self.db.event(ident, "context.compact", compact)
                return compact
            case "sessions.recap" | "sessions.export":
                ident = params.get("id") or self.selected or ""
                return {"session": self.db.get(ident), "events": self.db.events(ident)}
            case "sessions.rename":
                self.idle()
                ident = params.get("id") or self.selected or ""
                self.db.rename(ident, safe_text(params["title"], 120))
                return self.db.get(ident)
            case "sessions.fork":
                self.idle()
                model = self.settings.reasoning
                self.selected = self.db.fork(params.get("id") or self.selected or "", self.scope,
                                             model.provider, model.model)
                return {"id": self.selected}
            case "sessions.delete":
                self.idle()
                ident = params.get("id") or self.selected or ""
                if params.get("confirm") != ident or not ident:
                    raise PermissionError("Confirm the session ID before deletion.")
                self.db.delete(ident)
                if self.selected == ident:
                    self.selected = None
                    self.agent = None
                return {"deleted": ident}
            case "sessions.undo" | "sessions.redo":
                self.idle()
                ident = params.get("id") or self.selected or ""
                stored = self.db.get(ident)
                scope = Scope.model_validate_json(stored["scope"])
                if not self.scope.workspace or self.scope.workspace != scope.workspace or self.scope.level == Level.READ_ONLY:
                    raise PermissionError("Authorize write access to the recorded workspace.")
                undone = method == "sessions.redo"
                row = self.db.revision(ident, undone)
                before, after = (row["before"], row["after"]) if undone else (row["after"], row["before"])
                if params.get("confirm") != row["seq"]:
                    return {"checkpoint": row["seq"], "path": row["path"], "diff": file_diff(row["path"], before, after)}
                workspace = Workspace(self.scope.workspace)
                workspace.write(row["path"], after, before)
                self.db.mark_revision(row["seq"], not undone)
                return {"path": row["path"], "verified": workspace.current(row["path"]) == after}
            case _:
                raise LookupError("Unknown method.")
