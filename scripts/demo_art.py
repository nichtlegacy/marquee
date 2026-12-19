"""Refresh the README and website from the offline renderer. Run from the repo root."""

import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from marquee.demo import demo_config, render_demo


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


if __name__ == "__main__":
    main()
