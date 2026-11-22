"""Render the phase illustrations (SVG) to PNG for the Growing season PDF report (v0.17.0).

The PDF library cannot draw SVG, so PNG copies (960 x 630 px, 3x) are bundled next to the SVGs. This script needs a
headless Chromium through Playwright; it is only needed when the drawings change (the app itself never runs it).
Run after tools/make_phase_illustrations.py:  python tools/render_illustration_pngs.py
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

DIR = Path(__file__).resolve().parents[1] / "static" / "illustrations"


def main() -> None:
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": 320, "height": 210}, device_scale_factor=3)
        for svg in sorted(DIR.glob("phase_*.svg")):
            page.set_content(f"<html><body style='margin:0'>{svg.read_text()}</body></html>")
            page.locator("svg").screenshot(path=str(svg.with_suffix(".png")))
            print("written:", svg.with_suffix(".png").name)
        b.close()


if __name__ == "__main__":
    main()
