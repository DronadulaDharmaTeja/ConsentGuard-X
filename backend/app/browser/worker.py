"""An ephemeral offline renderer. No network continuation or script execution."""
import os
import sys
from playwright.sync_api import sync_playwright


def render_html(html):
    with sync_playwright() as pw:
        options = {"channel": "msedge"} if sys.platform == "win32" else {}
        # The browser process does not inherit the application's secrets.
        env = {k:v for k,v in os.environ.items() if k.upper() in {
            "PATH", "SYSTEMROOT", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA",
            "APPDATA", "HOME", "PROGRAMFILES", "PROGRAMFILES(X86)", "WINDIR"}}
        browser = pw.chromium.launch(**options, headless=True, chromium_sandbox=True,
            env=env, timeout=12000, args=["--disable-background-networking",
            "--disable-quic", "--host-resolver-rules=MAP * ~NOTFOUND"])
        try:
            ctx = browser.new_context(offline=True, java_script_enabled=False,
                accept_downloads=False, service_workers="block", permissions=[])
            ctx.set_default_timeout(5000)
            url = "https://render.invalid/"
            served = False

            def intercept(route):
                nonlocal served
                if not served and route.request.url == url and route.request.is_navigation_request():
                    served = True
                    route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html,
                        headers={"Content-Security-Policy":
                            "default-src 'none'; base-uri 'none'; form-action 'none'; sandbox",
                            "X-DNS-Prefetch-Control":"off"})
                else:
                    route.abort()

            ctx.route("**/*", intercept)
            page = ctx.new_page()
            page.goto(url, wait_until="domcontentloaded")
            result = page.locator("body").inner_text()
            if not served or page.url != url:
                raise ValueError("Unexpected navigation")
            return result
        finally:
            browser.close()

