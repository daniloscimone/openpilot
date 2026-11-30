"""Discover and validate assets from the official GitHub release repository."""

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path

import httpx

from . import __version__
from .privacy import safe_text
from .versioning import Version

REPOSITORY = "daniloscimone/openpilot"
API = f"https://api.github.com/repos/{REPOSITORY}"
WEB = f"https://github.com/{REPOSITORY}"
RELEASES = f"{API}/releases"
CHANNELS = ("stable", "beta", "nightly")


def asset_names(version: Version) -> tuple[str, ...]:
    return f"openpilot-{version.wheel_version()}-py3-none-any.whl", f"openpilot-source-{version}.tar.gz", "release.json"


def select_release(releases: list[dict], channel: str, installed: str = __version__) -> dict:
    if channel not in CHANNELS:
        raise ValueError("Choose stable, beta or nightly.")
    versions = []
    for release in releases:
        tag = release.get("tag_name", "")
        if not isinstance(tag, str) or not tag.startswith("v") or release.get("draft"):
            continue
        try:
            version = Version.parse(tag[1:])
        except ValueError:
            continue
        preview = bool(release.get("prerelease") or version.prerelease)
        nightly = version.prerelease and version.stage == 0
        if (channel == "stable" and preview) or (channel != "nightly" and nightly):
            continue
        names = {item.get("name") for item in release.get("assets", []) if isinstance(item, dict)}
        complete = {*asset_names(version), "SHA256SUMS"} <= names
        versions.append((version, complete, release))
    status = {"installed": installed, "channel": channel, "published_release": None, "update_available": False}
    if not versions:
        return status
    version, complete, selected = max(versions, key=lambda entry: entry[0])
    tag = f"v{version}"
    return {**status, "published_release": tag, "update_available": version > Version.parse(installed),
            "compatible_artifacts": complete, "release_url": f"{WEB}/releases/tag/{tag}",
            "changelog": safe_text(str(selected.get("body") or ""), 12000)}


async def check_release(channel: str = "stable") -> dict:
    async with httpx.AsyncClient(timeout=7, trust_env=False, follow_redirects=False) as client:
        response = await client.get(RELEASES, headers={"Accept": "application/vnd.github+json"},
                                    params={"per_page": 50})
    if response.status_code != 200:
        raise RuntimeError(f"GitHub release check returned HTTP {response.status_code}.")
    data = response.json()
    if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
        raise RuntimeError("GitHub returned an invalid releases list.")
    return select_release(data, channel)


def verify_assets(directory: Path, version: Version, commit: str) -> dict:
    manifest_file = directory / "release.json"
    records = (directory / "SHA256SUMS").read_text().splitlines()
    required = set(asset_names(version))
    hashes = {}
    for line in records:
        if match := re.fullmatch(r"([0-9a-f]{64}) [ *]([A-Za-z0-9_.-]+)", line):
            digest, name = match.groups()
            if name in hashes:
                raise ValueError("Release checksums contain a duplicate asset.")
            hashes[name] = digest
    for name in required:
        with (directory / name).open("rb") as file:
            if hashlib.file_digest(file, "sha256").hexdigest() != hashes.get(name):
                raise ValueError(f"Checksum verification failed for {name}.")
    metadata = json.loads(manifest_file.read_bytes())
    if (metadata.get("version"), metadata.get("commit"), metadata.get("distribution")) != (
        str(version), commit, "managed-posix",
    ) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("The release manifest does not match the GitHub tag or installation type.")
    return metadata


async def download_release(tag: str, directory: Path, emit: Callable[[dict], None]) -> dict:
    version = Version.parse(tag.removeprefix("v"))
    async with httpx.AsyncClient(timeout=20, trust_env=False, follow_redirects=False) as client:
        response = await client.get(f"{API}/commits/v{version}")
        if response.status_code != 200:
            raise RuntimeError(f"GitHub tag verification returned HTTP {response.status_code}.")
        commit = response.json().get("sha", "")
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise RuntimeError("GitHub returned an invalid commit for this tag.")
        for name in (*asset_names(version), "SHA256SUMS"):
            address = f"{WEB}/releases/download/v{version}/{name}"
            await download(client, address, directory / name, emit)
    emit({"phase": "verifying"})
    return verify_assets(directory, version, commit)


async def download(client: httpx.AsyncClient, address: str, destination: Path,
                   emit: Callable[[dict], None]) -> None:
    limit = 80 * 1024 * 1024 if destination.name.endswith((".whl", ".tar.gz")) else 64 * 1024
    received = 0
    total = 0
    for _ in range(3):
        async with client.stream("GET", address) as response:
            if response.is_redirect:
                target = response.next_request.url if response.next_request else None
                if (not target or target.scheme != "https" or target.port not in {None, 443} or target.host not in {
                    "github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com",
                } or target.userinfo):
                    raise RuntimeError("The release download redirected outside GitHub assets.")
                address = str(target)
                continue
            if response.status_code != 200:
                raise RuntimeError(f"GitHub returned HTTP {response.status_code} for {destination.name}.")
            length = response.headers.get("Content-Length", "")
            total = int(length) if length.isascii() and length.isdecimal() else None
            if total is not None and total > limit:
                raise RuntimeError("The release asset exceeds the size limit.")
            with destination.open("wb") as file:
                async for chunk in response.aiter_raw(128 * 1024):
                    received += len(chunk)
                    if received > limit:
                        raise RuntimeError("The release asset exceeds the size limit.")
                    file.write(chunk)
                    emit({"phase": "downloading", "asset": destination.name, "received": received, "total": total})
            if total is not None and received != total:
                raise RuntimeError("The release asset download was incomplete.")
            return
    raise RuntimeError("Too many redirects during release download.")
