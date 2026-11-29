#!/usr/bin/env python3
"""Run the same loopback browser workloads with an installed Ollama model."""
import argparse
import asyncio
import json
import os
import statistics
import tempfile
import time
from functools import partial
from urllib.parse import parse_qs, urlsplit

import openpilot.service as service_module
from openpilot import __version__
from openpilot.browser import Browser
from openpilot.computer import ComputerService
from openpilot.config import ProviderConfig, Settings
from openpilot.providers import Provider


async def fixture(reader, writer):
    try:
        request = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 5)
        url = urlsplit(request.split()[1].decode())
        if url.path == "/contact" and parse_qs(url.query).get("name") == ["Ada"]:
            body = "<title>Form received</title><main><h1>Form received</h1><p>Contact name: Ada</p></main>"
        elif url.path == "/contact":
            body = ('<title>Contact demo</title><main><form><label>Name<input name="name"></label>'
                    '<button>Send contact form</button></form></main>')
        else:
            body = ("<title>Local information page</title><main><h1>Local information</h1>"
                    "<p>Project coordinator: Ada.</p><a href='/contact'>Contact form</a></main>")
        raw = body.encode()
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
                     + f"Content-Length: {len(raw)}\r\n\r\n".encode() + raw)
        await writer.drain()
    except (asyncio.IncompleteReadError, TimeoutError, ConnectionError):
        pass
    finally:
        writer.close()


async def measure(args):
    config = ProviderConfig(model=args.model, endpoint=args.endpoint)
    if not config.local or (await Provider(config).installed_model())["remote"]:
        raise PermissionError("The benchmark requires locally installed Ollama weights.")
    service_module.Browser = partial(Browser, headless=True)
    samples = []
    original = Provider._request
    requests: list[dict] = []
    failures = 0

    async def capture(self, method, path, payload=None):
        nonlocal failures
        start = time.monotonic()
        try:
            response = await original(self, method, path, payload)
        except RuntimeError:
            if path == "/api/chat":
                failures += 1
            raise
        if path == "/api/chat":
            requests.append({
                "seconds": time.monotonic() - start, "input": response.get("prompt_eval_count"),
                "output": response.get("eval_count"), "image": any(
                    item.get("images") for item in payload["messages"]
                ), "ttft": getattr(self, "last_metrics", {}).get("ttft_seconds") if payload["stream"] else None,
            })
        return response

    Provider._request = capture
    server = await asyncio.start_server(fixture, "127.0.0.1", 0)
    async with server:
        origin = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
        tasks = {
            "bare": (origin.removeprefix("http://"), None),
            "read": (f"Apri il browser su {origin} e dimmi chi è il coordinatore.", "Ada"),
            "form": (f"Open the browser at {origin}/contact and enter Ada in the Name field, click Send contact form, "
                     "and report the visible result.", "Form received"),
        }
        for label in args.case or tasks:
            objective, evidence = tasks[label]
            requests.clear()
            failures = 0
            start = time.monotonic()
            with tempfile.TemporaryDirectory(prefix="openpilot-benchmark-") as home:
                os.environ["OPENPILOT_HOME"] = home
                retry_events = []

                def event(name, data):
                    if name == "agent.state" and data["state"] == "RECOVERING":
                        retry_events.append(name)

                service = ComputerService(event, settings=Settings(reasoning=config, max_actions=10, max_duration=240))
                try:
                    result = await service.call("objective.submit", {"objective": objective})
                    if result.get("handled"):
                        handled = result.get("handled") == "browser" and not result.get("browser_warning")
                        ok = bool(handled and service.browser and service.browser.page.url.startswith(origin))
                        state = "OPENED" if ok else "BLOCKED"
                        actions = 0
                    else:
                        await service.task
                        state = str(service.agent.state)
                        actions = service.agent.actions
                        ok = state == "COMPLETED" and evidence.casefold() in service.agent.report.casefold()
                except (RuntimeError, LookupError, PermissionError) as error:
                    ok, state, actions = False, type(error).__name__, 0
                finally:
                    await service.close()
            first_tokens = [item["ttft"] for item in requests if item["ttft"] is not None]
            samples.append({
                "case": label, "verified": ok, "state": state, "actions": actions,
                "elapsed_seconds": round(time.monotonic() - start, 3), "model_calls": len(requests),
                "action_retries": len(retry_events), "provider_errors": failures,
                "avg_model_seconds": statistics.mean(item["seconds"] for item in requests) if requests else None,
                "avg_ttft_seconds": statistics.mean(first_tokens) if first_tokens else None,
                "input_tokens": [item["input"] for item in requests],
                "output_tokens": [item["output"] for item in requests],
                "image_requests": sum(item["image"] for item in requests),
            })
            print(json.dumps({"version": __version__, "model": args.model, **samples[-1]}), flush=True)
    return int(not all(item["verified"] for item in samples))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", help="An installed Ollama model tag")
    parser.add_argument("--endpoint", default="")
    parser.add_argument("--case", choices=("bare", "read", "form"), action="append")
    return asyncio.run(measure(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
