import asyncio
import base64
import hashlib
import json
from dataclasses import dataclass

import httpx
import keyring

from .config import ProviderConfig
from .privacy import safe_text

SERVICE = "openpilot-ai"


def credential_slot(config: ProviderConfig) -> str:
    parts = config.base_url + (":" + config.credential_profile if config.credential_profile else "")
    return config.provider + ":" + hashlib.sha256(parts.encode()).hexdigest()[:20]


def credential(config: ProviderConfig) -> str:
    if config.provider == "ollama" and config.local:
        return ""
    return keyring.get_password(SERVICE, credential_slot(config)) or ""


def set_credential(config: ProviderConfig, secret: str) -> None:
    keyring.set_password(SERVICE, credential_slot(config), secret)


@dataclass(frozen=True)
class Reply:
    text: str
    tokens: int | None


class _OllamaFormatUnavailable(RuntimeError):
    pass


class Provider:
    def __init__(self, config: ProviderConfig, *, runtime: dict | None = None):
        self.config = config
        self.runtime = runtime or {}
        self._ollama_prompt_json = False

    async def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        config = self.config
        if not config.base_url:
            raise ValueError("Configure a provider endpoint.")
        try:
            async with asyncio.timeout(config.timeout):
                secret = await asyncio.to_thread(credential, config)
                headers = {"Authorization": f"Bearer {secret}"} if secret else {}
                if config.provider == "anthropic":
                    headers = {"x-api-key": secret, "anthropic-version": "2023-06-01"}
                if config.provider == "gemini":
                    headers = {"x-goog-api-key": secret}
                async with httpx.AsyncClient(
                    timeout=config.timeout, trust_env=False, follow_redirects=False,
                ) as client:
                    response = await client.request(method, config.base_url + path, headers=headers, json=payload)
                    response.raise_for_status()
                    return response.json()
        except TimeoutError:
            raise RuntimeError(f"{config.provider} did not respond within {config.timeout:g} seconds.") from None
        except httpx.HTTPStatusError as error:
            if (config.provider == "ollama" and config.local and path == "/api/chat"
                    and payload and "format" in payload and error.response.status_code == 501):
                try:
                    body = error.response.json()
                except ValueError:
                    body = None
                if isinstance(body, dict) and body.get("error") == "structured output is unavailable":
                    raise _OllamaFormatUnavailable from None
            raise RuntimeError(f"{config.provider} returned HTTP {error.response.status_code}.") from None
        except httpx.RequestError as error:
            raise RuntimeError(f"{config.provider} request failed ({type(error).__name__}).") from None

    async def models(self) -> list[str]:
        path = "/api/tags" if self.config.provider == "ollama" else "/models"
        data = await self._request("GET", path)
        values = data.get("data") or data.get("models") or []
        return [str(item.get("id") or item.get("name", "")).removeprefix("models/") for item in values]

    async def chat(self, system: str, user: str, image: bytes | None = None,
                   *, schema: dict | None = None, fallback_token_limit: int | None = None,
                   fallback_instructions: str | None = None) -> Reply:
        config = self.config
        if not config.model:
            raise ValueError("Select an AI model.")
        encoded = base64.b64encode(image).decode() if image else None
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        output = config.max_tokens
        temp = config.temperature
        if config.provider == "ollama":
            if encoded:
                messages[-1]["images"] = [encoded]
            payload = {
                "model": config.model, "messages": messages, "stream": False, "format": schema or "json",
                "options": {"temperature": temp, "num_predict": output,
                            "num_ctx": self.runtime.get("ollama_context", 8192)},
                "keep_alive": self.runtime.get("keep_alive", "5m"),
            }
            if "ollama_think" in self.runtime:
                payload["think"] = self.runtime["ollama_think"]
            if not self._ollama_prompt_json:
                try:
                    data = await self._request("POST", "/api/chat", payload)
                except _OllamaFormatUnavailable:
                    if config.model.casefold().endswith((":cloud", "-cloud")) or (await self.installed_model())["remote"]:
                        raise RuntimeError("Choose a local Ollama model for JSON compatibility mode.") from None
                    self._ollama_prompt_json = True
            if self._ollama_prompt_json:
                payload.pop("format")
                payload["think"] = False
                if fallback_token_limit is not None:
                    payload["options"]["num_predict"] = min(output, fallback_token_limit)
                instructions = system + "\nReturn one JSON object with no surrounding text."
                if fallback_instructions is not None:
                    messages[-1]["content"] += "\n\n" + fallback_instructions
                elif schema:
                    instructions += "\nJSON schema:\n" + json.dumps(schema, separators=(",", ":"))
                messages[0]["content"] = instructions
                data = await self._request("POST", "/api/chat", payload)
                try:
                    parse_object(data["message"]["content"])
                except ValueError:
                    raise RuntimeError("The local model did not return a valid JSON object.") from None
            usage = data.get("prompt_eval_count")
            return Reply(data["message"]["content"], usage + data.get("eval_count", 0) if usage is not None else None)
        if config.provider == "anthropic":
            contents = [{"type": "text", "text": user}]
            if encoded:
                contents.append({"type": "image", "source": {
                    "type": "base64", "media_type": "image/png", "data": encoded,
                }})
            data = await self._request("POST", "/messages", {
                "model": config.model, "system": system,
                "messages": [{"role": "user", "content": contents}],
                "max_tokens": output,
            })
            usage = data.get("usage")
            return Reply(
                "".join(item["text"] for item in data["content"] if item["type"] == "text"),
                usage["input_tokens"] + usage["output_tokens"] if usage else None,
            )
        if config.provider == "gemini":
            parts = [{"text": user}]
            if encoded:
                parts.append({"inlineData": {"mimeType": "image/png", "data": encoded}})
            data = await self._request("POST", f"/models/{config.model}:generateContent", {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": parts}],
                "generationConfig": {"temperature": temp, "maxOutputTokens": output,
                                     "responseMimeType": "application/json"},
            })
            return Reply(
                "".join(part.get("text", "") for part in data["candidates"][0]["content"]["parts"]
                        if not part.get("thought")),
                data.get("usageMetadata", {}).get("totalTokenCount"),
            )
        if encoded:
            messages[-1]["content"] = [{"type": "text", "text": user}, {
                "type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"},
            }]
        budget_field = "max_completion_tokens" if config.provider in {"openai", "groq"} else "max_tokens"
        payload = {"messages": messages, "model": config.model, budget_field: output}
        if config.provider != "openai":
            payload["temperature"] = temp
        data = await self._request("POST", "/chat/completions", payload)
        return Reply(data["choices"][0]["message"]["content"], (data.get("usage") or {}).get("total_tokens"))

    async def installed_model(self) -> dict:
        if self.config.provider != "ollama" or not self.config.model:
            raise ValueError("Select an installed Ollama model.")
        response = await self._request("POST", "/api/show", {"model": self.config.model})
        details = response.get("details") or {}
        return {"model": self.config.model, "format": details.get("format"),
                "parameters": details.get("parameter_size"), "quantization": details.get("quantization_level"),
                "reported_capabilities": response.get("capabilities") or [],
                "remote": bool(response.get("remote_host") or response.get("remote_model")),
                "vision_probe_passed": self.config.vision_verified,
                "license": safe_text(response.get("license", ""), 4000)}

    async def probe(self, image: bytes | None = None, answer: str = "connected") -> dict:
        reply = await self.chat(
            "Reply with a JSON object. Do not add Markdown.",
            'Return {"result":"connected"}.' if image is None else
            "What color is the attached solid square? Respond as JSON with the lowercase English color in result.",
            image, fallback_token_limit=64,
        )
        value = parse_object(reply.text)
        return {"connected": value.get("result") == answer, "vision": image is not None and value.get("result") == answer,
                "reported_tokens": reply.tokens}


def parse_object(text: str) -> dict:
    data = text.strip()
    if data.startswith("```") and data.endswith("```"):
        data = data.split("\n", 1)[1].rsplit("\n", 1)[0]
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object from the provider.")
    return value


def provider_error(error: Exception) -> str:
    if isinstance(error, (RuntimeError, PermissionError, FileNotFoundError, LookupError)) and not isinstance(error, KeyError):
        return safe_text(str(error), 300)
    if isinstance(error, (ValueError, TypeError, KeyError, IndexError)):
        return "Invalid provider output or action parameters."
    return type(error).__name__
