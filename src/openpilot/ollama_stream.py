import asyncio
import json
import time
from collections.abc import Callable

import httpx


class StreamFailure(RuntimeError):
    pass


async def chat_stream(client: httpx.AsyncClient, url: str, headers: dict, payload: dict, *,
                      connect: float, first: float, idle: float, total: float, emit: Callable) -> dict:
    start = time.monotonic()
    first_token = None
    content: list[str] = []
    calls = []
    metrics = {
        "context_bytes": sum(len(item["content"].encode()) for item in payload["messages"]),
        "image": any(item.get("images") for item in payload["messages"]),
    }
    emit("waiting", metrics)
    stage = "first response"
    try:
        async with asyncio.timeout(total):
            async with client.stream("POST", url, headers=headers, json=payload,
                                     timeout=httpx.Timeout(first, connect=connect)) as response:
                if not response.is_success:
                    await response.aread()
                    response.raise_for_status()
                lines = response.aiter_lines()
                received = False
                while True:
                    stage = "stream activity" if received else "first response"
                    wait = idle if received else max(0.01, first - (time.monotonic() - start))
                    try:
                        async with asyncio.timeout(wait):
                            line = await anext(lines)
                    except StopAsyncIteration:
                        raise StreamFailure("Ollama closed the stream before reporting completion.") from None
                    if not line:
                        continue
                    received = True
                    frame = json.loads(line)
                    if frame.get("error"):
                        raise StreamFailure("Ollama reported a failure during generation.")
                    message = frame.get("message") or {}
                    fragment = message.get("content") or ""
                    tool_calls = message.get("tool_calls") or []
                    if (fragment or tool_calls) and first_token is None:
                        first_token = time.monotonic() - start
                        emit("generating", {"ttft_seconds": first_token})
                    content.append(fragment)
                    calls.extend(tool_calls)
                    if frame.get("done") is True:
                        frame["message"] = {"content": "".join(content), "tool_calls": calls}
                        emit("complete", {
                            **metrics, "input_tokens": frame.get("prompt_eval_count"),
                            "output_tokens": frame.get("eval_count"),
                            "elapsed_seconds": time.monotonic() - start, "ttft_seconds": first_token,
                            "load_seconds": frame["load_duration"] / 1e9 if "load_duration" in frame else None,
                        })
                        return frame
    except (TimeoutError, httpx.ReadTimeout):
        raise StreamFailure(f"Ollama timed out waiting for {stage}.") from None
    except json.JSONDecodeError:
        raise StreamFailure("Ollama returned invalid streaming data.") from None
