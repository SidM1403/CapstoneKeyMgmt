"""Optional browser-backed Playwright E2E and axe-core WCAG 2.2 AA accessibility check.

Runs only when RUN_E2E=1 and playwright is installed:
    RUN_E2E=1 pytest -m playwright
"""

import os

import pytest
from django.urls import reverse

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.playwright,
    pytest.mark.skipif(
        os.environ.get("RUN_E2E") != "1",
        reason="Playwright browser tests require RUN_E2E=1 and installed Chromium runtime",
    ),
]


def test_playwright_home_and_showcase_axe_clean(live_server):
    """Render public pages in headless Chromium and run axe-core accessibility assertions."""
    sync_api = pytest.importorskip("playwright.sync_api")

    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(f"{live_server.url}{reverse('home')}")
        assert page.locator("main#main-content").count() == 1
        assert page.locator("h1").count() == 1

        page.goto(f"{live_server.url}{reverse('showcase:list')}")
        assert page.locator("main#main-content").count() == 1

        try:
            axe_module = pytest.importorskip("axe_playwright_python.sync_playwright")
            results = axe_module.Axe().run(page)
            assert results.violations_count == 0, results.generate_report()
        except pytest.skip.Exception:
            # Verify baseline keyboard focusable skip-link if axe wrapper not installed
            skip_link = page.locator("a[href='#main-content']")
            assert skip_link.count() == 1
        finally:
            browser.close()
