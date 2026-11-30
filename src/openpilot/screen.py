import asyncio
from collections.abc import Callable

from .desktop import Desktop, mac_permissions, monitors, ocr, windows
from .models import Action, Kind, Result
from .privacy import safe_text

KEY_CODES = {
    "return": 36, "enter": 36, "tab": 48, "space": 49, "backspace": 51,
    "escape": 53, "esc": 53, "home": 115, "pageup": 116, "delete": 117,
    "end": 119, "pagedown": 121, "left": 123, "right": 124, "down": 125, "up": 126,
}
BLOCKED_APPS = {"com.apple.terminal", "com.googlecode.iterm2", "dev.warp.warp-stable",
                "io.alacritty", "com.mitchellh.ghostty", "net.kovidgoyal.kitty",
                "com.apple.dt.xcode", "com.apple.systempreferences"}
SECURE_ROLE = "AXSecureTextField"


def main_monitor() -> tuple[int, int]:
    status = mac_permissions()
    if not status["supported"]:
        raise RuntimeError("Screen control is available on macOS with the computer dependencies installed.")
    if not status["screen"] or not status["accessibility"]:
        raise PermissionError("Enable Screen Recording and Accessibility for your terminal in macOS Settings.")
    import Quartz

    target = next((item for item in monitors() if item["display"] == Quartz.CGMainDisplayID()), None)
    if target is None:
        raise LookupError("The main screen is unavailable.")
    return target["id"], target["display"]


class ScreenPointer:
    """A click-through marker in global screen coordinates."""

    def __init__(self):
        self.panel = None

    def show(self, point: tuple[int, int]) -> None:
        from AppKit import (
            NSApplication,
            NSBackingStoreBuffered,
            NSColor,
            NSPanel,
            NSScreen,
            NSStatusWindowLevel,
            NSView,
            NSWindowCollectionBehaviorCanJoinAllSpaces,
            NSWindowCollectionBehaviorFullScreenAuxiliary,
            NSWindowSharingNone,
            NSWindowStyleMaskNonactivatingPanel,
        )

        size = 20
        screen_height = NSScreen.screens()[0].frame().size.height
        frame = ((point[0] - size / 2, screen_height - point[1] - size / 2), (size, size))
        if self.panel is None:
            NSApplication.sharedApplication()
            panel = NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
                frame, NSWindowStyleMaskNonactivatingPanel, NSBackingStoreBuffered, False,
            )
            panel.setOpaque_(False)
            panel.setBackgroundColor_(NSColor.clearColor())
            panel.setHasShadow_(False)
            panel.setIgnoresMouseEvents_(True)
            panel.setHidesOnDeactivate_(False)
            panel.setLevel_(NSStatusWindowLevel)
            panel.setSharingType_(NSWindowSharingNone)
            panel.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces |
                                         NSWindowCollectionBehaviorFullScreenAuxiliary)
            view = NSView.alloc().initWithFrame_(((0, 0), (size, size)))
            view.setWantsLayer_(True)
            layer = view.layer()
            color = NSColor.colorWithSRGBRed_green_blue_alpha_(0.48, 1, 0.79, 1)
            layer.setCornerRadius_(size / 2)
            layer.setBorderWidth_(2)
            layer.setBorderColor_(color.CGColor())
            layer.setBackgroundColor_(color.colorWithAlphaComponent_(0.22).CGColor())
            panel.setContentView_(view)
            self.panel = panel
        self.panel.setFrameOrigin_(frame[0])
        self.panel.orderFrontRegardless()

    def hide(self) -> None:
        if self.panel is not None:
            self.panel.orderOut_(None)


class Screen(Desktop):
    def __init__(self, monitor: int, display: int, moved: Callable[[float, float], None]):
        super().__init__(None, monitor, full_access=True)
        self.display = display
        self.marker = ScreenPointer()
        self.moved = moved
        self.position: tuple[int, int] | None = None
        self.focus: int | None = None

    async def snapshot(self) -> dict:
        import Quartz
        from AppKit import NSBitmapImageFileTypePNG, NSBitmapImageRep, NSWorkspace

        if not mac_permissions()["screen"]:
            raise PermissionError("Screen Recording is no longer available.")
        target = self.display_target()
        self.display = target["display"]
        self.bounds = self.display_bounds(target)
        self.marker.hide()
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        self.focus = front.processIdentifier() if front else None
        if front and front.bundleIdentifier() in BLOCKED_APPS:
            raise PermissionError("Select a visible application outside system settings and terminals.")
        window = next((item for item in windows() if item["pid"] == self.focus), None)
        elements = self.accessibility(window) if window else ()
        capture = Quartz.CGDisplayCreateImage(self.display)
        if capture is None:
            raise RuntimeError("macOS could not capture the main screen.")
        bitmap = NSBitmapImageRep.alloc().initWithCGImage_(capture)
        image = bytes(bitmap.representationUsingType_properties_(NSBitmapImageFileTypePNG, {}))
        return {
            "window": None, "title": "", "application": safe_text(front.localizedName() or "") if front else "",
            "cursor": self.position, "image": image, "elements": elements,
            "text": await asyncio.to_thread(ocr, image),
            "window_bounds": tuple(self.bounds[key] for key in ("X", "Y", "Width", "Height")),
        }

    def input_target(self, point: tuple[int, int] | None) -> tuple[int, int | None]:
        import ApplicationServices as ax
        from AppKit import NSRunningApplication, NSWorkspace

        if point is None:
            app = NSWorkspace.sharedWorkspace().frontmostApplication()
            if app is None or app.processIdentifier() != self.focus:
                raise PermissionError("The focused app changed. Observe the screen again.")
            window_id = None
        else:
            self.active(point)
            x, y = point
            item = next((item for item in windows()
                         if item["bounds"]["X"] <= x < item["bounds"]["X"] + item["bounds"]["Width"]
                         and item["bounds"]["Y"] <= y < item["bounds"]["Y"] + item["bounds"]["Height"]), None)
            if item is None:
                raise LookupError("Place the pointer over a visible app window.")
            app = NSRunningApplication.runningApplicationWithProcessIdentifier_(item["pid"])
            window_id = item["id"]
        if app is None or not app.bundleIdentifier() or app.bundleIdentifier() in BLOCKED_APPS:
            raise PermissionError("Choose a visible app outside system settings and terminals.")
        pid = app.processIdentifier()
        element = ax.AXUIElementCreateApplication(pid)
        if point is None:
            node = self.ax_value(element, "AXFocusedUIElement")
        else:
            status, node = ax.AXUIElementCopyElementAtPosition(element, *point, None)
            if status:
                node = None
        if node and SECURE_ROLE in {self.ax_value(node, "AXRole"), self.ax_value(node, "AXSubrole")}:
            raise PermissionError("Complete the secure field manually.")
        return pid, window_id

    def show(self, point: tuple[int, int]) -> None:
        self.position = point
        self.marker.show(point)
        bounds = self.active(point)["bounds"]
        self.moved((point[0] - bounds["X"]) / max(bounds["Width"] - 1, 1),
                   (point[1] - bounds["Y"]) / max(bounds["Height"] - 1, 1))

    async def execute(self, action: Action) -> Result:
        import Quartz as q

        if not mac_permissions()["accessibility"]:
            raise PermissionError("Accessibility is no longer available.")
        self.active()
        if action.kind in {Kind.TYPE_TEXT, Kind.PRESS_KEY}:
            await self.keyboard(action)
            return Result(ok=True)
        if action.kind == Kind.CLICK and action.target and action.target.element:
            import ApplicationServices as ax

            self.input_target(None)
            node = self.ax_elements.get(action.target.element)
            if node is None or self.ax_value(node, "AXRole") not in {
                "AXButton", "AXCheckBox", "AXRadioButton", "AXMenuItem",
            }:
                raise LookupError("The focused accessibility control is unavailable.")
            if ax.AXUIElementPerformAction(node, "AXPress"):
                raise LookupError("macOS could not press the accessibility control.")
            return Result(ok=True)

        point = self.point(action.target.point) if action.target and action.target.point else self.position
        if action.kind == Kind.SCROLL and not (action.target and action.target.point):
            window = next((item for item in windows() if item["pid"] == self.focus), None)
            if not window:
                raise LookupError("The focused application has no visible window.")
            bounds = window["bounds"]
            point = int(bounds["X"] + bounds["Width"] / 2), int(bounds["Y"] + bounds["Height"] / 2)
        point = self._require_point(point)
        target = self.input_target(point)
        pid, _ = target

        def mouse(kind: int, location: tuple[int, int], button: int = q.kCGMouseButtonLeft,
                  count: int = 1) -> None:
            event = q.CGEventCreateMouseEvent(None, kind, location, button)
            q.CGEventSetIntegerValueField(event, q.kCGMouseEventClickState, count)
            q.CGEventPostToPid(pid, event)

        try:
            self.show(point)
            await asyncio.sleep(0.1)
            if self.input_target(point) != target:
                raise PermissionError("The window under the virtual pointer changed.")
            match action.kind:
                case Kind.MOVE_MOUSE:
                    mouse(q.kCGEventMouseMoved, point)
                case Kind.CLICK | Kind.DOUBLE_CLICK | Kind.RIGHT_CLICK:
                    right = action.kind == Kind.RIGHT_CLICK
                    button = q.kCGMouseButtonRight if right else q.kCGMouseButtonLeft
                    down = q.kCGEventRightMouseDown if right else q.kCGEventLeftMouseDown
                    up = q.kCGEventRightMouseUp if right else q.kCGEventLeftMouseUp
                    for count in range(1, 3 if action.kind == Kind.DOUBLE_CLICK else 2):
                        mouse(down, point, button, count)
                        mouse(up, point, button, count)
                case Kind.SCROLL:
                    event = q.CGEventCreateScrollWheelEvent(None, q.kCGScrollEventUnitPixel, 2,
                                                           -action.delta[1], -action.delta[0])
                    q.CGEventSetLocation(event, point)
                    q.CGEventPostToPid(pid, event)
                case Kind.DRAG:
                    if not action.destination or action.destination.point is None:
                        raise PermissionError("Choose a drop point in the same app.")
                    end = self.point(action.destination.point)
                    if self.input_target(end) != target:
                        raise PermissionError("Choose a drop point in the same window.")
                    mouse(q.kCGEventLeftMouseDown, point)
                    try:
                        for step in range(1, 9):
                            await asyncio.sleep(0.03)
                            current = tuple(round(a + (b - a) * step / 8) for a, b in zip(point, end))
                            if self.input_target(current) != target:
                                raise PermissionError("The drag left the selected window.")
                            self.show(current)
                            mouse(q.kCGEventLeftMouseDragged, current)
                    finally:
                        mouse(q.kCGEventLeftMouseUp, self.position)
                case _:
                    raise PermissionError("Choose a supported pointer action.")
            await asyncio.sleep(0.15)
        finally:
            self.marker.hide()
        return Result(ok=True)

    async def keyboard(self, action: Action) -> None:
        import Quartz as q

        text = action.text or ""
        if action.kind == Kind.TYPE_TEXT:
            if len(text) > 4000 or any(ord(char) < 32 for char in text):
                raise PermissionError("Use a single line of text with at most 4,000 characters.")
            events = ((0, text[index:index + 16]) for index in range(0, len(text), 16))
        else:
            if len(action.keys) != 1 or action.keys[0].lower() not in KEY_CODES:
                raise PermissionError("Use a navigation or editing key.")
            events = ((KEY_CODES[action.keys[0].lower()], ""),)
        for code, chunk in events:
            await asyncio.sleep(0)
            pid, _ = self.input_target(None)
            for pressed in (True, False):
                event = q.CGEventCreateKeyboardEvent(None, code, pressed)
                if chunk:
                    q.CGEventKeyboardSetUnicodeString(event, len(chunk.encode("utf-16-le")) // 2, chunk)
                q.CGEventPostToPid(pid, event)
