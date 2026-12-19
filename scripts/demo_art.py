"""Refresh the README and website from the offline renderer. Run from the repo root."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from marquee.demo import demo_config, render_demo


def discord_preview() -> None:
    """Capture the landing page's message without the surrounding channel UI."""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(device_scale_factor=2, reduced_motion="reduce")
        page.goto(Path("site/index.html").resolve().as_uri())
        page.add_style_tag(
            content="""
            .dc { width: 688px; box-shadow: none; }
            .dc-head, .dc-day { display: none; }
            .dc-scroll { padding-bottom: 16px; }
        """
        )
        page.locator("#dc-poster").evaluate("img => img.decode()")
        page.evaluate("document.fonts.ready")
        page.locator(".dc").screenshot(path=".github/images/discord.png", omit_background=True)
        browser.close()


def main() -> None:
    with TemporaryDirectory() as tmp:
        for layout, extra in [("three-libraries", ["anime"]), ("two-libraries", []), ("kids", ["kids"])]:
            for lang in ("en", "de"):
                name = f"layout-{layout}"
                if lang == "en":
                    out = Path(".github/images") / f"{name}.png"
                else:
                    out = Path(".github/images/example.png") if extra == ["anime"] else Path(tmp) / "de.png"
                    name += "-de"
                render_demo(demo_config(lang, libraries=["movies", "shows", *extra]), out)
                target = Path("site/assets") / f"{name}.webp"
                subprocess.run(["cwebp", "-quiet", "-q", "92", str(out), "-o", str(target)], check=True)

    discord_preview()


if __name__ == "__main__":
    main()
