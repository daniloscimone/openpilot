import asyncio
import base64
import hashlib
import json
from dataclasses import dataclass

import httpx
import keyring

from .config import ProviderConfig
from .ollama_stream import chat_stream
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
    def __init__(self):
        super().__init__("Ollama reported that structured output is unavailable.")


class InvalidModelResponse(RuntimeError):
    pass


class ProviderHTTPError(RuntimeError):
    def __init__(self, provider: str, status: int, retry_after: str | None):
        self.status = status
        self.retryable = status in {429, 500, 502, 503, 504}
        self.delay = min(12.0, float(retry_after)) if retry_after and retry_after.isdecimal() else 0.5
        explanation = {
            400: "The provider rejected request parameters.",
            401: "Check the API credential.",
            403: "The account cannot access this model or endpoint.",
            404: "Check the installed model ID and endpoint.",
            429: "The provider rate limit was reached.",
            500: "The inference server returned an internal error.",
            501: "The inference server does not implement the requested operation.",
        }.get(status, "")
        super().__init__(f"{provider} returned HTTP {status}. {explanation}".strip())


class Provider:
    def __init__(self, config: ProviderConfig, *, runtime: dict | None = None):
        self.config = config
        self.runtime = runtime or {}
        self._ollama_prompt_json = False
        self._ollama_capabilities: set[str] = set()
        self._unsupported_tools: set[str] = set()
        self.last_format = ""
        self.last_metrics: dict = {}

    def reject_action_tools(self) -> None:
        self._unsupported_tools.add("action")

    def report(self, phase: str, data: dict) -> None:
        if phase == "complete":
            self.last_metrics = data
        if emit := self.runtime.get("emit"):
            emit("model.request", {"phase": phase, "provider": self.config.provider,
                                   "model": self.config.model, **data})

    async def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        config = self.config
        if not config.base_url:
            raise ValueError("Configure a provider endpoint.")
        try:
            secret = await asyncio.to_thread(credential, config)
            headers = {"Authorization": f"Bearer {secret}"} if secret else {}
            if config.provider == "anthropic":
                headers = {"x-api-key": secret, "anthropic-version": "2023-06-01"}
            if config.provider == "gemini":
                headers = {"x-goog-api-key": secret}
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(config.timeout, connect=min(8.0, config.timeout)),
                trust_env=False, follow_redirects=False,
            ) as client:
                if config.provider == "ollama" and payload and payload.get("stream") is True and path == "/api/chat":
                    return await chat_stream(client, config.base_url + path, headers, payload,
                                             connect=min(8.0, config.timeout), first=config.timeout,
                                             idle=min(45.0, config.timeout), total=config.timeout + 60,
                                             emit=self.report)
                async with asyncio.timeout(config.timeout):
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
            raise ProviderHTTPError(config.provider, error.response.status_code,
                                    error.response.headers.get("Retry-After")) from None
        except httpx.ConnectError:
            raise RuntimeError(f"Could not connect to {config.provider}. Check that its endpoint is running.") from None
        except (httpx.ReadTimeout, httpx.ConnectTimeout):
            raise RuntimeError(f"{config.provider} timed out while connecting or waiting for a reply.") from None
        except httpx.RequestError as error:
            raise RuntimeError(f"{config.provider} request failed ({type(error).__name__}).") from None

    async def models(self) -> list[str]:
        path = "/api/tags" if self.config.provider == "ollama" else "/models"
        data = await self._request("GET", path)
        values = data.get("data") or data.get("models") or []
        return [str(item.get("id") or item.get("name", "")).removeprefix("models/") for item in values]

    async def chat(self, system: str, user: str, image: bytes | None = None,
                   *, schema: dict | None = None, fallback_token_limit: int | None = None,
                   fallback_instructions: str | None = None, prompt_json: bool = False) -> Reply:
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
                "model": config.model, "messages": messages, "stream": bool(self.runtime.get("ollama_stream")),
                "format": schema or "json",
                "options": {"temperature": temp, "num_predict": output,
                            "num_ctx": self.runtime.get("ollama_context", 8192)},
                "keep_alive": self.runtime.get("keep_alive", "5m"),
            }
            if "ollama_think" in self.runtime:
                payload["think"] = self.runtime["ollama_think"]
            if not (self._ollama_prompt_json or prompt_json):
                self.last_format = "schema" if schema else "json"
                try:
                    data = await self._request("POST", "/api/chat", payload)
                except _OllamaFormatUnavailable:
                    if config.model.casefold().endswith((":cloud", "-cloud")) or (await self.installed_model())["remote"]:
                        raise RuntimeError("Choose a local Ollama model for JSON compatibility mode.") from None
                    self._ollama_prompt_json = True
                    self.report("retrying", {"reason": "structured_output_unavailable"})
            if self._ollama_prompt_json or prompt_json:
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
                purpose = "action" if schema and "oneOf" in schema else "object"
                native_tool = bool(schema and self.runtime.get("ollama_tools") and "tools" in self._ollama_capabilities
                                   and purpose not in self._unsupported_tools and not prompt_json)
                if native_tool:
                    arguments = schema
                    if purpose == "action":
                        properties = {key: value for variant in schema["oneOf"]
                                      for key, value in variant["properties"].items() if key != "kind"}
                        properties["kind"] = {"enum": list(dict.fromkeys(
                            variant["properties"]["kind"]["const"] for variant in schema["oneOf"]
                        ))}
                        # The planner applies per-kind validation after the provider returns.
                        for key in ("element", "drop_element"):
                            if key in properties:
                                properties[key] = {"enum": sorted({
                                    ref for variant in schema["oneOf"]
                                    for ref in variant["properties"].get(key, {}).get("enum", [])
                                })}
                        arguments = {"type": "object", "properties": properties,
                                     "required": ["kind", "reason"], "additionalProperties": False}
                    payload["tools"] = [{"type": "function", "function": {
                        "name": "emit_result", "description": "Return the requested structured result.",
                        "parameters": arguments,
                    }}]
                self.last_format = "tool" if native_tool else "prompt_json"
                data = await self._request("POST", "/api/chat", payload)
                try:
                    message = data["message"]
                    calls = message.get("tool_calls") or []
                    if native_tool and calls:
                        function = calls[0].get("function") or {}
                        if len(calls) != 1 or function.get("name") != "emit_result" or not isinstance(
                            function.get("arguments"), dict,
                        ):
                            raise ValueError("The model returned an invalid result tool call.")
                        message["content"] = json.dumps(function["arguments"], ensure_ascii=False)
                    parse_object(message["content"])
                except (KeyError, ValueError, IndexError, TypeError):
                    if not native_tool:
                        raise InvalidModelResponse("The local model did not return a valid JSON object.") from None
                    self._unsupported_tools.add(purpose)
                    self.report("retrying", {"reason": "invalid_tool_response"})
                    payload.pop("tools")
                    self.last_format = "prompt_json"
                    data = await self._request("POST", "/api/chat", payload)
                    parse_object(data["message"]["content"])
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
        info = response.get("model_info") or {}
        architecture = info.get("general.architecture")
        self._ollama_capabilities = set(response.get("capabilities") or ())
        return {"model": self.config.model, "format": details.get("format"),
                "parameters": details.get("parameter_size"), "quantization": details.get("quantization_level"),
                "architecture": architecture, "parameter_count": info.get("general.parameter_count"),
                "context_window": info.get(f"{architecture}.context_length"),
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
