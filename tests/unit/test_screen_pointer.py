import sys
from types import SimpleNamespace

import pytest

from openpilot.models import Action, Kind
from openpilot.screen import Screen


@pytest.mark.parametrize("target_changed", [False, True])
async def test_screen_click_posts_to_the_observed_app_only(monkeypatch, target_changed):
    posted = []
    quartz = SimpleNamespace(
        kCGMouseButtonLeft=0, kCGMouseButtonRight=1,
        kCGEventLeftMouseDown=1, kCGEventLeftMouseUp=2,
        kCGEventRightMouseDown=3, kCGEventRightMouseUp=4,
        kCGMouseEventClickState=1,
        CGEventCreateMouseEvent=lambda _, kind, location, button: (kind, location, button),
        CGEventSetIntegerValueField=lambda *_: None,
        CGEventPostToPid=lambda pid, event: posted.append((pid, event)),
    )
    monkeypatch.setitem(sys.modules, "Quartz", quartz)
    monkeypatch.setattr("openpilot.screen.mac_permissions", lambda: {"accessibility": True})
    visual = []
    screen = Screen(0, 42, lambda x, y: visual.append((x, y)))
    screen.bounds = {"X": 0, "Y": 0, "Width": 101, "Height": 201}
    monkeypatch.setattr(screen, "active", lambda point=None: {"bounds": screen.bounds})
    targets = iter([(24, 18), (24, 99 if target_changed else 18)])
    monkeypatch.setattr(screen, "input_target", lambda point: next(targets))
    marker = []
    screen.marker = SimpleNamespace(show=lambda point: marker.append(point), hide=lambda: marker.append("hide"))
    action = Action(kind=Kind.CLICK, target={"point": (0.5, 0.5)}, reason="Click visible control",
                    expected={"kind": "ok"})

    if target_changed:
        with pytest.raises(PermissionError, match="window under the virtual pointer changed"):
            await screen.execute(action)
        assert posted == []
    else:
        assert (await screen.execute(action)).ok
        assert posted == [(24, (1, (50, 100), 0)), (24, (2, (50, 100), 0))]
    assert visual == [(0.5, 0.5)]
    assert marker == [(50, 100), "hide"]
