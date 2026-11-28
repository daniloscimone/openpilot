import asyncio
import json
import sys

from .providers import provider_error
from .service import Service

VERSION = 1
LIMIT = 262144
ATTACHMENT_LIMIT = 23 * 1024 * 1024


async def serve() -> None:
    def write(message: dict) -> None:
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "version": VERSION, **message}, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    service = Service(lambda event, data: write({"method": event, "params": data}))

    async def handle(raw: bytes) -> None:
        ident = None
        try:
            request = json.loads(raw)
            if not isinstance(request, dict):
                raise ValueError("Invalid request.")
            ident = request.get("id")
            if (
                request.get("jsonrpc") != "2.0" or request.get("version") != VERSION
                or type(ident) not in (int, str) or not isinstance(request.get("method"), str)
                or not isinstance(request.get("params", {}), dict)
            ):
                raise ValueError("Invalid protocol request.")
            if len(raw) > LIMIT and request["method"] != "attachments.add":
                raise ValueError("Request is too large.")
            result = await service.call(request["method"], request.get("params", {}))
            write({"id": ident, "result": result})
        except Exception as error:
            write({"id": ident, "error": {"code": -32000, "message": provider_error(error)}})

    requests: set[asyncio.Task] = set()
    try:
        while raw := await asyncio.to_thread(sys.stdin.buffer.readline, ATTACHMENT_LIMIT + 1):
            if len(raw) > ATTACHMENT_LIMIT:
                write({"id": None, "error": {"code": -32600, "message": "Request is too large."}})
                break
            if len(requests) >= 20:
                ident = None
                method = None
                if len(raw) <= LIMIT:
                    try:
                        message = json.loads(raw)
                        if isinstance(message, dict):
                            value = message.get("id")
                            ident = value if type(value) in (int, str) else None
                            method = message.get("method")
                    except ValueError:
                        pass
                if method not in ("agent.stop", "agent.status", "agent.approve") or len(requests) >= 24:
                    write({"id": ident, "error": {"code": -32001, "message": "Too many concurrent requests."}})
                    continue
            request = asyncio.create_task(handle(raw))
            requests.add(request)
            request.add_done_callback(requests.discard)
    finally:
        for request in requests:
            request.cancel()
        await asyncio.gather(*requests, return_exceptions=True)
        await service.close()


def main() -> None:
    asyncio.run(serve())


if __name__ == "__main__":
    main()
