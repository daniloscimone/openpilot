import re
from html.parser import HTMLParser

import httpx

from .config import ProviderConfig
from .hardware import hardware
from .privacy import safe_text

TAG = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,69}):[A-Za-z0-9_.-]{1,80}$")
REGISTRY = "https://registry.ollama.ai"


def model_tag(tag: str) -> tuple[str, str]:
    if not TAG.fullmatch(tag):
        raise RuntimeError("Use an official Ollama library name with a tag, such as qwen2.5:0.5b.")
    return tuple(tag.split(":", 1))


async def registry_plan(tag: str) -> dict:
    model, version = model_tag(tag)
    async with httpx.AsyncClient(timeout=10, trust_env=False, follow_redirects=False) as client:
        response = await client.get(f"{REGISTRY}/v2/library/{model}/manifests/{version}", headers={
            "Accept": "application/vnd.docker.distribution.manifest.v2+json",
        })
    if response.status_code != 200:
        raise RuntimeError(f"Ollama Registry returned HTTP {response.status_code}.")
    data = response.json()
    layers = data.get("layers") or []
    if not any(layer.get("mediaType") == "application/vnd.ollama.image.model" for layer in layers):
        raise RuntimeError("Choose a tag with model weights for local execution.")
    size = sum(entry["size"] for entry in layers if type(entry.get("size")) is int and entry["size"] >= 0)
    if not size:
        raise RuntimeError("Ollama Registry returned no download sizes.")
    license_layers = [entry.get("digest") for entry in layers if entry.get("mediaType") == "application/vnd.ollama.image.license"]
    digest = response.headers.get("docker-content-digest")
    return {"model": tag, "source": REGISTRY, "download_bytes_upper_bound": size,
            "manifest_digest": digest, "license_layers": license_layers,
            "license_url": f"https://ollama.com/library/{model}:{version}",
            "free_disk_bytes": hardware()["disk_free_bytes"]}


def require_local(config: ProviderConfig, tag: str):
    model_tag(tag)
    if config.provider != "ollama" or not config.local:
        raise PermissionError("Configure a loopback Ollama connection for model management.")


async def pull(config: ProviderConfig, tag: str, emit) -> dict:
    require_local(config, tag)
    plan = await registry_plan(tag)
    if plan["free_disk_bytes"] < plan["download_bytes_upper_bound"]:
        raise RuntimeError("The reported free disk space is below the model size.")
    async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=10.0), trust_env=False,
                                follow_redirects=False) as client:
        async with client.stream("POST", config.base_url + "/api/pull", json={"model": tag, "stream": True}) as response:
            response.raise_for_status()
            import json

            complete = False
            async for chunk in response.aiter_lines():
                if not chunk:
                    continue
                result = json.loads(chunk)
                if "error" in result:
                    raise RuntimeError("Ollama could not download the selected model.")
                status = safe_text(result.get("status", ""), 160)
                emit("model.download", {"model": tag, "status": status, "total": result.get("total"),
                                       "completed": result.get("completed")})
                complete = status == "success"
    if not complete:
        raise RuntimeError("Ollama did not report a completed download.")
    return {"model": tag, "status": "installed"}


async def remove(config: ProviderConfig, tag: str) -> dict:
    require_local(config, tag)
    async with httpx.AsyncClient(timeout=15, trust_env=False, follow_redirects=False) as client:
        response = await client.request("DELETE", config.base_url + "/api/delete", json={"model": tag})
    if response.status_code != 200:
        raise RuntimeError(f"Ollama could not remove the model (HTTP {response.status_code}).")
    return {"model": tag, "status": "removed"}


async def library_tags(family: str) -> list[str]:
    model_tag(f"{family}:latest")

    class TagLinks(HTMLParser):
        def __init__(self):
            super().__init__()
            self.tags: dict[str, None] = {}

        def handle_starttag(self, tag, attrs):
            if tag != "a":
                return
            href = dict(attrs).get("href") or ""
            candidate = href.removeprefix("/library/")
            if href.startswith(f"/library/{family}:") and TAG.fullmatch(candidate):
                if not candidate.lower().endswith(":cloud") and not candidate.lower().endswith("-cloud"):
                    self.tags[candidate] = None

    async with httpx.AsyncClient(timeout=10, trust_env=False, follow_redirects=False) as client:
        response = await client.get(f"https://ollama.com/library/{family}/tags")
    if response.status_code == 404:
        raise LookupError("Model family not found in the Ollama library.")
    if response.status_code != 200:
        raise RuntimeError(f"Ollama Library returned HTTP {response.status_code}.")
    links = TagLinks()
    links.feed(response.text)
    if not links.tags:
        raise RuntimeError("The Ollama library did not list any local tags for this family.")
    return list(links.tags)[:16]
