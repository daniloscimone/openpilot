import asyncio

import pytest
from playwright.async_api import Error as PlaywrightError

from openpilot.browser import Browser


@pytest.mark.browser
@pytest.mark.parametrize("close_target", ["app", "browser"])
async def test_shutdown_with_request_in_flight(close_target, caplog):
    request_started = asyncio.Event()
    release_request = asyncio.Event()
    request_finished = asyncio.Event()
    route_finished = asyncio.Event()

    class ObservedBrowser(Browser):
        async def route(self, route):
            try:
                await super().route(route)
            finally:
                if route.request.url.endswith("/slow"):
                    route_finished.set()

    async def serve(reader, writer):
        slow = False
        try:
            headers = await reader.readuntil(b"\r\n\r\n")
            slow = headers.startswith(b"GET /slow ")
            if slow:
                request_started.set()
                await release_request.wait()
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK")
            await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()
            if slow:
                request_finished.set()

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    browser = ObservedBrowser(f"http://127.0.0.1:{port}", headless=True)
    async with server:
        try:
            try:
                await browser.start()
            except PlaywrightError as error:
                if "Executable doesn't exist" in str(error):
                    pytest.skip("Playwright Chromium is unavailable")
                raise
            await browser.page.evaluate("() => { void fetch('/slow').catch(() => {}); }")
            await asyncio.wait_for(request_started.wait(), 3)
            if close_target == "browser":
                await browser.browser.close()
                with pytest.raises(LookupError, match="browser window was closed"):
                    await browser.snapshot()
            else:
                await asyncio.wait_for(browser.close(), 3)
            await asyncio.wait_for(route_finished.wait(), 3)
        finally:
            release_request.set()
            if request_started.is_set():
                await asyncio.wait_for(request_finished.wait(), 3)
            await browser.close()

    assert "while running route callback" not in caplog.text
