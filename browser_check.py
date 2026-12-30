"""Optional headless smoke with a private loopback server and installed Edge."""

import logging
from contextlib import ExitStack
from pathlib import Path
from threading import Thread

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

import analysis
import app

logging.getLogger("werkzeug").setLevel(logging.ERROR)


def smoke(preview=None):
    import re

    if preview and not re.fullmatch(
        r"https://sleep-health-v2-preview(?:-[a-z0-9]+)?\.onrender\.com", preview
    ):
        raise ValueError("Expected isolated Render preview origin")
    Path("artifacts").mkdir(exist_ok=True)
    with ExitStack() as cleanup, sync_playwright() as p:
        if not preview:
            server = cleanup.enter_context(make_server("127.0.0.1", 0, app.server, threaded=True))
            Thread(target=server.serve_forever, daemon=True).start()
            cleanup.callback(server.shutdown)
        origin = preview or f"http://127.0.0.1:{server.server_port}"
        output = Path("artifacts/preview" if preview else "artifacts")
        output.mkdir(exist_ok=True)
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.on("pageerror", lambda err: print("JS error", str(err)[:160]))
        page.on("requestfailed", lambda req: print("Failed", req.url.split("?")[0][:100]))
        response = page.request.get(origin + "/health", timeout=120000, max_redirects=0)
        if response.status != 200 or response.text().strip() != "ready":
            raise RuntimeError("Preview health failed")
        page.goto(origin)
        if page.url != origin + "/":
            raise RuntimeError("Unexpected redirect")
        expect(
            page.get_by_text("Local snapshot " + analysis.fingerprint()[:12], exact=False)
        ).to_be_visible()
        expect(page.locator("#stats")).to_contain_text("14 of 14", timeout=20000)
        for index, name in enumerate(app.pages):
            page.get_by_text(name, exact=True).first.click()
            panel = page.locator(f"#page{index}")
            expect(panel).to_be_visible()
            if index == 1:
                expect(panel.locator(".choroplethlayer path").first).to_be_visible(timeout=15000)
                with page.expect_download() as download:
                    page.locator("#export").click()
                assert download.value.suggested_filename == "county_sleep_MA.csv"
            if index == 2:
                page.locator("#metric").click()
                page.get_by_text("Median household income ($)", exact=True).first.click()
                expect(panel.locator(".gtitle")).to_contain_text("-0.69")
            if index == 3:
                expect(panel.locator(".point").first).to_be_visible()
            if index == 4:
                page.locator("#budget").fill("12345")
                expect(page.locator("#scenario")).to_contain_text("$2,345.00")
            panel.screenshot(path=str(output / f"page{index}.png"))
            print("Rendered", name)
        page.locator("#national").click()
        expect(page.locator("#stats")).to_contain_text("3,143 of 3,144", timeout=15000)
        expect(page.locator("#review-count")).to_contain_text("26 also")
        with page.expect_download() as download:
            page.locator("#review-export").click()
        assert len(download.value.path().read_text().splitlines()) == 27
        page.get_by_text(app.pages[1], exact=True).first.click()
        expect(page.locator("#map .choroplethlayer path")).to_have_count(3144, timeout=20000)
        page.locator("#map").screenshot(path=str(output / "national.png"))
        print("National coverage and export verified")
        page.set_viewport_size({"width": 390, "height": 844})
        page.get_by_text(app.pages[0], exact=True).first.click()
        expect(page.locator("#page0")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.wait_for_function(
            """() => {
            const plot = document.querySelector('#distribution .main-svg');
            return plot && plot.getBoundingClientRect().width > 0 &&
                   plot.getBoundingClientRect().right <= window.innerWidth;
        }""",
            timeout=5000,
        )
        page.screenshot(path=str(output / "mobile.png"), full_page=True)
        browser.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--preview")
    smoke(parser.parse_args().preview)
