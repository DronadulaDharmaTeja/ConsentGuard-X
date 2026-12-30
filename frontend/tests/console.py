"""Local browser integration check. Run from the project root with services and Ollama up."""
import secrets
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

base = "http://127.0.0.1:5173"
Path(".local").mkdir(exist_ok=True)


def start(stack, command, url, cwd="."):
    proc = subprocess.Popen(command, cwd=cwd, stdout=subprocess.DEVNULL)
    stack.callback(proc.wait, timeout=10)
    stack.callback(proc.terminate)
    with httpx.Client(trust_env=False) as client:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError("Local server failed to start")
            try:
                if client.get(url).is_success:
                    return
            except httpx.TransportError:
                pass
            time.sleep(.15)
    raise RuntimeError("Local server unavailable")


def check(page):
    page.set_default_timeout(9000)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on("response", lambda res: print(res.status, res.url) if res.status >= 400 else None)
    button = lambda name: page.get_by_role("button", name=name, exact=True)
    page.goto(base)
    button("Create account").wait_for()
    page.screenshot(path=".local/login.png")
    button("Create account").click()
    page.fill("[name=login]", "ui"+secrets.token_hex(6))
    page.fill("[name=password]", secrets.token_urlsafe(24))
    button("Create account").click()
    page.get_by_text("Live", exact=True).wait_for()
    button("New agent").wait_for()
    page.screenshot(path=".local/dashboard.png")
    page.reload()
    button("New agent").click()
    page.get_by_label("Agent name").fill("Sample reader")
    page.get_by_placeholder("Resource name").fill("Sample document")
    button("Add resource").click()
    page.get_by_label("Documents · read").check()
    button("Create agent").click()
    page.get_by_label("Purpose").fill("Read the local document metadata")
    button("Request approval").click()
    page.locator(".line").filter(has_text="pending").first.click(timeout=35000)
    button("Approve once").click()
    page.locator(".line").filter(has_text="approved").first.click()
    button("Run approved action").click()
    page.locator("dialog").get_by_text("Action completed", exact=True).wait_for()
    page.locator("dialog").get_by_text("Sample document · Version 1").wait_for()
    button("Close").click()
    page.locator('a[href="#privacy"]').click()
    page.locator("textarea").fill("test@example.org")
    button("mask").click()
    page.get_by_text("Classification · Personal").wait_for()
    assert "test@example.org" not in page.locator(".sample").inner_text()
    page.locator('a[href="#audit"]').click()
    button("Verify audit chain").click()
    page.get_by_text("Audit chain verified").wait_for()
    page.get_by_text("All events have checkpoints.", exact=False).wait_for()
    button("Export Excel").click()
    with page.expect_download() as generated:
        button("Download .xlsx").click()
    assert generated.value.suggested_filename.endswith(".xlsx")
    assert generated.value.failure() is None
    button("Done").click()
    page.get_by_text("Audit export generated", exact=True).wait_for()
    for route in ["websites","messages","memory","alerts","risk","settings","dashboard"]:
        page.locator('a[href="#'+route+'"]').click()
        page.locator(".panel").first.wait_for()
        page.wait_for_timeout(250)
        assert not page.locator(".error").count(), route
    button("Toggle theme").click()
    page.set_viewport_size({"width":390,"height":844})
    button("Menu").wait_for()
    page.wait_for_timeout(500)
    page.screenshot(path=".local/mobile.png")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    button("Menu").click()
    button("Sign out").click()
    button("Sign in").wait_for()
    assert not errors, errors
    print("Browser workflow passed")


with ExitStack() as stack:
    start(stack,[sys.executable,"-m","uvicorn","app.main:app","--app-dir","backend",
                 "--host","127.0.0.1","--port","8000"],"http://127.0.0.1:8000/openapi.json")
    start(stack,["node","node_modules/vite/bin/vite.js"],base,"frontend")
    browser = stack.enter_context(sync_playwright()).chromium.launch(channel="msedge")
    page = browser.new_page()
    try:
        check(page)
    except Exception:
        print(page.locator("body").inner_text()[-550:])
        raise
    finally:
        browser.close()



