"""Regenerate the README screenshots of the card from the demo page.

Usage:
    cd card && npm run demo            # in one terminal (http://localhost:5180)
    python tools/screenshots.py        # in another

Needs Chrome or Edge installed and the ``pillow`` package. Writes docs/images/*.png.
"""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops

DEMO = "http://localhost:5180/"
OUT = Path(__file__).resolve().parents[1] / "docs" / "images"
WIDTH, HEIGHT, SCALE, PADDING = 1220, 900, 2, 20

# File name -> query of the demo page.
SHOTS = {
    "card-layouts": "shot",
    "card-constant": "shot&state=constant",
    "card-clean": "shot&state=clean",
    "card-drying": "shot&state=drying",
    "card-low-water": "shot&state=low_water",
    "card-dark": "shot&state=constant&theme=dark",
    "card-dark-clean-uk": "shot&state=clean&theme=dark&lang=uk",
}

BROWSERS = (
    "chrome",
    "google-chrome",
    "chromium",
    "msedge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)


def _browser() -> str:
    for candidate in BROWSERS:
        found = shutil.which(candidate) or (candidate if Path(candidate).is_file() else None)
        if found:
            return found
    sys.exit("Chrome or Edge was not found.")


def _crop(path: Path) -> None:
    """Cut the empty page below the cards, keeping the page padding."""
    image = Image.open(path).convert("RGB")
    background = Image.new("RGB", image.size, image.getpixel((0, 0)))
    box = ImageChops.difference(image, background).getbbox()
    if box is None:
        sys.exit(f"{path.name} is empty: is the demo running at {DEMO}?")
    bottom = min(image.height, box[3] + PADDING * SCALE)
    image.crop((0, 0, image.width, bottom)).save(path, optimize=True)


def main() -> None:
    browser = _browser()
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as profile:
        for name, query in SHOTS.items():
            target = OUT / f"{name}.png"
            subprocess.run(
                [
                    browser,
                    "--headless=new",
                    "--disable-gpu",
                    "--hide-scrollbars",
                    "--no-first-run",
                    f"--user-data-dir={profile}",
                    f"--force-device-scale-factor={SCALE}",
                    f"--window-size={WIDTH},{HEIGHT}",
                    "--virtual-time-budget=5000",
                    f"--screenshot={target}",
                    f"{DEMO}?{query}",
                ],
                check=True,
                capture_output=True,
                timeout=120,
            )
            _crop(target)
            with Image.open(target) as image:
                print(f"{target.name}  {image.width}x{image.height}")


if __name__ == "__main__":
    main()
