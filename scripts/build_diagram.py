"""Build an .excalidraw file with embedded company logos from a small JSON spec.

Usage:
    python build_diagram.py spec.json out.excalidraw [--logos DIR ...] [--render | --preview]

--render writes out.png; --preview writes a quick 1x out.preview.png instead.
Every build prints a layout check: one "OVERLAP <a> with <b>" line per text, logo
or box that collides, or per arrow or line through text or a logo, else
"layout check: clean". Tile contents, tag text, arrows over boxes and dashed
lines are exempt. The check never fails the build.

A spec may name a "layout" and give only content; the template places
everything (examples/ has one of each):

    flow-map     title, subtitle, source?{logo, label, note}, lanes[{heading,
                 logos[{id, label}]}], bar?{label, note}, hub{logo, label, note},
                 chains[{heading, color, logos[{id, label}], result}],
                 row?{heading, logos[{id, label}]}
    api-tiles    title, subtitle, hosts_heading, hosts[{logo, name, note}], link,
                 tiles_heading, tiles[tile fields], legend[{tag, text}]
    concept-map  title, subtitle, rows_heading, rows[{icon, name, note}],
                 hub{heading, logo, label, note}, bar?{label, note},
                 chains[{heading, color, logo, label, result}],
                 strip?{heading, tiles[tile fields]}, footnotes?[...]

Otherwise, or as well, give {"elements": [...]}, each with a "kind":

    text   x, y, text, size=14, color="body", align="left", width?, font="body"
    logo   x, y, id, size=56, label?, label_size=12, label_color="dark",
           label_font="body", name?
           Label is centred under the logo. A missing logo becomes a lettered
           grey square and is reported, so the build never fails on one file.
    arrow  points=[[x, y], ...] (absolute), color="slate", width=1.5, both=false
           or from="<logo name>", to="<logo name>" in place of points: a logo's
           name is its "name" field, else its id; edges face, 8 px gap
    line   points=[[x, y], ...] (absolute), color="slate", width=1, dashed=false
    box    x, y, w, h, stroke="#cbd5e1", fill="#ffffff", width=1, dashed=false
    ring   x, y, w, h=w, color="red", width=2   (hollow ellipse to highlight a logo;
           size it to enclose the label too, or the ring cuts through it)
    tag    x, y, label, w=58   (READ / DRAFT / WRITE have set colours)
    tile   x, y, logo, title, lines=[...], tags=[...], note?, count?,
           count_label="jobs", w=660, h=96

Fonts are roles: "body" (Cascadia Code), "title" (Playfair Display) and "display"
(Playfair Display Italic).
An optional top-level "fonts" object overrides or adds roles, e.g.
{"display": {"family": "Cascadia Code", "style": "normal", "char_width": 0.62,
"excalidraw": 3, "file": "CascadiaCode.ttf"}}. "file" is the TTF (in fonts/) that
measures text with Pillow; char_width is the fallback. A partial override merges
over the role's defaults; a new role needs "family". Tags, tiles and placeholder letters always use "body".

Colours accept a palette name below or any hex value. The palette is deliberately
cool and muted (blues, greens, slate, one purple accent); keep it that way.
"""

import argparse
import base64
import json
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from check_layout import Shape, report
from layouts import LAYOUTS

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


@dataclass(frozen=True)
class Font:
    family: str  # family the PNG renderer asks for
    style: str = "normal"  # "normal" or "italic"
    char_width: float = 0.62  # mean advance per character as a fraction of font size
    excalidraw: int = 3  # built-in Excalidraw fontFamily the .excalidraw file falls back to
    file: str | None = None  # TTF used to measure text; char_width is the fallback


FONTS = {
    "body": Font("Cascadia Code", "normal", 0.62, 3, "CascadiaCode.ttf"),
    "title": Font("Playfair Display", "normal", 0.47, 2, "PlayfairDisplay-Regular.ttf"),
    "display": Font("Playfair Display", "italic", 0.44, 2, "PlayfairDisplay-Italic.ttf"),
}
FONT_DIRS = [SKILL_DIR / "fonts", Path.home() / ".claude/skills/excalidraw/scripts/fonts"]
MIME = {".png": "image/png", ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def colour(value: str) -> str:
    return PALETTE.get(value, value)


@lru_cache(maxsize=None)
def _truetype(file: str, size: float):
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    for folder in FONT_DIRS:
        if (folder / file).exists():
            return ImageFont.truetype(str(folder / file), size)
    return None


def measure(text, size: float, font: Font) -> float:
    """Width in px of the widest line of text."""
    face = _truetype(font.file, size) if font.file else None
    lines = str(text).split("\n")
    if face is None:
        return max(len(line) for line in lines) * size * font.char_width
    return max(face.getlength(line) for line in lines)


class Builder:
    def __init__(self, logo_dirs: list[Path], fonts: dict[str, Font]):
        self.logo_dirs = logo_dirs
        self.fonts = fonts
        self.elements: list[dict] = []
        self.files: dict[str, dict] = {}
        self.missing: list[str] = []
        self.seed = 1000
        self.shapes: list[Shape] = []
        self._owner: int | None = None

    @contextmanager
    def _group(self):
        """Shapes drawn inside share an owner, so the checker does not compare them."""
        if self._owner is not None:
            yield
            return
        self._owner = self.seed
        try:
            yield
        finally:
            self._owner = None

    def measure(self, text, size, font="body") -> float:
        return measure(text, size, self.fonts[font])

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

    def text(self, x, y, text, size=14, color="body", align="left", width=None, font="body"):
        role = self.fonts[font]
        lines = str(text).split("\n")
        ink = self.measure(text, size, font)
        width = width or int(ink) + 4
        left = {"left": x, "center": x + (width - ink) / 2, "right": x + width - ink}[align]
        self.shapes.append(Shape("text", f'text "{lines[0][:40]}"',
                                 (left, y, left + ink, y + len(lines) * size * 1.25), self._owner))
        self._base(
            "text",
            x=x,
            y=y,
            width=width,
            height=int(len(lines) * size * 1.25),
            text=text,
            originalText=text,
            fontSize=size,
            fontFamily=role.excalidraw,
            textAlign=align,
            verticalAlign="top",
            strokeColor=colour(color),
            backgroundColor="transparent",
            strokeWidth=1,
            containerId=None,
            lineHeight=1.25,
            customData={"font": {"family": role.family, "style": role.style}},
        )

    def box(self, x, y, w, h, stroke="border", fill="white", width=1, dashed=False):
        self.shapes.append(Shape("box", f"box at ({x:g},{y:g})", (x, y, x + w, y + h), self._owner))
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
        if not dashed:
            self.shapes.append(Shape("path", f"{kind} from ({x0:g},{y0:g})",
                                     points=tuple(map(tuple, points))))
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

    def logo(self, x, y, id, size=56, label=None, label_size=12, label_color="dark",
             label_font="body", name=None):
        with self._group():
            self._logo(x, y, id, size, label, label_size, label_color, label_font)

    def _logo(self, x, y, id, size, label, label_size, label_color, label_font):
        self.shapes.append(Shape("logo", f'logo "{id}"', (x, y, x + size, y + size), self._owner))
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
            width = int(self.measure(label, label_size, label_font)) + 4
            self.text(x + size / 2 - width / 2, y + size + 4, label, label_size, label_color,
                      "center", width, label_font)

    def tag(self, x, y, label, w=58):
        stroke, fill = TAGS.get(label, ("#374151", "#F5F5F5"))
        with self._group():
            self.box(x, y, w, 20, stroke=stroke, fill=fill)
            self.text(x, y + 3, label, 11, stroke, "center", w)

    def tile(self, x, y, logo, title, lines=(), tags=(), note=None, count=None,
             count_label="jobs", w=660, h=96):
        with self._group():
            self._tile(x, y, logo, title, lines, tags, note, count, count_label, w, h)

    def _tile(self, x, y, logo, title, lines, tags, note, count, count_label, w, h):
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

    def custom_fonts(self) -> bool:
        return any(e["customData"]["font"]["family"] != FONTS["body"].family
                   for e in self.elements if e["type"] == "text")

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


def fonts_for(spec: dict) -> dict[str, Font]:
    fonts = dict(FONTS)
    for name, fields in spec.get("fonts", {}).items():
        try:
            fonts[name] = replace(fonts[name], **fields) if name in fonts else Font(**fields)
        except TypeError as error:
            raise SystemExit(f"fonts.{name}: {error}")
    return fonts


ARROW_GAP = 8


def resolve_arrows(items: list[dict]) -> None:
    """Turn arrow "from"/"to" logo names into points, edge to facing edge."""
    logos: dict[str, list[tuple]] = {}
    for item in items:
        if item.get("kind") == "logo":
            size = item.get("size", 56)
            # The label hangs under the logo, so a downward arrow starts below it.
            label_h = item.get("label_size", 12) * 1.25 + 4 if item.get("label") else 0
            logos.setdefault(item.get("name", item["id"]), []).append(
                (item["x"], item["y"], size, label_h))

    def find(index, name):
        found = logos.get(name, [])
        if len(found) != 1:
            problem = f"no logo is named {name!r}" if not found else f"{len(found)} logos are named {name!r}"
            raise SystemExit(f"element {index}: arrow: {problem}; give each logo a unique "
                             f"\"name\" (names: {', '.join(sorted(logos))})")
        return found[0]

    for index, item in enumerate(items):
        if item.get("kind") != "arrow" or not ("from" in item or "to" in item):
            continue
        if "points" in item or not ("from" in item and "to" in item):
            raise SystemExit(f"element {index}: an arrow takes \"from\" and \"to\", or \"points\"")
        (ax, ay, asz, alh), (bx, by, bsz, blh) = find(index, item.pop("from")), find(index, item.pop("to"))
        dx, dy = (bx + bsz / 2) - (ax + asz / 2), (by + bsz / 2) - (ay + asz / 2)
        g = ARROW_GAP
        if abs(dx) >= abs(dy):
            ay_c, by_c = ay + asz / 2, by + bsz / 2
            item["points"] = ([[ax + asz + g, ay_c], [bx - g, by_c]] if dx > 0
                              else [[ax - g, ay_c], [bx + bsz + g, by_c]])
        else:
            ax_c, bx_c = ax + asz / 2, bx + bsz / 2
            item["points"] = ([[ax_c, ay + asz + alh + g], [bx_c, by - g]] if dy > 0
                              else [[ax_c, ay - g], [bx_c, by + bsz + blh + g]])


def build(spec: dict, logo_dirs: list[Path]) -> Builder:
    builder = Builder(logo_dirs, fonts_for(spec))
    items = []
    if "layout" in spec:
        if spec["layout"] not in LAYOUTS:
            raise SystemExit(f"unknown layout {spec['layout']!r}; use one of {sorted(LAYOUTS)}")
        items = LAYOUTS[spec["layout"]](spec, builder.measure)
    items += [dict(item) for item in spec.get("elements", [])]
    resolve_arrows(items)
    for index, item in enumerate(items):
        kind = item.pop("kind", None)
        if kind not in KINDS:
            raise SystemExit(f"element {index}: unknown kind {kind!r}; use one of {sorted(KINDS)}")
        for field in ("font", "label_font"):
            if item.get(field, "body") not in builder.fonts:
                raise SystemExit(f"element {index}: unknown {field} {item[field]!r}; "
                                 f"use one of {sorted(builder.fonts)}")
        getattr(builder, kind)(**item)
    return builder


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("spec", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--logos", type=Path, action="append", default=[],
                        help="extra logo folder, searched before the skill cache")
    parser.add_argument("--render", action="store_true", help="render a PNG next to the output")
    parser.add_argument("--preview", action="store_true",
                        help="render a quick 1x PNG to <out>.preview.png instead")
    args = parser.parse_args()

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    builder = build(spec, args.logos + [DEFAULT_LOGOS])
    args.out.write_text(json.dumps(builder.document()), encoding="utf-8")
    print(f"wrote {args.out} ({len(builder.elements)} elements, {len(builder.files)} logos)")
    if builder.missing:
        print("MISSING LOGOS (drawn as lettered squares): " + ", ".join(sorted(set(builder.missing))))
    report(builder.shapes)

    if args.render or args.preview:
        sys.stdout.flush()
        sys.exit(render(args.out, builder.custom_fonts(), args.preview))


def render(out: Path, custom_fonts: bool, preview: bool) -> int:
    python = RENDERER / ".venv/Scripts/python.exe"
    if not python.exists():
        python = RENDERER / ".venv/bin/python"
    node_dir = Path.home() / ".claude/skills/excalidraw/scripts"
    has_node = (node_dir / "node_modules").exists()
    # The Python renderer draws with real Excalidraw, which only has its built-in fonts,
    # and has no scale option, so previews need the Node renderer.
    if python.exists() and not preview and not (custom_fonts and has_node):
        if custom_fonts:
            print("warning: custom fonts need the Node renderer (excalidraw skill); "
                  "this PNG uses Excalidraw's built-in fonts")
        return subprocess.run([str(python), str(RENDERER / "render_excalidraw.py"), str(out)]).returncode
    if not has_node:
        sys.exit("no renderer found: install the excalidraw-diagram or excalidraw skill"
                 + (" (--preview needs the excalidraw skill)" if preview else ""))
    png, scale = (out.with_suffix(".preview.png"), "1") if preview else (out.with_suffix(".png"), "2.3")
    return subprocess.run([
        "node", str(Path(__file__).parent / "render_images.mjs"), str(out), str(png),
        str(node_dir / "node_modules"), str(node_dir / "fonts"), scale,
    ]).returncode


if __name__ == "__main__":
    main()
