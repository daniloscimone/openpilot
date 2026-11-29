import asyncio

import httpx
import pytest

from openpilot.ollama_stream import chat_stream


async def test_ndjson_metrics_and_cancellation():
    waiting = asyncio.Event()
    closed = asyncio.Event()

    class BlocksAfterToken(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"message":{"content":"{"},"done":false}\n'
            waiting.set()
            await asyncio.Event().wait()

        async def aclose(self):
            closed.set()

    def respond(request):
        return httpx.Response(200, stream=BlocksAfterToken())

    events = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        task = asyncio.create_task(chat_stream(
            client, "http://localhost/api/chat", {}, {"messages": [{"content": "task"}]},
            connect=1, first=60, idle=60, total=120, emit=lambda *args: events.append(args),
        ))
        await asyncio.wait_for(waiting.wait(), 2)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert closed.is_set()
    assert [event[0] for event in events] == ["waiting", "generating"]


async def test_ndjson_counts_are_provider_reported():
    def respond(request):
        return httpx.Response(200, content=(b'{"message":{"content":"Hello"},"done":false}\n'
                                            b'{"done":true,"prompt_eval_count":42,"eval_count":7}\n'))
    data = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        reply = await chat_stream(client, "http://localhost/api/chat", {}, {"messages": [{"content": "task"}]},
                                  connect=1, first=2, idle=1, total=3, emit=lambda *args: data.append(args))
    assert reply["message"]["content"] == "Hello"
    assert data[-1][1]["input_tokens"] == 42 and data[-1][1]["output_tokens"] == 7
    assert data[-1][1]["ttft_seconds"] >= 0
