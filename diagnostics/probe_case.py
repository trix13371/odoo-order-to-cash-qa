"""Deliberately failing offline UI assertion; excluded from product test discovery."""
from playwright.sync_api import expect


def test_expected_diagnostic_failure(page):
    page.set_content("<h1>Offline diagnostic page</h1><p>Synthetic capture probe, not a product defect.</p>")
    expect(page.get_by_role("heading")).to_have_text("DIAGNOSTIC_EXPECTED_FAILURE", timeout=100)
