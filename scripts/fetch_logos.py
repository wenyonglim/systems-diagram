"""Fetch company logos into the skill's logo cache and build a contact sheet.

Usage:
    python fetch_logos.py nasa=nasa.gov windy=windy.com [--refresh] [--sheet out.png]
    python fetch_logos.py --sheet-only nasa windy      # contact sheet of cached logos only

Fetch a missing logo straight away, before the first build, so no diagram is shown
with a lettered placeholder. Only the company domain goes to Google's favicon service
(2-50 KB per file). Tell the user afterwards which logos were downloaded.

Each logo comes from https://www.google.com/s2/favicons?domain=<domain>&sz=256.
A result is SUSPECT when it is smaller than --min-px or under 1 KB, which is how a
blurry 16-32 px favicon or a generic placeholder (globe, Microsoft four squares)
usually shows up. Suspect files are saved as <name>.candidate.png, not into the
cache, so a bad logo never silently replaces a good one. Always look at the
contact sheet before using a new logo.
"""

import argparse
import io
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

SKILL_DIR = Path(__file__).resolve().parent.parent
CACHE = SKILL_DIR / "logos"
SOURCE = "https://www.google.com/s2/favicons?domain={domain}&sz=256"


def cached_path(name: str, cache: Path) -> Path | None:
    for ext in (".png", ".svg", ".jpg"):
        path = cache / f"{name}{ext}"
        if path.exists():
            return path
    return None


def fetch(name: str, domain: str, cache: Path, min_px: int) -> str:
    request = urllib.request.Request(SOURCE.format(domain=domain),
                                     headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=20) as response:
        raw = response.read()
    image = Image.open(io.BytesIO(raw))
    width, height = image.size
    suspect = min(width, height) < min_px or len(raw) < 1024
    if image.format != "PNG":
        # The service sometimes returns JPEG or ICO, which renders blank under a .png name.
        buffer = io.BytesIO()
        image.convert("RGBA").save(buffer, "PNG")
        raw = buffer.getvalue()
    target = cache / (f"{name}.candidate.png" if suspect else f"{name}.png")
    target.write_bytes(raw)
    verdict = "SUSPECT" if suspect else "ok"
    return f"{verdict:8} {name:16} {domain:32} {width}x{height} {len(raw):>7} B -> {target.name}"


def contact_sheet(names: list[str], cache: Path, out: Path) -> None:
    paths = []
    for name in names:
        candidate = cache / f"{name}.candidate.png"
        path = candidate if candidate.exists() else cached_path(name, cache)
        if path and path.suffix == ".png":
            paths.append((name + (" (candidate)" if path == candidate else ""), path))
        elif path:
            paths.append((name + " (svg, not previewed)", None))
    cols, cell = 7, 150
    rows = max(1, (len(paths) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * cell, rows * (cell + 20)), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (label, path) in enumerate(paths):
        x, y = (i % cols) * cell + 15, (i // cols) * (cell + 20) + 5
        if path:
            image = Image.open(path).convert("RGBA").resize((120, 120))
            sheet.paste(image, (x, y), image)
        draw.text((x, y + 125), label, fill="black")
    sheet.save(out)
    print(f"contact sheet: {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("pairs", nargs="+", help="name=domain, or bare names with --sheet-only")
    parser.add_argument("--cache", type=Path, default=CACHE)
    parser.add_argument("--min-px", type=int, default=96)
    parser.add_argument("--refresh", action="store_true", help="re-download cached logos")
    parser.add_argument("--sheet", type=Path, help="write a contact sheet PNG here")
    parser.add_argument("--sheet-only", action="store_true", help="no downloads")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)

    names = []
    for pair in args.pairs:
        name, _, domain = pair.partition("=")
        names.append(name)
        if args.sheet_only:
            continue
        if not domain:
            sys.exit(f"{pair!r}: use name=domain")
        if cached_path(name, args.cache) and not args.refresh:
            print(f"{'cached':8} {name:16} (use --refresh to re-download)")
            continue
        try:
            print(fetch(name, domain, args.cache, args.min_px))
        except Exception as error:  # report and carry on with the other logos
            print(f"{'FAILED':8} {name:16} {domain:32} {error}")

    if args.sheet:
        contact_sheet(names, args.cache, args.sheet)


if __name__ == "__main__":
    main()
