import hashlib
import importlib.util
import os
import zipfile
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bun = load("bun_runtime")
pilot = load("pilot_command")


def test_missing_bun_selects_private_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(bun, "compatible", lambda _: False)
    monkeypatch.setattr(bun.shutil, "which", lambda _: None)
    monkeypatch.setattr(bun, "asset", lambda: ("bun-example", "a" * 64))
    calls = []
    monkeypatch.setattr(bun, "download", lambda name, sha, dest: calls.append((name, sha, dest)))
    target = tmp_path / ("bun.exe" if os.name == "nt" else "bun")
    assert bun.ensure(tmp_path) == str(target)
    assert calls == [("bun-example", "a" * 64, target)]
    with pytest.raises(ValueError, match="Offline"):
        bun.ensure(tmp_path, offline=True)


def test_matching_system_bun_is_reused(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENPILOT_MANAGED_BUN", raising=False)
    found = str(tmp_path / "system-bun")
    monkeypatch.setattr(bun, "compatible", lambda path: path == found)
    monkeypatch.setattr(bun.shutil, "which", lambda _: found)
    assert bun.ensure(tmp_path) == found


def test_download_verifies_checksum_before_execution(tmp_path, monkeypatch):
    archive = tmp_path / "fixture.zip"
    target = tmp_path / ("bun.exe" if os.name == "nt" else "bun")
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr(f"bun-example/{target.name}", b"verified fixture")

    class Opener:
        def open(self, request, timeout):
            assert request.full_url.startswith("https://github.com/oven-sh/bun/")
            return archive.open("rb")

    monkeypatch.setattr(bun.urllib.request, "build_opener", lambda *_: Opener())
    monkeypatch.setattr(bun, "compatible", lambda path: path.read_bytes() == b"verified fixture")
    with pytest.raises(ValueError, match="checksum"):
        bun.download("bun-example", "0" * 64, target)
    assert not target.exists()
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    bun.download("bun-example", digest, target)
    assert target.read_bytes() == b"verified fixture"


def test_registration_never_overwrites_unrelated_command(tmp_path, monkeypatch):
    path = tmp_path / "bin" / ("pilot.cmd" if os.name == "nt" else "pilot")
    path.parent.mkdir()
    path.write_text("unrelated")
    root = tmp_path / "my checkout"
    monkeypatch.setattr(pilot, "command_path", lambda: path)
    monkeypatch.setattr(pilot.shutil, "which", lambda _: None)
    monkeypatch.setattr(pilot, "path_registration", lambda: None)
    with pytest.raises(ValueError, match="left unchanged"):
        pilot.register(root, "full")
    pilot.remove(root, "full")
    assert path.read_text() == "unrelated"


def test_registration_and_removal_match_checkout(tmp_path, monkeypatch):
    path = tmp_path / "bin" / ("pilot.cmd" if os.name == "nt" else "pilot")
    root = tmp_path / "my checkout"
    monkeypatch.setattr(pilot, "command_path", lambda: path)
    monkeypatch.setattr(pilot.shutil, "which", lambda _: None)
    monkeypatch.setattr(pilot, "path_registration", lambda: None)
    pilot.register(root, "full")
    pilot.register(root, "full")
    assert path.read_bytes() == pilot.content(root, "full")
    pilot.remove(root, "native")
    assert path.exists()
    pilot.remove(root, "full")
    assert not path.exists()
