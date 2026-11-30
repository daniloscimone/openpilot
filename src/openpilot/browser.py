import asyncio
import re
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

from .models import Action, AuthenticationRequired, Element, Kind, Result
from .permissions import SENSITIVE_WORDS
from .privacy import safe_text
from .recovery import RecoveryError

# Only user-visible content. Never read markup, storage, scripts, password values or hidden inputs.
VISIBLE_CONTROLS = """(nodes, [focused, key]) => {
  const registry = globalThis[Symbol.for(key)] ??= {ids: new WeakMap(), next: 0};
  const controls = nodes.flatMap((node) => {
  const rect = node.getBoundingClientRect();
  if (!rect.width || !rect.height || !node.checkVisibility({visibilityProperty:true,
      opacityProperty:true}) || node.closest('[aria-hidden=true], [hidden], [inert]')) return [];
  const tag = node.tagName.toLowerCase();
  const type = (node.getAttribute('type') || '').toLowerCase();
  const autocomplete = (node.getAttribute('autocomplete') || '').toLowerCase();
  if (['password','hidden','file'].includes(type) ||
      /password|one-time-code|cc-|webauthn/.test(autocomplete)) return [];
  const labelled = (node.getAttribute('aria-labelledby') || '').split(/\\s+/)
    .map(id => document.getElementById(id))
    .filter(el => el && el.checkVisibility({visibilityProperty:true}))
    .map(el => el.innerText).join(' ');
  const label = [...(node.labels || [])].filter(el => el.checkVisibility({visibilityProperty:true}))
    .map(el => el.innerText).join(' ');
  const role = node.getAttribute('role') || ({button:'button',a:'link',select:'combobox',
    textarea:'textbox',img:'img'}[tag] || ({radio:'radio',checkbox:'checkbox',submit:'button',
    button:'button',number:'spinbutton',range:'slider'}[type] || (tag === 'input' ? 'textbox' :
    node.draggable ? 'draggable' : 'generic')));
  const name = node.getAttribute('aria-label') || labelled || label || node.getAttribute('alt') ||
    node.innerText || node.getAttribute('placeholder') || '';
  const visibleText = tag === 'select' ? [...node.options].filter(o => !o.hidden)
    .map(o => o.label).join(' | ') : (node.innerText || '');
  const checked = ['radio','checkbox'].includes(type) ? node.checked :
    (node.hasAttribute('aria-checked') ? node.getAttribute('aria-checked') === 'true' : null);
  const left = Math.max(0, rect.left), right = Math.min(innerWidth, rect.right);
  const top = Math.max(0, rect.top), bottom = Math.min(innerHeight, rect.bottom);
  const bounds = right > left && bottom > top ? [left / innerWidth, top / innerHeight,
    (right - left) / innerWidth, (bottom - top) / innerHeight] : null;
  if (focused && (!name.trim() || (node.disabled || node.getAttribute('aria-disabled') === 'true'))) return [];
  const priority = Number(Boolean(bounds)) * 2 +
    Number(Boolean(node.closest('main, [role=main], article, form, dialog, [role=dialog]'))) * 3 -
    Number(Boolean(node.closest('aside, nav, [role=navigation], header, footer'))) * 2;
  if (!registry.ids.has(node)) registry.ids.set(node, String(++registry.next));
  return [{id: registry.ids.get(node), role, bounds, priority, name:name.trim().slice(0,240), text:visibleText.trim().slice(0,500),
     value: tag === 'select' ? (node.selectedOptions[0]?.label ?? null) :
      'value' in node ? String(node.value).slice(0,1000) : null, checked,
    risk: tag === 'button' && node.type === 'submit' || ['submit','image','reset'].includes(type)}];
  });
  if (focused) controls.sort((a, b) => b.priority - a.priority);
  return controls.slice(0, focused ? 32 : 120);
}"""

FOCUSED_TEXT = """() => {
  const regions = [...document.querySelectorAll('dialog[open], [role=dialog], main, [role=main], article')]
    .filter(node => node.checkVisibility({visibilityProperty:true, opacityProperty:true}) && node.innerText.trim());
  const root = regions.find(node => node.matches('dialog[open], [role=dialog]')) ??
    regions.find(node => node.matches('main, [role=main]')) ?? regions[0] ?? document.body;
  const range = document.createRange();
  const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const lines = [];
  let length = 0;
  for (let node = walk.nextNode(); node && length < 3400; node = walk.nextNode()) {
    const text = node.textContent.replace(/\\s+/g, ' ').trim();
    if (!text || node.parentElement.closest('script, style, [hidden], [aria-hidden=true], [inert], [role=timer]') ||
        !node.parentElement.checkVisibility({visibilityProperty:true, opacityProperty:true})) continue;
    range.selectNodeContents(node);
    if (![...range.getClientRects()].some(rect =>
        rect.width && rect.height && rect.bottom > 0 && rect.top < innerHeight &&
        rect.right > 0 && rect.left < innerWidth)) continue;
    lines.push(text);
    length += text.length + 1;
  }
  return lines.join('\\n').slice(0, 3400);
}"""

SELECTOR = (
    "button, a[href], input, select, textarea, [contenteditable=true], [draggable=true],"
    "img, canvas, [data-openpilot-drop-zone],"
    "[role=button], [role=checkbox], [role=radio], [role=combobox],"
    "[role=textbox], [role=option], [role=menuitem], [role=tab]"
)
SIGN_IN = re.compile(r"^(?:log\s*in|sign\s*in|accedi|accesso|anmelden)$", re.I)
LOGIN_FIELDS = 'input[type=password], input[type=email], input[autocomplete=username]'
LOGIN_TITLE = re.compile(r"\b(?:log\s*in|sign\s*in|accedi|accesso|anmelden)\b", re.I)
AUTH_HOSTS = {"accounts.google.com", "login.microsoftonline.com", "login.live.com", "appleid.apple.com"}
AUTH_PATH = re.compile(r"(?:^|/)(?:oauth2?|authorize|captcha|challenge|mfa|passkey)(?:/|$)", re.I)
AUTH_CONTROLS = (
    'input[type=password], input[autocomplete*=password], input[autocomplete~=one-time-code], '
    'input[autocomplete~=webauthn], iframe[src*="/recaptcha/api2/anchor"], '
    'iframe[src*="challenges.cloudflare.com"], iframe[src*="hcaptcha.com"]'
)

POINTER = """([x, y]) => {
    let marker = document.querySelector('[data-openpilot-pointer]');
    if (!marker) {
        marker = document.createElement('div');
        marker.setAttribute('data-openpilot-pointer', '');
        marker.setAttribute('aria-hidden', 'true');
        marker.style.cssText = 'position:fixed!important;pointer-events:none!important;' +
            'z-index:2147483647!important;width:19px!important;height:19px!important;' +
            'border:2px solid #7affc9!important;border-radius:50%!important;' +
            'box-shadow:0 0 0 2px #182321, 0 0 12px #7affc988!important;' +
            'background:#7affc942!important;transform:translate(-50%,-50%)!important;';
        document.documentElement.append(marker);
    }
    marker.style.setProperty('left', x + 'px', 'important');
    marker.style.setProperty('top', y + 'px', 'important');
}"""


def origin(url: str) -> tuple[str, str | None, int]:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password:
        raise PermissionError("Select an HTTP(S) origin without embedded credentials.")
    return parts.scheme, parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)


class Browser:
    def __init__(self, url: str | None, *, headless: bool = False, profile: Path | None = None):
        self.url = url
        self.allowed = origin(url) if url else None
        self.headless = headless
        self.profile = profile
        self.controlled = profile is None
        self.driver = self.browser = self.context = self.page = None
        self.frames = {}
        self.frame_ids = {}
        self.observation_key = f"openpilot.{uuid4().hex}"
        self.offered_tabs = {}
        self.elements: tuple[Element, ...] = ()
        self.allow_mutation = False
        self.pointer: Callable[[float, float], None] | None = None
        self.login_route: Callable[[str], bool] | None = None

    def in_scope(self, url: str) -> bool:
        try:
            return origin(url) == self.allowed
        except (ValueError, PermissionError):
            return False

    async def start(self) -> None:
        from playwright.async_api import async_playwright

        self.driver = await async_playwright().start()
        try:
            launch = {"headless": self.headless, "args": ["--disable-extensions"], "timeout": 15000}
            context = {"accept_downloads": False, "service_workers": "block"}
            if self.profile:
                self.profile.mkdir(parents=True, exist_ok=True, mode=0o700)
                self.context = await self.driver.chromium.launch_persistent_context(self.profile, **launch, **context)
                self.browser = self.context.browser
            else:
                self.browser = await self.driver.chromium.launch(**launch)
                self.context = await self.browser.new_context(**context)
            self.context.set_default_timeout(4000)
            await self.context.route("**/*", self.route)
            await self.context.route_web_socket("**/*", lambda socket: socket.close())
            self.page = self.context.pages[0] if self.context.pages else await self.context.new_page()
            if self.profile is None and self.url:
                await self.page.goto(self.url, wait_until="domcontentloaded", timeout=15000)
        except BaseException:
            await self.close()
            raise

    async def route(self, route) -> None:
        from playwright._impl._errors import TargetClosedError
        from playwright.async_api import Error

        try:
            if self.login_route is not None and route.request.is_navigation_request():
                if route.request.method == "GET" and self.login_route(route.request.url):
                    await route.continue_()
                else:
                    await route.abort()
                return
            if not self.controlled:
                await route.continue_()
                return
            request = route.request
            if (
                not self.in_scope(request.url)
                or request.redirected_from is not None
                or (request.method not in {"GET", "HEAD"} and not self.allow_mutation)
            ):
                await route.abort()
                return
            # Playwright can follow redirects without invoking the route handler again.
            try:
                response = await route.fetch(max_redirects=0, timeout=7000)
            except TargetClosedError:
                return
            except Error:
                await route.abort()
                return
            try:
                if 300 <= response.status < 400 and "location" in response.headers:
                    await route.fulfill(status=403, body="Redirect requires a new authorized target.")
                else:
                    await route.fulfill(response=response)
            finally:
                await response.dispose()
        except TargetClosedError:
            return

    async def close(self) -> None:
        try:
            if self.profile and self.connected:
                from playwright._impl._errors import TargetClosedError

                with suppress(TargetClosedError, TimeoutError):
                    async with asyncio.timeout(3):
                        await self.context.close()
        finally:
            driver = self.driver
            self.page = self.context = self.browser = self.driver = None
            if driver:
                with suppress(TimeoutError):
                    async with asyncio.timeout(3):
                        await driver.stop()

    @property
    def connected(self) -> bool:
        return self.browser is not None and self.browser.is_connected()

    async def open_for_user(self, url: str | None) -> str | None:
        from playwright.async_api import Error

        self.allowed = origin(url) if url else None
        self.url = url
        self.offered_tabs.clear()
        if self.page is None or self.page.is_closed():
            self.page = await self.context.new_page()
        self.frames.clear()
        self.elements = ()
        try:
            if url:
                response = await self.page.goto(url, wait_until="domcontentloaded", timeout=20000)
                if response and response.status >= 400:
                    return f"The website returned HTTP {response.status}. Check the page in Chromium."
            else:
                await self.page.bring_to_front()
        except Error:
            self.page = None
            if not self.connected:
                return "The browser closed before it could open the page. Try again."
            return "The page did not load. The browser is open. Try again or open the site manually."
        return None

    async def open_login(self, allowed: Callable[[str], bool]) -> str:
        """Open an observed sign-in control, then leave authentication to the user."""
        from playwright.async_api import Error

        page = self.authorized_page()
        known_pages = set(self.context.pages)
        previous = page.url
        self.login_route = allowed
        try:
            async with asyncio.timeout(45):
                for attempt in range(2):
                    if attempt:
                        await page.reload(wait_until="domcontentloaded", timeout=12000)
                        if not allowed(page.url):
                            raise PermissionError("The sign-in page left the verified origin.")
                    button = page.get_by_role("button", name=SIGN_IN).filter(visible=True)
                    link = page.get_by_role("link", name=SIGN_IN).filter(visible=True)
                    if not await page.locator('input[type=password]').filter(visible=True).count():
                        if attempt and page.url != previous:
                            break
                        await button.or_(link).first.wait_for(state="visible", timeout=12000)
                        control = button.first if await button.count() else link.first
                        try:
                            await control.click(timeout=5000, no_wait_after=True)
                        except Error:
                            if page.url == previous and all(tab in known_pages for tab in self.context.pages):
                                continue
                    try:
                        async with asyncio.timeout(8 if attempt == 0 else 15):
                            while True:
                                candidates = [tab for tab in self.context.pages if tab not in known_pages] + [page]
                                for tab in candidates:
                                    if tab.is_closed() or not self.valid_web_url(tab.url) or not allowed(tab.url):
                                        continue
                                    navigated = tab.url != previous or tab != page
                                    selector = LOGIN_FIELDS if navigated else (
                                        'input[type=password], [role=dialog] input[type=email], dialog input[type=email]'
                                    )
                                    if navigated and LOGIN_TITLE.search(await tab.title()):
                                        selector += ', input[type=text]:not([readonly])'
                                    fields = await tab.locator(selector).filter(visible=True).count()
                                    if fields:
                                        self.page = tab
                                        await tab.bring_to_front()
                                        parts = urlsplit(tab.url)
                                        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
                                await asyncio.sleep(0.25)
                    except TimeoutError:
                        if page.url != previous or any(tab not in known_pages for tab in self.context.pages):
                            break
        except (Error, TimeoutError):
            pass
        finally:
            self.login_route = None
        raise LookupError("A visible sign-in page could not be verified. Check the open website.")

    def user_tabs(self) -> list[dict]:
        if not self.connected:
            raise LookupError("Open a browser with /browser <url>.")
        tabs = []
        self.offered_tabs.clear()
        for index, page in enumerate(self.context.pages, 1):
            if not self.valid_web_url(page.url):
                continue
            parts = urlsplit(page.url)
            url = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
            self.offered_tabs[index] = (page, url)
            tabs.append({"id": index, "url": url,
                         "selected": page == self.page and self.in_scope(page.url)})
        return tabs

    @staticmethod
    def valid_web_url(url: str) -> bool:
        try:
            origin(url)
        except (ValueError, PermissionError):
            return False
        return True

    async def select_tab(self, tab: int) -> str:
        selected = self.offered_tabs.get(tab)
        if selected is None:
            raise LookupError("Choose a tab from /browser tabs.")
        page, url = selected
        if page.is_closed() or not self.valid_web_url(page.url) or origin(page.url) != origin(url):
            raise LookupError("The tab changed. List the tabs again.")
        await page.bring_to_front()
        if page.is_closed() or not self.valid_web_url(page.url) or origin(page.url) != origin(url):
            raise LookupError("The tab changed. List the tabs again.")
        self.page = page
        self.allowed = origin(url)
        self.url = url
        self.frames.clear()
        self.elements = ()
        return url

    async def select_current_page(self, requested_url: str | None = None) -> str | None:
        from playwright.async_api import Error

        if not self.connected:
            return None
        if not requested_url:
            visible = []
            for page in tuple(self.context.pages):
                if self.valid_web_url(page.url):
                    with suppress(Error, TimeoutError):
                        async with asyncio.timeout(0.5):
                            if await page.evaluate("document.visibilityState") == "visible":
                                visible.append(page)
            if len(visible) == 1:
                self.page = visible[0]
        if self.page is None or self.page.is_closed():
            return None
        url = self.page.url
        if not self.valid_web_url(url):
            return None
        selected = origin(url)
        if requested_url and origin(requested_url) != selected:
            return None
        parts = urlsplit(url)
        self.url = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
        self.allowed = selected
        self.frames.clear()
        self.elements = ()
        return self.url

    def authorized_page(self):
        page = self.page
        if page is None or page.is_closed() or not self.connected:
            if self.pointer is not None:
                raise LookupError("The browser closed. Enter the site or task again to reopen it.")
            raise LookupError("The browser window was closed. Use /browser <url> or select an open tab.")
        if not self.in_scope(page.url):
            if self.pointer is not None:
                raise PermissionError("The page left the task’s site. Open the intended page and send the task again.")
            raise PermissionError("The site changed. Use /browser tabs and /browser use <id> to select it.")
        return page

    async def require_manual_authentication(self) -> None:
        if not self.connected or self.page is None or self.page.is_closed():
            return
        page = self.page
        parts = urlsplit(page.url)
        if parts.hostname in AUTH_HOSTS or AUTH_PATH.search(parts.path):
            raise AuthenticationRequired()
        for frame in (frame for frame in page.frames[:12] if self.in_scope(frame.url)):
            if await frame.locator(AUTH_CONTROLS).filter(visible=True).count():
                raise AuthenticationRequired()
            if await frame.locator(LOGIN_FIELDS).filter(visible=True).count() and LOGIN_TITLE.search(await page.title()):
                raise AuthenticationRequired()

    async def snapshot(self, *, focused: bool = False) -> dict:
        if focused:
            await self.require_manual_authentication()
        page = self.authorized_page()
        document = await page.evaluate("() => performance.timeOrigin")
        frames = [frame for frame in page.frames if self.in_scope(frame.url)]
        entries = []
        self.frames = dict(enumerate(frames[:12]))
        self.frame_ids = {frame: ident for frame, ident in self.frame_ids.items() if frame in frames}
        for frame in self.frames.values():
            if frame not in self.frame_ids:
                self.frame_ids[frame] = uuid4().hex
        text = []
        for index, frame in self.frames.items():
            if focused:
                text.append(safe_text(await frame.evaluate(FOCUSED_TEXT), 3400))
            else:
                text.append(safe_text(await frame.locator("body").inner_text(timeout=1500), 5000))
            frame_document = await frame.evaluate("() => performance.timeOrigin")
            for item in await frame.locator(SELECTOR).evaluate_all(
                VISIBLE_CONTROLS, [focused, self.observation_key],
            ):
                name = safe_text(item["name"], 240)
                entries.append(Element(
                    ref=f"e{len(entries)}", role=item["role"], name=name,
                    identity=f'{self.frame_ids[frame]}:{float(frame_document)}:{item["id"]}',
                    text=safe_text(item["text"], 500),
                    value=safe_text(item["value"], 1000) if item["value"] is not None else None,
                    checked=item["checked"], bounds=item.get("bounds") if index == 0 else None,
                    risk=item["risk"] or any(
                        word in name.lower() for word in SENSITIVE_WORDS
                    ), frame=index,
                ))
                if len(entries) == 150:
                    break
            if len(entries) == 150:
                break
        self.elements = tuple(entries)
        return {
            "title": safe_text(await page.title(), 240), "url": page.url,
            "document": f"{self.frame_ids.get(page.main_frame, '')}:{document}:{page.url}",
            "elements": self.elements, "text": "\n".join(text)[:12000],
        }

    async def screenshot(self) -> bytes:
        await self.require_manual_authentication()
        page = self.authorized_page()
        masks = [frame.locator(
            "input[type=password], input[autocomplete*=password], "
            "input[autocomplete=one-time-code], input[autocomplete^=cc-]"
        ) for frame in page.frames if self.in_scope(frame.url)]
        return await page.screenshot(type="png", scale="css", timeout=4000, mask=masks,
                                     style="[data-openpilot-pointer]{display:none!important}")

    def locator(self, ref: str):
        element = next((el for el in self.elements if el.ref == ref), None)
        if not element or not element.name:
            raise LookupError("Select a named element from the current snapshot.")
        frame = self.frames[element.frame]
        if not self.in_scope(frame.url):
            raise PermissionError("The target frame no longer matches the authorized origin.")
        if element.role == "draggable":
            locator = frame.locator("[draggable=true]").and_(frame.get_by_text(element.name, exact=True))
        elif element.role == "generic":
            locator = frame.locator("[data-openpilot-drop-zone]").and_(frame.get_by_text(element.name, exact=True))
        else:
            locator = frame.get_by_role(element.role, name=element.name, exact=True)
        return locator

    async def validate_locator(self, ref: str):
        locator = self.locator(ref)
        if await locator.count() != 1 or not await locator.is_visible():
            raise RecoveryError("element_unavailable", "The browser control is missing or has a repeated label.")
        element = next(item for item in self.elements if item.ref == ref)
        frame = self.frames[element.frame]
        identity = await locator.evaluate(
            "(node, key) => [performance.timeOrigin, globalThis[Symbol.for(key)]?.ids.get(node)]",
            self.observation_key,
        )
        if element.identity != f"{self.frame_ids[frame]}:{float(identity[0])}:{identity[1]}":
            raise RecoveryError("stale_observation", "The browser replaced the selected control.")
        return locator

    async def execute(self, action: Action, *, approved: bool) -> Result:
        target = action.target
        page = self.authorized_page()
        if action.kind == Kind.NAVIGATE:
            if not target or not target.url or not self.in_scope(target.url):
                raise PermissionError("Select a URL at the authorized origin.")
            # Navigate only to same-origin HTTP(S) URLs.
            response = await page.goto(target.url, wait_until="domcontentloaded")
            self.authorized_page()
            if response and not response.ok:
                raise RecoveryError("navigation_failed", f"The page returned HTTP {response.status}.")
        elif action.kind in {Kind.BACK, Kind.FORWARD, Kind.REFRESH}:
            previous = page.url
            navigate = {Kind.BACK: page.go_back, Kind.FORWARD: page.go_forward, Kind.REFRESH: page.reload}[action.kind]
            response = await navigate(wait_until="domcontentloaded")
            self.authorized_page()
            changed = action.kind == Kind.REFRESH or page.url != previous or response is not None
            return Result(ok=bool(changed and (not response or response.ok)), detail="Browser navigation.")
        elif action.kind == Kind.SWITCH_TAB:
            tabs = [tab for tab in self.context.pages if self.in_scope(tab.url)]
            if target is None or target.tab is None or target.tab >= len(tabs):
                raise LookupError("The authorized tab is unavailable.")
            self.page = tabs[target.tab]
            await self.page.bring_to_front()
        elif action.kind == Kind.SCROLL:
            await page.mouse.wheel(*action.delta)
        elif target and target.point is not None:
            if not approved and action.kind != Kind.MOVE_MOUSE:
                raise PermissionError("Confirm the coordinate action first.")
            await self._point_action(action)
        else:
            if not target or not target.element:
                raise ValueError("Select a browser element from the current snapshot.")
            chosen = next((element for element in self.elements if element.ref == target.element), None)
            if chosen and chosen.risk and not approved:
                raise PermissionError("The browser operation requires explicit approval.")
            locator = await self.validate_locator(target.element)
            if await locator.evaluate(
                "(el) => el.matches('input[type=password], input[type=file], "
                "input[autocomplete*=password], input[autocomplete=one-time-code], input[autocomplete^=cc-]')"
            ):
                raise PermissionError("Credential and file inputs require manual interaction.")
            self.allow_mutation = approved
            try:
                if self.pointer and action.kind in {
                    Kind.CLICK, Kind.DOUBLE_CLICK, Kind.RIGHT_CLICK, Kind.CHECK, Kind.UNCHECK,
                    Kind.DRAG, Kind.MOVE_MOUSE, Kind.SELECT, Kind.TYPE_TEXT,
                }:
                    await locator.scroll_into_view_if_needed()
                    box = await locator.bounding_box()
                    if box:
                        await self.mark_pointer(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                await self._interact(action, locator)
            finally:
                self.allow_mutation = False
        return Result(ok=True)

    async def _point_action(self, action: Action) -> None:
        page = self.page
        width, height = await page.evaluate("() => [innerWidth, innerHeight]")
        x = round(action.target.point[0] * (width - 1))
        y = round(action.target.point[1] * (height - 1))
        if action.kind == Kind.MOVE_MOUSE:
            await self.mark_pointer(x, y)
            await page.mouse.move(x, y)
            return
        if action.kind not in {Kind.CLICK, Kind.DOUBLE_CLICK, Kind.RIGHT_CLICK}:
            raise PermissionError("Use a visible, structured element for this browser action.")
        # Coordinate fallback never enables network mutations.
        clickable = await page.evaluate(
            """([x,y]) => { const el = document.elementFromPoint(x,y);
            return !!el && !el.closest('iframe, form, a, [contenteditable], input, textarea, select'); }""", [x, y],
        )
        if not clickable:
            raise PermissionError("Coordinate fallback requires a visible control outside form inputs and links.")
        await self.mark_pointer(x, y)
        await page.mouse.click(x, y, click_count=2 if action.kind == Kind.DOUBLE_CLICK else 1,
                               button="right" if action.kind == Kind.RIGHT_CLICK else "left")

    async def mark_pointer(self, x: float, y: float) -> None:
        if not self.pointer:
            return
        page = self.authorized_page()
        width, height = await page.evaluate("() => [innerWidth, innerHeight]")
        x, y = min(max(x, 0), width - 1), min(max(y, 0), height - 1)
        await page.evaluate(POINTER, [x, y])
        self.pointer(x / max(width - 1, 1), y / max(height - 1, 1))

    async def clear_pointer(self) -> None:
        from playwright.async_api import Error

        self.pointer = None
        if self.connected and self.page and not self.page.is_closed() and self.in_scope(self.page.url):
            with suppress(Error, TimeoutError):
                async with asyncio.timeout(1):
                    await self.page.evaluate("document.querySelector('[data-openpilot-pointer]')?.remove()")

    async def _interact(self, action: Action, locator) -> None:
        match action.kind:
            case Kind.CLICK:
                await locator.click()
            case Kind.DOUBLE_CLICK:
                await locator.dblclick()
            case Kind.RIGHT_CLICK:
                await locator.click(button="right")
            case Kind.MOVE_MOUSE:
                await locator.hover()
            case Kind.TYPE_TEXT:
                await locator.fill(action.text)
            case Kind.SELECT:
                await locator.select_option(label=action.text)
            case Kind.CHECK:
                await locator.check()
            case Kind.UNCHECK:
                await locator.uncheck()
            case Kind.PRESS_KEY | Kind.HOTKEY:
                if any(not key.replace("-", "").isalnum() for key in action.keys):
                    raise ValueError("Unsupported key.")
                await locator.press("+".join(action.keys))
            case Kind.DRAG:
                if not action.destination or not action.destination.element:
                    raise ValueError("Select a browser drop target.")
                dest = await self.validate_locator(action.destination.element)
                await locator.drag_to(dest)
                if self.pointer and (box := await dest.bounding_box()):
                    await self.mark_pointer(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            case _:
                raise ValueError("The selected action is unavailable in this browser.")
