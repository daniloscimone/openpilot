import hashlib
import json

import pytest

from openpilot.updates import asset_names, select_release, verify_assets
from openpilot.versioning import Version


def test_channel_selection_keeps_previews_out_of_stable():
    releases = [
        {"tag_name": "v0.4.0"}, {"tag_name": "v0.5.0-beta.1", "prerelease": True},
        {"tag_name": "v0.6.0-alpha.1", "prerelease": True}, {"tag_name": "v0.7.0", "draft": True},
    ]
    assert select_release(releases, "stable", "0.3.0")["published_release"] == "v0.4.0"
    assert select_release(releases, "beta")["published_release"] == "v0.5.0-beta.1"
    assert select_release(releases, "nightly")["published_release"] == "v0.6.0-alpha.1"
    version = Version.parse("0.5.0-beta.1")
    assert version.wheel_version() == "0.5.0b1"
    assert str(version.bump("prerelease", "rc")) == "0.5.0-rc.1"
    assert version < Version.parse("0.5.0")


def test_artifact_verification_checks_digest_and_source_commit(tmp_path):
    version = Version.parse("0.4.0")
    commit = "1" * 40
    records = []
    for name in asset_names(version):
        source = json.dumps({"version": str(version), "commit": commit, "distribution": "managed-posix"})
        (tmp_path / name).write_text(source)
        records.append(f"{hashlib.sha256(source.encode()).hexdigest()}  {name}")
    (tmp_path / "SHA256SUMS").write_text("\n".join(records))
    assert verify_assets(tmp_path, version, commit)["version"] == str(version)
    with pytest.raises(ValueError, match="does not match"):
        verify_assets(tmp_path, version, "2" * 40)
    (tmp_path / asset_names(version)[0]).write_text("altered")
    with pytest.raises(ValueError, match="Checksum verification failed"):
        verify_assets(tmp_path, version, commit)
