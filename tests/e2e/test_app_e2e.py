"""Browser end-to-end tests of the Streamlit front end (Playwright).

These start the real app server, open it in a browser and use it the way a person
would: read the page, pick a preset, press buttons, switch tabs.

Run:  pytest -m e2e                            (Chromium from `playwright install`)
      pytest -m e2e --browser-channel chrome   (a local Google Chrome)
Set SAVE_SCREENSHOTS=docs/images to refresh the README screenshots.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import Page, expect  # noqa: E402

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = Path(__file__).parent / "artifacts"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def app_url():
    port = _free_port()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            str(ROOT / "app" / "streamlit_app.py"),
            "--server.headless",
            "true",
            "--server.port",
            str(port),
            "--server.address",
            "127.0.0.1",
            "--browser.gatherUsageStats",
            "false",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    url = f"http://127.0.0.1:{port}"
    for _ in range(120):
        try:
            urllib.request.urlopen(url + "/_stcore/health", timeout=1)
            break
        except OSError:
            time.sleep(0.5)
    else:
        proc.kill()
        raise RuntimeError("Streamlit server did not start")
    yield url
    proc.terminate()
    proc.wait(timeout=10)


def _shot(page: Page, name: str) -> None:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(ARTIFACTS / f"{name}.png"), full_page=True)
    target = os.environ.get("SAVE_SCREENSHOTS")
    if target:
        (ROOT / target).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(ROOT / target / f"app_{name}.png"), full_page=False)


def _wait_idle(page: Page) -> None:
    """Wait until Streamlit has finished rerunning the script."""
    page.wait_for_timeout(300)
    expect(page.get_by_test_id("stStatusWidget")).to_have_count(0, timeout=120_000)


def _select(page: Page, label: str, option: str) -> None:
    box = page.get_by_role("combobox", name=label)
    box.scroll_into_view_if_needed()
    box.click()
    page.keyboard.type(option)
    page.get_by_role("option", name=option, exact=True).click()
    _wait_idle(page)


def _tab(page: Page, name: str) -> None:
    page.get_by_role("tab", name=name).click()
    _wait_idle(page)


@pytest.fixture
def app(page: Page, app_url: str) -> Page:
    page.set_viewport_size({"width": 1500, "height": 950})
    page.goto(app_url)
    expect(page.get_by_role("heading", name="EUV Collector Simulator")).to_be_visible(
        timeout=60_000
    )
    _wait_idle(page)
    return page


def test_overview(app: Page):
    expect(app.get_by_text("Ideal Mo/Si peak R")).to_be_visible(timeout=60_000)
    expect(app.get_by_text("73.0 %")).to_be_visible()
    expect(app.locator("[data-testid='stImage'] img").first).to_be_visible()
    _shot(app, "overview")


def test_multilayer_designer(app: Page):
    _tab(app, "Multilayer designer")
    expect(app.get_by_text("Optimal period d")).to_be_visible(timeout=60_000)
    expect(app.get_by_text("70.16 %")).to_be_visible(timeout=60_000)
    app.get_by_text("ideal", exact=True).first.click()
    _wait_idle(app)
    expect(app.get_by_text("72.98 %")).to_be_visible(timeout=60_000)
    _shot(app, "multilayer")


def test_angle_map_grading(app: Page):
    _tab(app, "Angle map")
    expect(app.get_by_text("fixed period).", exact=False)).to_be_visible(timeout=120_000)
    app.get_by_text("Graded period d(θ)").click()
    _wait_idle(app)
    expect(app.get_by_text("(graded).", exact=False)).to_be_visible(timeout=120_000)
    _shot(app, "angle_map")


def test_collector_trace(app: Page):
    _tab(app, "Collector trace")
    expect(app.get_by_text("Set the geometry and press", exact=False)).to_be_visible()
    app.get_by_role("button", name="Trace collector").click()
    _wait_idle(app)
    expect(app.get_by_text("In-band CE (2π)")).to_be_visible(timeout=180_000)
    expect(app.get_by_text("Budget closure", exact=True)).to_be_visible()
    _shot(app, "trace")
    app.get_by_role("tab", name="Power budget").click()
    _wait_idle(app)
    expect(app.get_by_role("tab", name="Downloads")).to_be_visible()


def test_validation_and_theory(app: Page):
    _tab(app, "Validation")
    app.get_by_role("button", name="Run validation suite").click()
    _wait_idle(app)
    expect(app.get_by_text("Checks passed")).to_be_visible(timeout=180_000)
    expect(app.get_by_text("❌ fail")).to_have_count(0)
    _shot(app, "validation")
    _tab(app, "Theory")
    expect(app.locator(".katex").first).to_be_visible()
    _shot(app, "theory")


def test_data_tab(app: Page):
    _tab(app, "Data")
    expect(app.get_by_role("button", name="Download CSV")).to_be_visible(timeout=60_000)
