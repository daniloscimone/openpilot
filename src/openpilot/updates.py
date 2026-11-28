import re

import httpx

from . import __version__

RELEASES = "https://api.github.com/repos/daniloscimone/openpilot/releases/latest"


async def check_release() -> dict:
    async with httpx.AsyncClient(timeout=7, trust_env=False, follow_redirects=False) as client:
        response = await client.get(RELEASES, headers={"Accept": "application/vnd.github+json"})
    if response.status_code == 404:
        return {"installed": __version__, "published_release": None}
    if response.status_code != 200:
        raise RuntimeError(f"GitHub returned HTTP {response.status_code}.")
    result = response.json()
    tag = str(result.get("tag_name", ""))
    version = tag.removeprefix("v")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise RuntimeError("The latest release has an unrecognized version tag.")
    newer = tuple(map(int, version.split("."))) > tuple(map(int, __version__.split(".")))
    return {"installed": __version__, "published_release": tag, "update_available": newer,
            "release_url": "https://github.com/daniloscimone/openpilot/releases/tag/" + tag}
