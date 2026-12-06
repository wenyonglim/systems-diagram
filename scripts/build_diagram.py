"""Build an .excalidraw file with embedded company logos from a small JSON spec.

Usage:
    python build_diagram.py spec.json out.excalidraw [--logos DIR ...] [--render]

The spec is {"elements": [...]} where each element has a "kind":

    text   x, y, text, size=14, color="body", align="left", width?
    logo   x, y, id, size=56, label?, label_size=12, label_color="dark"
           Label is centred under the logo. A missing logo becomes a lettered
           grey square and is reported, so the build never fails on one file.
    arrow  points=[[x, y], ...] (absolute), color="slate", width=1.5, both=false
    line   points=[[x, y], ...] (absolute), color="slate", width=1, dashed=false
    box    x, y, w, h, stroke="#cbd5e1", fill="#ffffff", width=1, dashed=false
    ring   x, y, w, h=w, color="red", width=2   (hollow ellipse to highlight a logo;
           size it to enclose the label too, or the ring cuts through it)
    tag    x, y, label, w=58   (READ / DRAFT / WRITE have set colours)
    tile   x, y, logo, title, lines=[...], tags=[...], note?, count?,
           count_label="jobs", w=660, h=96

Colours accept a palette name below or any hex value. The palette is deliberately
cool and muted (blues, greens, slate, one purple accent); keep it that way.
"""

import argparse
import base64
import json
import subprocess
import sys
import time
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
DEFAULT_LOGOS = SKILL_DIR / "logos"
RENDERER = Path.home() / ".claude/skills/excalidraw-diagram/references"

PALETTE = {
    "title": "#1e40af",
    "subtitle": "#3b82f6",
    "body": "#64748b",
    "slate": "#64748b",
    "dark": "#374151",
    "navy": "#1e3a5f",
    "green": "#047857",
    "teal": "#044E45",
    "purple": "#6d28d9",
    "red": "#dc2626",
    "border": "#cbd5e1",
    "white": "#ffffff",
}
TAGS = {
    "READ": ("#1e40af", "#dbeafe"),
    "DRAFT": ("#6d28d9", "#ddd6fe"),
    "WRITE": ("#dc2626", "#fee2e2"),
}
CHAR_WIDTH = 0.62  # Excalidraw font family 3 renders about 0.62 x font size per character.
MIME = {".png": "image/png", ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def colour(value: str) -> str:
    return PALETTE.get(value, value)


class Builder:
    def __init__(self, logo_dirs: list[Path]):
        self.logo_dirs = logo_dirs
        self.elements: list[dict] = []
        self.files: dict[str, dict] = {}
        self.missing: list[str] = []
        self.seed = 1000

    def _base(self, kind: str, **fields) -> dict:
        self.seed += 1
        element = {
            "type": kind,
            "id": f"{kind[0]}{self.seed}",
            "angle": 0,
            "fillStyle": "solid",
            "strokeStyle": "solid",
            "roughness": 0,
            "opacity": 100,
            "version": 1,
            "versionNonce": self.seed + 50000,
            "seed": self.seed,
            "isDeleted": False,
            "groupIds": [],
            "boundElements": None,
            "link": None,
            "locked": False,
        }
        element.update(fields)
        self.elements.append(element)
        return element

    def text(self, x, y, text, size=14, color="body", align="left", width=None):
        lines = str(text).split("\n")
        width = width or int(max(len(line) for line in lines) * size * CHAR_WIDTH) + 4
        self._base(
            "text",
            x=x,
            y=y,
            width=width,
            height=int(len(lines) * size * 1.25),
            text=text,
            originalText=text,
            fontSize=size,
            fontFamily=3,
            textAlign=align,
            verticalAlign="top",
            strokeColor=colour(color),
            backgroundColor="transparent",
            strokeWidth=1,
            containerId=None,
            lineHeight=1.25,
        )

    def box(self, x, y, w, h, stroke="border", fill="white", width=1, dashed=False):
        self._base(
            "rectangle",
            x=x,
            y=y,
            width=w,
            height=h,
            strokeColor=colour(stroke),
            backgroundColor=colour(fill),
            strokeWidth=width,
            strokeStyle="dashed" if dashed else "solid",
            roundness={"type": 3},
        )

    def ring(self, x, y, w, h=None, color="red", width=2):
        self._base(
            "ellipse",
            x=x,
            y=y,
            width=w,
            height=h or w,
            strokeColor=colour(color),
            backgroundColor="transparent",
            strokeWidth=width,
            roundness=None,
        )

    def _path(self, kind, points, color, width, dashed=False, **extra):
        x0, y0 = points[0]
        rel = [[px - x0, py - y0] for px, py in points]
        xs = [p[0] for p in rel]
        ys = [p[1] for p in rel]
        self._base(
            kind,
            x=x0,
            y=y0,
            width=max(xs) - min(xs),
            height=max(ys) - min(ys),
            strokeColor=colour(color),
            backgroundColor="transparent",
            strokeWidth=width,
            strokeStyle="dashed" if dashed else "solid",
            points=rel,
            roundness=None,
            **extra,
        )

    def arrow(self, points, color="slate", width=1.5, both=False):
        self._path(
            "arrow",
            points,
            color,
            width,
            startBinding=None,
            endBinding=None,
            startArrowhead="arrow" if both else None,
            endArrowhead="arrow",
        )

    def line(self, points, color="slate", width=1, dashed=False):
        self._path("line", points, color, width, dashed)

    def _load_logo(self, logo_id: str) -> bool:
        if logo_id in self.files:
            return True
        for folder in self.logo_dirs:
            for ext, mime in MIME.items():
                path = folder / f"{logo_id}{ext}"
                if path.exists():
                    data = base64.b64encode(path.read_bytes()).decode()
                    self.files[logo_id] = {
                        "mimeType": mime,
                        "id": logo_id,
                        "created": int(time.time() * 1000),
                        "dataURL": f"data:{mime};base64,{data}",
                    }
                    return True
        return False

    def logo(self, x, y, id, size=56, label=None, label_size=12, label_color="dark"):
        if self._load_logo(id):
            self._base(
                "image",
                x=x,
                y=y,
                width=size,
                height=size,
                fileId=id,
                status="saved",
                scale=[1, 1],
                strokeColor="transparent",
                backgroundColor="transparent",
                strokeWidth=1,
            )
        else:
            self.missing.append(id)
            self.box(x, y, size, size, stroke="#6B7B78", fill="#F5F5F5")
            letter_size = max(12, size // 3)
            self.text(
                x, y + (size - letter_size * 1.25) / 2, id[:1].upper(), letter_size,
                "dark", "center", size,
            )
        if label:
            width = int(len(label) * label_size * CHAR_WIDTH) + 4
            self.text(x + size / 2 - width / 2, y + size + 4, label, label_size, label_color,
                      "center", width)

    def tag(self, x, y, label, w=58):
        stroke, fill = TAGS.get(label, ("#374151", "#F5F5F5"))
        self.box(x, y, w, 20, stroke=stroke, fill=fill)
        self.text(x, y + 3, label, 11, stroke, "center", w)

    def tile(self, x, y, logo, title, lines=(), tags=(), note=None, count=None,
             count_label="jobs", w=660, h=96):
        self.box(x, y, w, h)
        self.logo(x + 16, y + (h - 52) / 2, logo, 52)
        self.text(x + 84, y + 12, title, 16, "navy")
        if lines:
            self.text(x + 84, y + 34, "\n".join(lines), 12, "body")
        tx = x + 84
        for label in tags:
            self.tag(tx, y + h - 28, label)
            tx += 64
        if note:
            self.text(tx + 4, y + h - 25, note, 11, "body")
        if count is not None:
            label = count_label[:-1] if count == 1 and count_label.endswith("s") else count_label
            self.text(x + w - 70, y + 14, str(count), 24, "title", "right", 54)
            self.text(x + w - 70, y + 46, label, 11, "body", "right", 54)

    def document(self) -> dict:
        return {
            "type": "excalidraw",
            "version": 2,
            "source": "https://excalidraw.com",
            "elements": self.elements,
            "appState": {"viewBackgroundColor": "#ffffff", "gridSize": 20},
            "files": self.files,
        }


KINDS = {"text", "logo", "arrow", "line", "box", "ring", "tag", "tile"}


def build(spec: dict, logo_dirs: list[Path]) -> Builder:
    builder = Builder(logo_dirs)
    for index, item in enumerate(spec["elements"]):
        item = dict(item)
        kind = item.pop("kind", None)
        if kind not in KINDS:
            raise SystemExit(f"element {index}: unknown kind {kind!r}; use one of {sorted(KINDS)}")
        getattr(builder, kind)(**item)
    return builder


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("spec", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--logos", type=Path, action="append", default=[],
                        help="extra logo folder, searched before the skill cache")
    parser.add_argument("--render", action="store_true", help="render a PNG next to the output")
    args = parser.parse_args()

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    builder = build(spec, args.logos + [DEFAULT_LOGOS])
    args.out.write_text(json.dumps(builder.document()), encoding="utf-8")
    print(f"wrote {args.out} ({len(builder.elements)} elements, {len(builder.files)} logos)")
    if builder.missing:
        print("MISSING LOGOS (drawn as lettered squares): " + ", ".join(sorted(set(builder.missing))))

    if args.render:
        python = RENDERER / ".venv/Scripts/python.exe"
        if not python.exists():
            python = RENDERER / ".venv/bin/python"
        if python.exists():
            result = subprocess.run([str(python), str(RENDERER / "render_excalidraw.py"), str(args.out)])
            sys.exit(result.returncode)
        # Fallback: the excalidraw skill's node modules plus render_images.mjs.
        node_dir = Path.home() / ".claude/skills/excalidraw/scripts"
        if not (node_dir / "node_modules").exists():
            sys.exit("no renderer found: install the excalidraw-diagram or excalidraw skill")
        result = subprocess.run([
            "node", str(Path(__file__).parent / "render_images.mjs"), str(args.out),
            str(args.out.with_suffix(".png")), str(node_dir / "node_modules"), str(node_dir / "fonts"),
        ])
        sys.exit(result.returncode)

if __name__ == "__main__":
    main()
