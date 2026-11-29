import asyncio
import sys
from urllib.parse import urlsplit

from .agent import Agent
from .browser import origin
from .config import ProviderConfig, save_settings
from .context import ContextEngine
from .destinations import (
    DestinationResolver,
    explicit_url,
    public_search,
    same_destination,
    verified_login_origin,
)
from .hardware import hardware, resource_policy
from .intent_resolution import IntentResolutionEngine, Surface
from .model_center import ModelCenter
from .models import Action, ContextSnapshot, Decision, Expectation, Kind, Mode, Result, Scope, State
from .permissions import Permissions
from .planner import Planner
from .privacy import safe_text
from .providers import Provider, provider_error, set_credential
from .recovery import selected
from .router import BROWSER, DESKTOP, Router
from .screen import KEY_CODES, Screen, main_monitor
from .service import Service
from .terminal import Terminal
from .verification import check

CORE = {Kind.WAIT, Kind.FINISH, Kind.FAIL}
BROWSER_ACTIONS = (BROWSER | CORE) - {Kind.HOTKEY, Kind.SWITCH_TAB}
SCREEN_ACTIONS = (DESKTOP | CORE) - {Kind.INSPECT_BROWSER, Kind.HOTKEY}
FRONTEND_METHODS = {
    "system.hello", "system.doctor", "system.update", "agent.status", "agent.stop", "agent.approve",
    "objective.submit", "computer.model.set", "computer.preferences",
    "computer.context", "computer.resume", "computer.trace", "computer.recheck", "sessions.list", "sessions.recap",
    "model.inventory", "model.inspect", "model.recommend", "model.benchmark", "model.vision", "model.verifier",
    "hardware.get", "routing.get", "routing.set", "model.install", "model.remove",
    "local.status", "local.start", "local.install.plan", "local.install", "local.catalog",
    "local.models", "local.select", "local.pull", "model.install.plan", "provider.test",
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


class ComputerService(Service):
    def __init__(self, emit, **kwargs):
        def report(method: str, data: dict) -> None:
            if method == "agent.context":
                data = {key: data[key] for key in ("session", "url", "title", "application")}
            elif method == "agent.action":
                data = {key: data[key] for key in ("session", "kind", "route", "reason")}
            elif method == "agent.confirmation":
                action = data["action"]
                data = {"id": data["id"], "tool": data["tool"], "action": action["kind"]}
            elif method not in {"agent.state", "browser.state", "computer.pointer", "local.progress",
                                "model.download", "task.phase", "model.request", "agent.activity",
                                "agent.confirmation_closed"}:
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
        self.pending_login: str | None = None

    def status(self) -> dict:
        actual = self.selected_provider.config if self.selected_provider else self.settings.reasoning
        return {**super().status(), "provider": actual.provider, "model": actual.model,
                "initializing": self.initializing is not None, "model_busy": self.model_operation is not None,
                "surface": self.settings.computer_surface, "web_search": self.settings.web_search,
                "verification": self.settings.verification, "verbose": self.settings.verbose}

    async def stop(self) -> None:
        if self.initializing and self.initializing is not asyncio.current_task():
            self.initializing.cancel()
            await asyncio.gather(self.initializing, return_exceptions=True)
        if self.model_operation and self.model_operation is not asyncio.current_task():
            self.model_operation.cancel()
            await asyncio.gather(self.model_operation, return_exceptions=True)
        await super().stop()

    async def call(self, method: str, params: dict):
        if method not in FRONTEND_METHODS:
            raise LookupError("This command is unavailable in openpilot.")
        return await super().call(method, params)

    async def _call(self, method: str, params: dict):
        if method == "objective.submit":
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
        if method == "computer.resume":
            return await self.resume_control(params.get("id") or self.selected)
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
            if set(params) - {"computer_surface", "web_search", "bookmarks", "verification", "verbose"}:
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
        if not isinstance(objective, str) or not objective.strip() or len(objective) > 12000:
            raise RuntimeError("Enter a task of at most 12,000 characters.")
        if surface not in ("auto", "browser", "screen"):
            raise RuntimeError("Choose Auto, Browser or Screen for the task.")
        current = await self.browser.select_current_page() if self.browser and self.browser.connected else None
        if self.pending_login and current and origin(current) == origin(self.pending_login):
            current = None
        active = "browser" if current else ("screen" if self.scope.mode == Mode.DESKTOP else None)
        self.emit("task.phase", {"phase": "understanding"})
        task = await IntentResolutionEngine(None, self.prepare_route).resolve(objective, surface, current=current,
                                                                               active_surface=active)
        intent = task.intent
        if intent.operation == "resume":
            return await self.resume_control(self.selected, current=current)
        self.emit("task.phase", {"phase": "resolving", "surface": intent.surface})
        if intent.surface == "screen":
            await self.prepare_route()
            return self.screen_task(task.objective)
        search = public_search if self.settings.web_search else None
        resolver = DestinationResolver(self.settings.bookmarks, search)
        destination = await resolver.resolve(
            intent.destination, recent=tuple(self.recent_pages.items()), login=intent.operation == "login",
        ) if intent.destination else None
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
        if intent.operation == "open":
            if not destination:
                return {**await self.open_browser(None), "handled": "browser"}
            return {**self.change_scope({"browser_url": current, "mode": Mode.BROWSER}),
                    "handled": "browser", "browser_warning": None}
        if not current:
            raise LookupError("Name a website to open, or send the task from an openpilot. browser page.")
        if intent.operation == "login":
            self.emit("task.phase", {"phase": "login", "surface": "browser"})
            login = await self.browser.open_login(lambda url: verified_login_origin(url, destination or current))
            self.pending_login = login
            handoff = "Completa l’accesso nella finestra Chromium." if self.settings.language == "it" else (
                "Complete sign-in in Chromium."
            )
            return {**self.change_scope({"browser_url": login, "mode": Mode.BROWSER}),
                    "handled": "browser", "browser_warning": None, "browser_message": handoff, "handoff": True}
        scope = Scope(mode=Mode.BROWSER, browser_url=current)
        await self.prepare_route()
        return self.launch_control(task.objective, scope, browser=self.browser)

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
        scope = Scope(mode=Mode.DESKTOP, monitor=monitor, preview=True)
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
            session_scope = Scope(mode=Mode.BROWSER, browser_url=current)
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
                if desktop:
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
