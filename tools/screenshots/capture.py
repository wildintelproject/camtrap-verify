"""The web manual's screenshots, taken from the built frontend and a real backend that runs on the
bundled sample data (examples/) — no real folders, sessions or accounts: the backend keeps its
settings and sessions in a temporary folder.

    uv run cli docs screenshots          # builds the frontend first
    uv run python tools/screenshots/capture.py [NAME …]   # only these

Needs Playwright (the dev group) and Chrome/Chromium: the system's, if found, else Playwright's own
(`uv run playwright install chromium`). Writes docs/img/screenshots/NAME.png.
The steps depend on one another (the gallery needs a session), so every run goes through all of
them and only saves the pictures asked for."""
from __future__ import annotations

import functools
import http.server
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import Locator, Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
DIST = ROOT / "frontend" / "dist"
OUT = ROOT / "docs" / "img" / "screenshots"
EXAMPLES = ROOT / "examples"
VIEWPORT = {"width": 1100, "height": 800}
SYSTEM_CHROME = ("google-chrome", "chromium", "chromium-browser", "chrome")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextmanager
def backend(work: Path) -> Iterator[int]:
    """The real backend, with its settings and sessions in `work`."""
    port = _free_port()
    env = {**os.environ, "CAMTRAP_APP_DIR": str(work / "app"), "CAMTRAP_DEFAULT_OUTPUT_DIR": str(work / "sessions")}
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "camtrap_verify.web.main:app", "--port", str(port)],
        cwd=ROOT / "src", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=1)
                break
            except OSError:
                time.sleep(0.5)
        else:
            raise RuntimeError("the backend did not start")
        yield port
    finally:
        proc.terminate()
        proc.wait(timeout=15)


@contextmanager
def frontend() -> Iterator[int]:
    """The built frontend (frontend/dist) on a port of its own."""
    if not (DIST / "index.html").exists():
        raise SystemExit("frontend/dist is missing: build the frontend first (uv run cli frontend build).")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args: object) -> None:
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(DIST)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()


class Shots:
    def __init__(self, page: Page, names: list[str]) -> None:
        self.page, self.names = page, names
        OUT.mkdir(parents=True, exist_ok=True)

    def save(self, name: str, *, window: bool = False) -> None:
        """The whole page — or, for what covers the window (the large view), only the window."""
        if self.names and name not in self.names:
            return
        self.page.wait_for_timeout(400)
        self.page.screenshot(path=OUT / f"{name}.png", full_page=not window)
        print(f"  {name}.png")


def button(page: Page, name: str) -> Locator:
    return page.get_by_role("button", name=re.compile(name))


def trapper_form(page: Page, shots: Shots) -> None:
    """The Trapper form, filled with made-up values and the self-signed switch on; then back to the sources.
    Nothing is sent: the picture is taken before Test connection."""
    page.get_by_text("Trapper instance").click()
    page.get_by_placeholder("https://trapper.example.com").fill("https://trapper.example.org")
    page.get_by_placeholder("username").fill("volunteer")
    page.locator('input[type="password"]').fill("not-a-real-password")
    page.get_by_role("switch", name=re.compile("self-signed")).click()
    shots.save("setup-step1-trapper")
    button(page, "Back").click()
    expect(page.get_by_text("Local filesystem")).to_be_visible()


def settings_pages(page: Page, shots: Shots) -> None:
    """The settings page, General and Trapper, from the header; then back to the welcome page by the logo."""
    page.get_by_role("button", name="Settings").click()
    expect(page.get_by_role("heading", name="General", exact=True)).to_be_visible()
    page.wait_for_timeout(600)
    page.get_by_role("radio", name="Expert").click()          # Expert shows the activity log
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("region", name="Activity log")).to_be_visible()
    shots.save("settings-general")
    page.get_by_role("button", name="Sources").click()
    page.get_by_role("textbox", name="Trapper URL").fill("https://trapper.example.org")
    page.get_by_role("textbox", name="Username").fill("volunteer")
    shots.save("settings-sources")
    page.get_by_role("button", name="Defaults").click()
    expect(page.get_by_role("region", name="Sampling")).to_be_visible()
    shots.save("settings-defaults")
    page.get_by_role("button", name="Save", exact=True).click()          # nothing pending: the Backup page warns of unsaved changes
    expect(page.get_by_role("button", name="Save", exact=True)).to_be_disabled()
    page.get_by_role("button", name="Config").click()
    expect(page.get_by_text("In use")).to_be_visible()
    shots.save("settings-config")
    page.get_by_role("button", name="Backup", exact=True).click()
    expect(page.get_by_role("heading", name="Backup", exact=True)).to_be_visible()
    page.get_by_role("checkbox", name="Include the review of the recent sessions").check()
    shots.save("settings-backup")
    page.get_by_role("button", name="Go to the welcome page").click()
    expect(button(page, "Start verifying")).to_be_visible()


def walk(page: Page, shots: Shots, data: Path) -> None:
    """From the welcome screen to a verified session."""
    expect(button(page, "Start verifying")).to_be_visible()
    shots.save("welcome")
    settings_pages(page, shots)
    button(page, "Start verifying").click()
    shots.save("setup-step1-source")
    trapper_form(page, shots)
    page.get_by_text("Local filesystem").click()
    shots.save("setup-step1-format")
    page.get_by_text("CamtrapDP directory").click()
    page.get_by_placeholder("/path/to/camtrap_dp").fill(str(data / "camtrap_dp"))
    page.get_by_placeholder("/path/to/images").fill(str(data / "images"))
    page.wait_for_timeout(1200)
    shots.save("setup-step1-directory")
    button(page, r"^Next").click()
    page.get_by_role("checkbox").first.wait_for()          # the folder is read first
    shots.save("setup-step2-species")
    page.get_by_role("checkbox").first.check()
    button(page, r"^Next").click()
    page.locator("input[type=date]").first.wait_for()
    shots.save("setup-step3-period")
    button(page, r"^Next").click()
    page.get_by_placeholder(re.compile("Doñana")).wait_for()
    shots.save("setup-step4-sampling")
    page.get_by_placeholder(re.compile("Doñana")).fill("Example")
    button(page, r"^Next").click()
    page.get_by_role("note").wait_for()
    shots.save("setup-step5-review")
    button(page, "Start verification").click()
    page.wait_for_timeout(2500)
    shots.save("species-index")
    for n, species in enumerate(("Cervus elaphus", "Sus scrofa", "Vulpes vulpes")):
        page.get_by_text(species).first.click()
        expect(button(page, "Finish round")).to_be_visible()
        if n == 0:
            shots.save("gallery-overview")
            button(page, "Review in large view").click()
            page.wait_for_timeout(1200)
            shots.save("gallery-lightbox", window=True)
            page.keyboard.press("Escape")
            page.wait_for_timeout(500)
        for _ in range(10):                                   # every location of the round
            button(page, "Confirm all in this location").click()
            nxt = page.get_by_role("button", name=re.compile(r"^Next location: "))
            if not nxt.count():
                break
            nxt.click()
            page.wait_for_timeout(400)
        if n == 0:
            shots.save("gallery-completed")
        button(page, "Finish round").click()
        page.wait_for_timeout(1500)
    shots.save("species-index-done")
    button(page, "See results").click()
    page.wait_for_timeout(3000)
    shots.save("results")


def main(names: list[str]) -> None:
    work = Path(tempfile.gettempdir()) / "camtrap_verify_example"      # a path that says nothing about the user
    shutil.rmtree(work, ignore_errors=True)
    data = work / "data"
    shutil.copytree(EXAMPLES / "camtrap_dp_with_datapackage", data / "camtrap_dp")
    shutil.copytree(EXAMPLES / "images", data / "images")
    try:
        with backend(work) as api_port, frontend() as web_port, sync_playwright() as pw:
            chrome = next((p for p in map(shutil.which, SYSTEM_CHROME) if p), None)
            browser = pw.chromium.launch(**({"executable_path": chrome} if chrome else {}))
            context = browser.new_context(viewport=VIEWPORT, locale="en-US")
            # the frontend asks /api of its own origin: hand those to the backend
            context.route("**/api/**", lambda r: r.continue_(url=r.request.url.replace(f":{web_port}/", f":{api_port}/")))
            page = context.new_page()
            page.set_default_timeout(15000)
            page.goto(f"http://127.0.0.1:{web_port}/")
            walk(page, Shots(page, names), data)
            browser.close()
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1:])
