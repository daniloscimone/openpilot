import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "bootstrap", Path(__file__).resolve().parents[2] / "scripts/bootstrap.py",
)
bootstrap = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bootstrap)


def release(version, *, draft=False, complete=True):
    names = bootstrap.assets(version) if complete else ("release.json",)
    return {"tag_name": "v" + version, "draft": draft, "assets": [{"name": n} for n in names]}


def test_select_complete_numeric_release():
    releases = [release("0.4.1"), release("0.4.2", complete=False), release("9.0.0", draft=True)]
    assert bootstrap.choose(releases, None) == "0.4.1"
    with pytest.raises(ValueError):
        bootstrap.choose(releases, "v0.4.2")


def test_reject_untrusted_downloads():
    assert bootstrap.trusted("https://github.com/daniloscimone/openpilot")
    assert not bootstrap.trusted("https://github.com.evil.example/")
    assert not bootstrap.trusted("https://user@github.com/")
    assert not bootstrap.trusted("http://github.com/")
