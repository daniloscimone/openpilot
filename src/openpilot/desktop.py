import asyncio
import os
import platform
from collections.abc import Callable

from .models import Action, AuthenticationRequired, Element, Kind, Result
from .permissions import SENSITIVE_WORDS
from .privacy import safe_text


def mac_permissions() -> dict:
    if platform.system() != "Darwin":
        return {"supported": False, "screen": False, "accessibility": False}
    try:
        import Quartz
        from ApplicationServices import AXIsProcessTrusted
    except ImportError:
        return {"supported": False, "screen": False, "accessibility": False}
    return {
        "supported": True, "screen": bool(Quartz.CGPreflightScreenCaptureAccess()),
        "accessibility": bool(AXIsProcessTrusted()),
    }


def windows() -> list[dict]:
    if not mac_permissions()["supported"]:
        return []
    import Quartz

    raw = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
        Quartz.kCGNullWindowID,
    ) or []
    return [
        {"id": int(item["kCGWindowNumber"]), "pid": int(item["kCGWindowOwnerPID"]),
         "app": safe_text(item.get("kCGWindowOwnerName", ""), 160),
         "title": safe_text(item.get("kCGWindowName", ""), 240),
         "bounds": dict(item["kCGWindowBounds"])}
        for item in raw if item.get("kCGWindowLayer") == 0 and item.get("kCGWindowOwnerPID") not in {os.getpid(), os.getppid()}
        and item["kCGWindowBounds"]["Width"] > 70 and item["kCGWindowBounds"]["Height"] > 50
    ]


def monitors() -> list[dict]:
    if not mac_permissions()["supported"]:
        return []
    import Quartz

    error, displays, count = Quartz.CGGetActiveDisplayList(32, None, None)
    if error:
        return []
    result = []
    for index, display in enumerate(displays[:count]):
        rect = Quartz.CGDisplayBounds(display)
        result.append({
            "id": index, "display": int(display), "width": int(rect.size.width),
            "height": int(rect.size.height), "x": int(rect.origin.x), "y": int(rect.origin.y),
            "physical_width": int(Quartz.CGDisplayPixelsWide(display)),
            "physical_height": int(Quartz.CGDisplayPixelsHigh(display)),
        })
    return result


def cursor() -> tuple[int, int]:
    import Quartz

    pos = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    return int(pos.x), int(pos.y)


def ocr(image: bytes) -> str:
    try:
        import Vision
        from Foundation import NSData

        request = Vision.VNRecognizeTextRequest.alloc().init()
        request.setRecognitionLanguages_(["it-IT", "en-US"])
        data = NSData.dataWithBytes_length_(image, len(image))
        handler = Vision.VNImageRequestHandler.alloc().initWithData_options_(data, {})
        ok, _ = handler.performRequests_error_([request], None)
        if ok:
            return safe_text("\n".join(
                str(candidates[0].string()) for item in request.results() or []
                if (candidates := item.topCandidates_(1))
            ), 8000)
    except (ImportError, AttributeError, ValueError):
        pass
    return ""


class Desktop:
    def __init__(self, window: int | None, monitor: int | None, *, full_access: bool = False,
                 pointer: Callable[[float, float], None] | None = None, speed: float = 1):
        self.window = window
        self.monitor = monitor
        self.can_control = window is not None or (full_access and monitor is not None)
        self.identity: tuple[int, str] | None = None
        self.display: int | None = None
        self.bounds: dict | None = None
        self.ax_elements: dict = {}
        self.pointer = pointer
        self.speed = speed

    def target(self) -> dict:
        item = next((item for item in windows() if item["id"] == self.window), None)
        if self.window is None or item is None:
            raise PermissionError("The selected window is unavailable.")
        identity = (item["pid"], item["app"])
        if self.identity is not None and self.identity != identity:
            raise PermissionError("The selected window changed owner.")
        self.identity = identity
        return item

    def display_target(self) -> dict:
        target = next((item for item in monitors() if item["id"] == self.monitor), None)
        if target is None or (self.display is not None and self.display != target["display"]):
            raise PermissionError("The selected monitor is unavailable. Select it again.")
        return target

    @staticmethod
    def display_bounds(target: dict) -> dict:
        return dict(zip(("X", "Y", "Width", "Height"),
                        (target[key] for key in ("x", "y", "width", "height")), strict=True))

    def active(self, point: tuple[int, int] | None = None) -> dict:
        if self.window is None and self.can_control:
            bounds = self.display_bounds(self.display_target())
            if bounds != self.bounds:
                raise PermissionError("Monitor geometry changed. Observe it again.")
            if point is not None:
                x, y = point
                if not (bounds["X"] <= x < bounds["X"] + bounds["Width"] and
                        bounds["Y"] <= y < bounds["Y"] + bounds["Height"]):
                    raise PermissionError("The point is outside the authorized monitor.")
            return {"bounds": bounds}
        from AppKit import NSWorkspace

        target = self.target()
        active = NSWorkspace.sharedWorkspace().frontmostApplication()
        front = next((item for item in windows() if item["pid"] == target["pid"]), None)
        if not active or active.processIdentifier() != target["pid"] or not front or front["id"] != target["id"]:
            raise PermissionError("Focus left the authorized window.")
        if self.bounds is not None and target["bounds"] != self.bounds:
            raise PermissionError("Window geometry changed. Observe it again.")
        if point is not None:
            x, y = point
            for item in windows():
                bounds = item["bounds"]
                if bounds["X"] <= x < bounds["X"] + bounds["Width"] and bounds["Y"] <= y < bounds["Y"] + bounds["Height"]:
                    if item["id"] != self.window:
                        raise PermissionError("The pointer target is covered by another window.")
                    return target
            raise PermissionError("The point is outside the authorized window.")
        return target

    async def snapshot(self) -> dict:
        import Quartz as q
        from AppKit import NSBitmapImageFileTypePNG, NSBitmapImageRep

        if not mac_permissions()["screen"]:
            raise PermissionError("Grant Screen Recording permission to the launcher in macOS Settings.")
        item = {}
        accessibility = ()
        if self.window is not None:
            item = self.target()
            self.active()
            self.bounds = item["bounds"]
            if mac_permissions()["accessibility"]:
                accessibility = self.accessibility(item)
            capture = q.CGWindowListCreateImage(q.CGRectNull, q.kCGWindowListOptionIncludingWindow,
                                               self.window, q.kCGWindowImageBoundsIgnoreFraming)
        else:
            target = self.display_target()
            self.display = target["display"]
            self.bounds = self.display_bounds(target)
            capture = q.CGDisplayCreateImage(self.display)
        if capture is None:
            raise RuntimeError("macOS could not capture the selected source in memory.")
        bitmap = NSBitmapImageRep.alloc().initWithCGImage_(capture)
        image = bytes(bitmap.representationUsingType_properties_(NSBitmapImageFileTypePNG, {}))
        return {
            "window": self.window, "title": item.get("title", ""), "application": item.get("app", ""),
            "cursor": cursor(), "image": image, "text": await asyncio.to_thread(ocr, image),
            "elements": accessibility,
            "window_bounds": tuple(int(self.bounds[key]) for key in
                                   ("X", "Y", "Width", "Height")) if self.can_control else None,
        }

    @staticmethod
    def ax_value(node, attribute):
        import ApplicationServices as ax

        status, value = ax.AXUIElementCopyAttributeValue(node, attribute, None)
        return value if status == 0 else None

    def accessibility(self, item: dict) -> tuple[Element, ...]:
        import ApplicationServices as ax

        self.ax_elements = {}
        app = ax.AXUIElementCreateApplication(item["pid"])
        if item.get("title"):
            candidates = [window for window in self.ax_value(app, "AXWindows") or ()
                          if safe_text(self.ax_value(window, "AXTitle") or "", 240) == item["title"]]
            if len(candidates) != 1:
                return ()
            root = candidates[0]
        else:
            return ()
        mapping = {"AXButton": "button", "AXCheckBox": "checkbox", "AXRadioButton": "radio",
                   "AXTextField": "textbox", "AXTextArea": "textbox", "AXMenuItem": "menuitem",
                   "AXStaticText": "text", "AXPopUpButton": "combobox"}
        pending = [root]
        found = []
        for _ in range(130):
            if not pending:
                break
            node = pending.pop()
            role = self.ax_value(node, "AXRole")
            subrole = self.ax_value(node, "AXSubrole")
            if role == "AXSecureTextField" or subrole == "AXSecureTextField":
                raise AuthenticationRequired("A secure text field is visible in the selected window.")
            if role in mapping:
                name = self.ax_value(node, "AXTitle") or self.ax_value(node, "AXDescription")
                # Read static text only. Editable fields may hold private data.
                if not name and role == "AXStaticText":
                    name = self.ax_value(node, "AXValue")
                if isinstance(name, str) and name.strip():
                    ref = f"e{len(found)}"
                    self.ax_elements[ref] = node
                    sensitive = any(word in name.casefold() for word in SENSITIVE_WORDS)
                    found.append(Element(ref=ref, role=mapping[role], name=safe_text(name, 240), risk=sensitive))
            children = self.ax_value(node, "AXChildren") or ()
            pending.extend(reversed(children[:40]))
        return tuple(found)

    def point(self, normalized: tuple[float, float]) -> tuple[int, int]:
        bounds = self.active()["bounds"]
        return (
            int(bounds["X"] + normalized[0] * (bounds["Width"] - 1)),
            int(bounds["Y"] + normalized[1] * (bounds["Height"] - 1)),
        )

    async def execute(self, action: Action) -> Result:
        if not mac_permissions()["accessibility"]:
            raise PermissionError("Grant Accessibility permission to the launcher in macOS Settings.")
        import pyautogui

        self.active()
        import ApplicationServices as ax

        if self.window is not None:
            app = ax.AXUIElementCreateApplication(self.identity[0])
            focused = self.ax_value(app, "AXFocusedUIElement")
            if focused and "AXSecureTextField" in {self.ax_value(focused, "AXRole"),
                                                   self.ax_value(focused, "AXSubrole")}:
                raise AuthenticationRequired("Complete the secure field manually.")
        if action.kind == Kind.CLICK and action.target and action.target.element:
            node = self.ax_elements.get(action.target.element)
            if node is None or self.ax_value(node, "AXRole") not in {
                "AXButton", "AXCheckBox", "AXRadioButton", "AXMenuItem",
            }:
                raise LookupError("The native accessibility target is unavailable.")
            if ax.AXUIElementPerformAction(node, "AXPress"):
                raise LookupError("The native accessibility target could not be pressed.")
            return Result(ok=True)
        point = self.point(action.target.point) if action.target and action.target.point else None
        if point is not None:
            self.active(point)
            if self.pointer and action.kind in {Kind.MOVE_MOUSE, Kind.CLICK, Kind.DOUBLE_CLICK, Kind.RIGHT_CLICK}:
                await self.move(pyautogui, point)
        match action.kind:
            case Kind.MOVE_MOUSE:
                if not self.pointer:
                    pyautogui.moveTo(*self._require_point(point), _pause=False)
            case Kind.CLICK | Kind.DOUBLE_CLICK | Kind.RIGHT_CLICK:
                count = 2 if action.kind == Kind.DOUBLE_CLICK else 1
                button = "right" if action.kind == Kind.RIGHT_CLICK else "left"
                pyautogui.click(*self._require_point(point), clicks=count, button=button, _pause=False)
            case Kind.DRAG:
                if not action.destination or action.destination.point is None:
                    raise ValueError("Select a drop point inside the authorized window.")
                await self._drag(pyautogui, self._require_point(point), self.point(action.destination.point))
            case Kind.SCROLL:
                await self.scroll(point, action.delta)
            case Kind.TYPE_TEXT:
                if len(action.text or "") > 4000:
                    raise ValueError("Desktop text exceeds the action limit.")
                await self._type_unicode(action.text or "")
            case Kind.PRESS_KEY | Kind.HOTKEY:
                if any(key.lower() not in pyautogui.KEYBOARD_KEYS for key in action.keys):
                    raise ValueError("Unsupported keyboard combination.")
                pyautogui.hotkey(*action.keys, _pause=False)
            case _:
                raise ValueError("This action requires a different tool.")
        return Result(ok=True)

    @staticmethod
    def _require_point(point):
        if point is None:
            raise ValueError("This action requires a normalized point.")
        return point

    def pointer_at(self, point: tuple[int, int]) -> None:
        if self.pointer and self.bounds:
            x, y = point
            self.pointer((x - self.bounds["X"]) / max(1, self.bounds["Width"] - 1),
                         (y - self.bounds["Y"]) / max(1, self.bounds["Height"] - 1))

    async def move(self, gui, target: tuple[int, int]) -> None:
        start = cursor()
        bounds = self.active(target)["bounds"]
        steps = 8 if (bounds["X"] <= start[0] < bounds["X"] + bounds["Width"]
                      and bounds["Y"] <= start[1] < bounds["Y"] + bounds["Height"]) else 1
        for step in range(1, steps + 1):
            fraction = step / steps
            fraction = fraction * fraction * (3 - 2 * fraction)
            point = tuple(round(a + (b - a) * fraction) for a, b in zip(start, target, strict=True))
            self.active(point)
            gui.moveTo(*point, _pause=False)
            self.pointer_at(point)
            if step < steps:
                await asyncio.sleep(0.018 / self.speed)

    async def scroll(self, point: tuple[int, int] | None, delta: tuple[int, int]) -> None:
        import Quartz as q

        if point is None:
            bounds = self.active()["bounds"]
            point = (int(bounds["X"] + bounds["Width"] / 2), int(bounds["Y"] + bounds["Height"] / 2))
        self.active(point)
        steps = 4 if self.pointer and max(map(abs, delta)) >= 40 else 1
        for step in range(1, steps + 1):
            self.active(point)
            x, y = (round(value * step / steps) - round(value * (step - 1) / steps) for value in delta)
            event = q.CGEventCreateScrollWheelEvent(None, q.kCGScrollEventUnitPixel, 2, -y, -x)
            q.CGEventSetLocation(event, point)
            if self.identity:
                q.CGEventPostToPid(self.identity[0], event)
            else:
                q.CGEventPost(q.kCGHIDEventTap, event)
            self.pointer_at(point)
            if step < steps:
                await asyncio.sleep(0.024 / self.speed)

    async def _drag(self, gui, source, destination):
        self.active(source)
        self.active(destination)
        gui.moveTo(*source, _pause=False)
        gui.mouseDown(_pause=False)
        try:
            for step in range(1, 13):
                await asyncio.sleep(0.025)
                point = tuple(round(a + (b - a) * step / 12) for a, b in zip(source, destination))
                self.active(point)
                gui._pyautogui_osx._dragTo(*point, "left")
                self.pointer_at(point)
        finally:
            # Release even if PyAutoGUI's corner failsafe interrupts the drag.
            gui._pyautogui_osx._mouseUp(*cursor(), "left")

    async def _type_unicode(self, text: str) -> None:
        import Quartz

        for char in text:
            await asyncio.sleep(0)
            self.active()
            for pressed in (True, False):
                event = Quartz.CGEventCreateKeyboardEvent(None, 0, pressed)
                Quartz.CGEventKeyboardSetUnicodeString(event, len(char.encode("utf-16-le")) // 2, char)
                Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def emergency_pressed(modifiers: str) -> bool:
    if platform.system() != "Darwin":
        return False
    try:
        import Quartz

        source = Quartz.kCGEventSourceStateCombinedSessionState
        flags = Quartz.CGEventSourceFlagsState(source)
        wanted = (Quartz.kCGEventFlagMaskCommand | Quartz.kCGEventFlagMaskAlternate
                  | Quartz.kCGEventFlagMaskShift) if modifiers == "cmd-alt-shift" else (
                      Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskAlternate
                      | Quartz.kCGEventFlagMaskShift)
        return flags & wanted == wanted and bool(Quartz.CGEventSourceKeyState(source, 53))
    except (ImportError, AttributeError):
        return False
