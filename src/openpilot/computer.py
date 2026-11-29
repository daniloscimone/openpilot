import asyncio
import io
import secrets
from urllib.parse import urlsplit

from PIL import Image

from .agent import Agent
from .browser import origin
from .config import ProviderConfig, save_settings
from .context import ContextEngine
from .intent import browser_intent, task_site
from .models import Action, ContextSnapshot, Decision, Kind, Mode, Scope, State
from .permissions import Permissions
from .planner import Planner
from .privacy import safe_text
from .providers import Provider, provider_error, set_credential
from .router import BROWSER, DESKTOP, Router
from .screen import KEY_CODES, Screen, main_monitor
from .service import Service
from .terminal import Terminal

CORE = {Kind.WAIT, Kind.FINISH, Kind.FAIL}
BROWSER_ACTIONS = (BROWSER | CORE) - {Kind.HOTKEY, Kind.SWITCH_TAB}
SCREEN_ACTIONS = (DESKTOP | CORE) - {Kind.INSPECT_BROWSER, Kind.HOTKEY}
FRONTEND_METHODS = {
    "system.hello", "system.doctor", "system.update", "agent.status", "agent.stop",
    "objective.submit", "computer.model.set",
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
        return Decision.ALLOW if allowed and self.granted(action.kind, route) else Decision.DENY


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
        # The user submitted this task for the selected page. The browser adapter
        # still checks the current origin and visible control before each action.
        return await super().execute(action, route, approved=route == "browser")


class ComputerService(Service):
    def __init__(self, emit, **kwargs):
        def report(method: str, data: dict) -> None:
            if method == "agent.context":
                data = {key: data[key] for key in ("session", "url", "title", "application")}
            elif method == "agent.action":
                data = {key: data[key] for key in ("session", "kind", "route", "reason")}
            elif method not in {"agent.state", "browser.state", "computer.pointer", "local.progress",
                                "model.download"}:
                return
            emit(method, data)

        super().__init__(report, **kwargs)

    async def call(self, method: str, params: dict):
        if method not in FRONTEND_METHODS:
            raise LookupError("This command is unavailable in openpilot.")
        return await super().call(method, params)

    async def _call(self, method: str, params: dict):
        if method == "objective.submit":
            return await self.submit_control(params["objective"], params.get("surface", "browser"))
        if method == "computer.model.set":
            return await self.set_model(params)
        return await super()._call(method, params)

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
        return self.status()

    async def submit_control(self, objective: str, surface: str) -> dict:
        self.idle()
        if not isinstance(objective, str) or not objective.strip() or len(objective) > 12000:
            raise RuntimeError("Enter a task of at most 12,000 characters.")
        if surface not in ("browser", "screen"):
            raise RuntimeError("Choose Browser or Screen for the task.")
        if surface == "screen":
            monitor, display = main_monitor()
            scope = Scope(mode=Mode.DESKTOP, monitor=monitor, preview=True)
            return self.launch_control(objective, scope, desktop=Screen(monitor, display, self.pointer("screen")))

        intent = browser_intent(objective)
        directed = None
        if intent is None or (intent.url is None and intent.follow_on):
            directed = task_site(intent.follow_on if intent else objective)
            intent = directed or intent
        if directed and self.browser and self.browser.connected and urlsplit(directed.url).path in {"", "/"}:
            current = await self.browser.select_current_page()
            if current and matching_site(current, directed.url):
                scope = Scope(mode=Mode.BROWSER, browser_url=current)
                return self.launch_control(directed.follow_on, scope, browser=self.browser)
        if intent is not None or not self.browser or not self.browser.connected:
            opened = await self.open_browser(intent.url if intent else None)
            if opened["browser_warning"] or (intent and not intent.follow_on):
                return {**opened, "handled": "browser"}
        url = await self.browser.select_current_page(intent.url if intent else None)
        if not url:
            if self.settings.language == "it":
                raise LookupError("Apri la pagina nel browser di openpilot. o scrivi il suo URL nella richiesta.")
            raise LookupError("Open the page in the openpilot. browser or include its URL in your request.")
        scope = Scope(mode=Mode.BROWSER, browser_url=url)
        return self.launch_control(intent.follow_on if intent else objective, scope, browser=self.browser)

    def pointer(self, surface: str):
        def moved(x: float, y: float) -> None:
            self.emit("computer.pointer", {"surface": surface, "x": x, "y": y})

        return moved

    def launch_control(self, objective: str, scope: Scope, *, browser=None, desktop=None) -> dict:
        config = self.settings.reasoning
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
        if config.provider == "ollama" and config.timeout == ProviderConfig.model_fields["timeout"].default:
            config = config.model_copy(update={"timeout": 120})
        provider = Provider(config, runtime={"ollama_think": False})
        planner = Planner(provider, computer_only=True)
        saved = self.db.create(safe_text(objective, 12000), scope, config.provider, config.model)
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
                    if desktop and not vision:
                        answer = secrets.choice(("red", "green", "blue", "yellow"))
                        with io.BytesIO() as buffer:
                            Image.new("RGB", (64, 64), answer).save(buffer, format="PNG")
                            probe = await provider.probe(buffer.getvalue(), answer)
                        if not probe["vision"]:
                            raise RuntimeError("Choose a model that can read screenshots for screen control.")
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


def matching_site(current: str, requested: str) -> bool:
    actual = origin(current)
    target = origin(requested)
    netacad = {("https", "www.netacad.com", 443), ("https", "netacad.com", 443)}
    return actual == target or (actual in netacad and target in netacad)
