import asyncio
from functools import partial

import pytest
from playwright.async_api import Error as PlaywrightError

from openpilot.browser import Browser
from openpilot.service import Service


async def serve_page(reader, writer):
    try:
        await reader.readuntil(b"\r\n\r\n")
        body = b"<title>Browser demo</title><button>Continue</button>"
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"
                     b"Set-Cookie: demo=saved; Max-Age=3600; Path=/\r\n\r\n" + body)
        await writer.drain()
    except (ConnectionError, asyncio.IncompleteReadError):
        pass
    finally:
        writer.close()


async def start(browser):
    try:
        await browser.start()
    except PlaywrightError as error:
        if "Executable doesn't exist" in str(error):
            pytest.skip("Playwright Chromium is unavailable")
        raise


@pytest.mark.browser
async def test_manual_browsing_handoff_and_persistent_profile(tmp_path):
    first = await asyncio.start_server(serve_page, "127.0.0.1", 0)
    second = await asyncio.start_server(serve_page, "127.0.0.1", 0)
    first_url = f"http://127.0.0.1:{first.sockets[0].getsockname()[1]}/"
    second_url = f"http://127.0.0.1:{second.sockets[0].getsockname()[1]}/"
    browser = Browser(first_url, headless=True, profile=tmp_path / "profile")

    async with first, second:
        try:
            await start(browser)
            assert await browser.open_for_user(first_url) is None
            other_tab = await browser.context.new_page()
            await other_tab.goto(second_url + "?secret=not-shown")
            tabs = browser.user_tabs()
            selected = next(tab for tab in tabs if tab["url"] == second_url)
            assert not selected["selected"]
            await browser.select_tab(selected["id"])
            browser.controlled = True
            assert (await browser.snapshot())["title"] == "Browser demo"
            with pytest.raises(PlaywrightError):
                await other_tab.goto(first_url)
        finally:
            await browser.close()

        reopened = Browser(first_url, headless=True, profile=tmp_path / "profile")
        try:
            await start(reopened)
            cookies = await reopened.context.cookies(first_url)
            assert any(cookie["name"] == "demo" and cookie["value"] == "saved" for cookie in cookies)
            second.close()
            await second.wait_closed()
            assert await reopened.open_for_user(second_url)
            assert reopened.connected, "A navigation failure should leave the browser available"
            assert await reopened.open_for_user(first_url) is None
        finally:
            await reopened.close()


@pytest.mark.browser
async def test_natural_browser_request_without_a_provider(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENPILOT_HOME", str(tmp_path))
    monkeypatch.setattr("openpilot.service.Browser", partial(Browser, headless=True))
    server = await asyncio.start_server(serve_page, "127.0.0.1", 0)
    service = Service(lambda *_: None)
    async with server:
        try:
            try:
                reply = await service.call("objective.submit", {"objective": "Apri il browser"})
            except PlaywrightError as error:
                if "Executable doesn't exist" in str(error):
                    pytest.skip("Playwright Chromium is unavailable")
                raise
            assert reply["handled"] == "browser"
            assert reply["scope"]["browser_url"] is None
            assert service.browser.connected
            url = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}/"
            reply = await service.call("objective.submit", {"objective": f"Visita {url}"})
            assert reply["scope"]["browser_url"] == url
            assert reply["browser_warning"] is None
            assert (await service.call("context.get", {}))["title"] == "Browser demo"
            assert service.agent is None
        finally:
            await service.close()
