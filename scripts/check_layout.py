"""Find overlaps in a built diagram: text on text, text on logo, logo on logo, and
arrows or lines running through text or logos."""

import math
from dataclasses import dataclass
from itertools import combinations

END_TOLERANCE = 10  # px trimmed off each end of a path before testing
SHRINK = 1  # px, so boxes that only touch do not count


@dataclass(frozen=True)
class Shape:
    kind: str  # "text", "logo", "box" or "path"
    desc: str
    box: tuple[float, float, float, float] = (0, 0, 0, 0)  # x0, y0, x1, y1
    owner: int | None = None  # shapes in one tile, tag or logo group never clash
    points: tuple[tuple[float, float], ...] = ()


def _boxes_overlap(a, b) -> bool:
    return (a[0] + SHRINK < b[2] - SHRINK and b[0] + SHRINK < a[2] - SHRINK
            and a[1] + SHRINK < b[3] - SHRINK and b[1] + SHRINK < a[3] - SHRINK)


def _segment_hits_box(p, q, box) -> bool:
    x0, y0, x1, y1 = box[0] + SHRINK, box[1] + SHRINK, box[2] - SHRINK, box[3] - SHRINK
    t0, t1 = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for d, lo, hi, start in ((dx, x0, x1, p[0]), (dy, y0, y1, p[1])):
        if d == 0:
            if not lo < start < hi:
                return False
            continue
        a, b = (lo - start) / d, (hi - start) / d
        t0, t1 = max(t0, min(a, b)), min(t1, max(a, b))
    return t0 < t1


def _trim(points, length):
    points = list(points)
    while len(points) > 1:
        (ax, ay), (bx, by) = points[0], points[1]
        seg = math.hypot(bx - ax, by - ay)
        if seg > length:
            f = length / seg
            points[0] = (ax + (bx - ax) * f, ay + (by - ay) * f)
            return points
        length -= seg
        points.pop(0)
    return []


def _trimmed(points):
    head = _trim(points, END_TOLERANCE)
    return _trim(head[::-1], END_TOLERANCE)[::-1]


def check(shapes: list[Shape]) -> list[str]:
    findings = []
    order = {"text": 0, "logo": 1, "box": 2}
    solids = [s for s in shapes if s.kind in order]
    for a, b in combinations(solids, 2):
        if (a.owner is not None and a.owner == b.owner) or a.kind == b.kind == "box":
            continue
        if order[a.kind] > order[b.kind]:
            a, b = b, a
        if _boxes_overlap(a.box, b.box):
            findings.append(f"OVERLAP {a.desc} with {b.desc}")
    for path in (s for s in shapes if s.kind == "path"):
        points = _trimmed(path.points)
        for solid in (s for s in solids if s.kind != "box"):
            if any(_segment_hits_box(p, q, solid.box) for p, q in zip(points, points[1:])):
                findings.append(f"OVERLAP {solid.desc} with {path.desc}")
    return findings


def report(shapes: list[Shape]) -> None:
    findings = check(shapes)
    for line in findings:
        print(line)
    if not findings:
        print("layout check: clean")
