import asyncio
import io
import json
import tempfile
from collections.abc import Callable
from pathlib import Path

from PIL import Image

from .config import ProviderConfig
from .hardware import hardware, resource_policy
from .local_models import library_tags, registry_plan
from .ollama_runtime import MANAGED_ENDPOINT, SYSTEM_ENDPOINT, OllamaRuntime
from .providers import Provider, provider_error

WORKLOADS = {
    "general", "computer", "vision", "browser", "software", "coding", "debugging", "database", "sql",
    "reasoning", "documentation", "research", "embeddings", "tools",
}


def select_local_models(models: list[dict], resources: dict, workload: str) -> dict:
    if workload not in WORKLOADS:
        raise ValueError("Choose a known workload, for example browser, vision, coding or embeddings.")
    required = {"vision": "vision", "embeddings": "embedding", "tools": "tools"}.get(workload, "completion")
    budget = resources["inference_ram_budget_bytes"]
    choices = []
    for model in models:
        if model.get("remote") or required not in model["reported_capabilities"]:
            continue
        size = model.get("size_bytes")
        loaded = model.get("loaded_bytes") or 0
        context_allowance = max(512 * 1024**2, resources["ollama_context"] * 128 * 1024)
        estimate = size + context_allowance if size else None
        fit = ("unknown" if budget is None or estimate is None else
               "within_estimate" if loaded or estimate <= budget else "above_estimate")
        tested = (model.get("verified") or {}).get(
            {"vision": "vision", "tools": "tool_calling"}.get(required, "json"),
        )
        choices.append({
            **model, "estimated_memory_bytes": estimate, "fit": fit,
            "reason": ("The runtime already has this model loaded." if loaded else
                       "The estimate fits after reserving memory for the system." if fit == "within_estimate" else
                       "The estimate exceeds the currently available inference budget." if fit == "above_estimate" else
                       "The runtime did not report enough data to estimate fit."),
            "workload_verified": tested,
        })
    choices.sort(key=lambda item: (item["fit"] == "above_estimate", item["fit"] == "unknown",
                                   not item["workload_verified"], item.get("size_bytes") or float("inf")))
    suitable = [item for item in choices if item["fit"] != "above_estimate"]
    return {"workload": workload, "required_capability": required, "resources": resources,
            "recommended": suitable[0] if suitable else None,
            "lightweight": min(suitable, key=lambda item: item.get("size_bytes") or float("inf"), default=None),
            "installed": choices}


class ModelCenter:
    def __init__(self, runtime: OllamaRuntime):
        self.runtime = runtime
        self.path = runtime.root / "model-catalog.json"
        self.catalog: list[dict] = []
        self.results: dict[str, dict] = {}
        try:
            if self.path.stat().st_size < 2_000_000:
                cached = json.loads(self.path.read_bytes())
                self.catalog = cached.get("models", [])
                self.results = cached.get("results", {})
        except (FileNotFoundError, OSError, ValueError, TypeError, AttributeError):
            pass

    def save(self):
        with tempfile.NamedTemporaryFile(dir=self.path.parent, mode="w", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump({"models": self.catalog, "results": self.results}, handle, ensure_ascii=False)
        try:
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)

    async def discover(self) -> dict:
        runtimes = await self.runtime.status()
        endpoints = [url for key, url in (("external", SYSTEM_ENDPOINT), ("managed", MANAGED_ENDPOINT)) if runtimes[key]]
        models = []
        observed = False
        for endpoint in endpoints:
            source = Provider(ProviderConfig(endpoint=endpoint, timeout=8))
            try:
                tags = (await source._request("GET", "/api/tags")).get("models", [])
            except RuntimeError:
                continue
            observed = True
            try:
                loaded = {entry.get("name"): entry for entry in (await source._request("GET", "/api/ps")).get("models", [])}
            except RuntimeError:
                loaded = {}
            limit = asyncio.Semaphore(3)

            async def inspect(tag: dict) -> dict | None:
                name = tag.get("name") or tag.get("model")
                if not isinstance(name, str) or name.casefold().endswith((":cloud", "-cloud")):
                    return None
                try:
                    config = ProviderConfig(endpoint=endpoint, model=name, timeout=8)
                    async with limit:
                        item = await Provider(config).installed_model()
                except (RuntimeError, ValueError):
                    return None
                if item["remote"]:
                    return None
                digest = tag.get("digest")
                active = loaded.get(name) or {}
                size = tag.get("size")
                return {**item, "runtime": "ollama", "endpoint": endpoint,
                        "size_bytes": size if type(size) is int and size > 0 else None,
                        "digest": digest, "installed": True, "loaded_bytes": active.get("size"),
                        "loaded_vram_bytes": active.get("size_vram"),
                        "verified": self.results.get(f"{endpoint}|{name}|{digest}", {})}

            models.extend(item for item in await asyncio.gather(*(inspect(tag) for tag in tags[:40])) if item)
        if observed:
            self.catalog = models
            self.save()
        return {"models": models if observed else self.catalog, "offline": not observed, "runtimes": runtimes}

    async def recommend(self, profile: str, workload: str, family: str | None = None) -> dict:
        catalog, device = await asyncio.gather(self.discover(), asyncio.to_thread(hardware))
        result = select_local_models(catalog["models"], resource_policy(profile, device), workload)
        result["offline"] = catalog["offline"]
        if family:
            validated = []
            for tag in (await library_tags(family))[:5]:
                try:
                    validated.append(await registry_plan(tag))
                except RuntimeError:
                    continue
            result["download_candidates"] = validated
        return result

    async def benchmark(self, provider: Provider, *, emit: Callable, vision: bool = False,
                        repeats: int = 1, matrix: bool = False) -> dict:
        config = provider.config
        if not config.local:
            raise PermissionError("Benchmarks run against a configured loopback model.")
        metadata = await provider.installed_model() if config.provider == "ollama" else {}
        if metadata.get("remote"):
            raise PermissionError("Choose installed local weights for benchmarks.")
        fixture = None
        if vision:
            with io.BytesIO() as buffer:
                Image.new("RGB", (64, 64), "blue").save(buffer, format="PNG")
                fixture = buffer.getvalue()
        samples = []
        for count in range(repeats):
            provider.last_metrics = {}
            emit("model.request", {"phase": "benchmark", "model": config.model,
                                   "sample": count + 1, "samples": repeats})
            try:
                result = await provider.probe(fixture, "blue" if fixture else "connected")
                samples.append({**result, **provider.last_metrics})
            except (RuntimeError, ValueError) as error:
                samples.append({"error": provider_error(error), **provider.last_metrics})
        passed = any(sample.get("connected") for sample in samples)
        verification = {"vision" if vision else "json": passed}
        probes = {}
        if matrix and config.provider == "ollama":
            probes = await probe_formats(provider, metadata.get("reported_capabilities", []))
            verification.update({key: item["verified"] for key, item in probes.items()})
        for item in self.catalog:
            if item.get("endpoint") == config.base_url and item.get("model") == config.model:
                key = f"{config.base_url}|{config.model}|{item.get('digest')}"
                verification = {**self.results.get(key, {}), **verification}
                self.results[key] = verification
                item["verified"] = verification
        self.save()
        return {"model": config.model, "declared": metadata, "verified": verification,
                "samples": samples, "format_probes": probes}


async def probe_formats(provider: Provider, declared: list[str]) -> dict:
    schema = {"type": "object", "properties": {"result": {"type": "string"}}, "required": ["result"]}
    variants = {"native_schema": {"format": schema}, "json_mode": {"format": "json"}}
    if "tools" in declared:
        variants["tool_calling"] = {"tools": [{"type": "function", "function": {
            "name": "emit_result", "description": "Return the test word.",
            "parameters": schema,
        }}]}
    results = {}
    for capability, options in variants.items():
        provider.last_metrics = {}
        request = "Call emit_result with result connected." if "tools" in options else 'Return {"result":"connected"}.'
        try:
            result = await provider._request("POST", "/api/chat", {
                "model": provider.config.model, "messages": [{"role": "user", "content": request}],
                "stream": True, "think": False, "options": {"num_ctx": 2048, "num_predict": 96},
                **options,
            })
            message = result["message"]
            if "tools" in options:
                calls = message["tool_calls"]
                function = calls[0]["function"] if len(calls) == 1 else {}
                checked = function.get("name") == "emit_result" and function.get("arguments") == {"result": "connected"}
            else:
                from .providers import parse_object

                checked = parse_object(message["content"]).get("result") == "connected"
            results[capability] = {"verified": checked, **provider.last_metrics}
        except (RuntimeError, ValueError, KeyError) as error:
            results[capability] = {"verified": False, "error": provider_error(error), **provider.last_metrics}
    return results
