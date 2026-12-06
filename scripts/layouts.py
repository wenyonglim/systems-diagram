"""Layout templates: each turns a content spec into hand-placed elements.

A template is fn(spec, measure) -> list of element dicts, where
measure(text, size, font="body") is the width in px of the widest line.
"""

LEFT = 40
MIN_RIGHT = 1240
HUB = 130  # hub logo size
LOGO = 56  # default logo size
DIVIDER_GAP = 44  # from the lowest element above to the dashed divider


def text(x, y, value, size, **fields):
    return {"kind": "text", "x": x, "y": y, "text": value, "size": size, **fields}


def centred(cx, y, value, size, measure, font="body", **fields):
    width = int(measure(value, size, font)) + 4
    return text(cx - width / 2, y, value, size, align="center", width=width, font=font, **fields)


def logo(x, y, id, **fields):
    return {"kind": "logo", "x": x, "y": y, "id": id, **fields}


def arrow(points, **fields):
    return {"kind": "arrow", "points": points, **fields}


def text_height(value, size):
    return len(str(value).split("\n")) * size * 1.25


def extent(el, measure):
    kind = el["kind"]
    if "points" in el:
        xs, ys = [p[0] for p in el["points"]], [p[1] for p in el["points"]]
        return min(xs), min(ys), max(xs), max(ys)
    x, y = el["x"], el["y"]
    if kind == "text":
        size = el.get("size", 14)
        width = el.get("width") or measure(el["text"], size, el.get("font", "body"))
        return x, y, x + width, y + text_height(el["text"], size)
    if kind == "logo":
        size = el.get("size", LOGO)
        box = [x, y, x + size, y + size]
        if el.get("label"):
            label_size = el.get("label_size", 12)
            half = measure(el["label"], label_size, el.get("label_font", "body")) / 2
            box = [min(x, x + size / 2 - half), y, max(x + size, x + size / 2 + half),
                   y + size + 4 + label_size * 1.25]
        return tuple(box)
    w, h = {"tile": (660, 96), "tag": (58, 20)}.get(kind, (0, 0))
    return x, y, x + el.get("w", w), y + el.get("h", h)


def bounds(els, measure):
    boxes = [extent(el, measure) for el in els]
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def shift(els, dy):
    for el in els:
        if "points" in el:
            el["points"] = [[x, y + dy] for x, y in el["points"]]
        else:
            el["y"] += dy
    return els


def spread(cy, n):
    """Evenly spaced arrow ends on a hub's edge."""
    if n == 1:
        return [cy]
    span = min(0.7 * HUB, max(44, 22 * (n - 1)))
    return [cy - span / 2 + i * span / (n - 1) for i in range(n)]


def title_block(spec):
    els = [text(LEFT, 26, spec["title"], 36, color="title", font="title")]
    if spec.get("subtitle"):
        els.append(text(LEFT, 76, spec["subtitle"], 18, font="display"))
    return els


def hub_block(hub, x, cy, note_size, measure):
    y = cy - HUB / 2
    els = []
    if hub.get("heading"):
        els.append(text(x, y - 33, hub["heading"], 17, color="title", font="display"))
    els.append(logo(x, y, hub["logo"], size=HUB))
    if hub.get("label"):
        els.append(centred(x + HUB / 2, y + HUB + 8, hub["label"], 13, measure, color="dark"))
    if hub.get("note"):
        els.append(centred(x + HUB / 2, y + HUB + 28, hub["note"], note_size, measure))
    return els


def converge(starts, end_x, cy, knee_x, **fields):
    """Arrows run flat from each start to knee_x, then angle into the hub's left edge."""
    els = []
    for (sx, sy), ey in zip(starts, spread(cy, len(starts))):
        points = [[sx, sy], [end_x, ey]] if sy == ey else [[sx, sy], [knee_x, sy], [end_x, ey]]
        els.append(arrow(points, **fields))
    return els


def wrapped(value, size, max_width, measure):
    """Break at spaces so no line is wider than max_width; keeps the author's own breaks."""
    if "\n" in value:
        return value
    lines = [""]
    for word in value.split():
        trial = f"{lines[-1]} {word}".strip()
        if lines[-1] and measure(trial, size, "body") > max_width:
            lines.append(word)
        else:
            lines[-1] = trial
    return "\n".join(lines)


def bar_block(bar, left, arrows, measure):
    """A pass-through layer spanning where the arrows cross it; drawn before them."""
    ys = []
    for el in arrows:
        for (ax, ay), (bx, by) in zip(el["points"], el["points"][1:]):
            for x in (left, left + 40):
                if ax != bx and min(ax, bx) <= x <= max(ax, bx):
                    ys.append(ay + (by - ay) * (x - ax) / (bx - ax))
    top, bottom = min(ys) - 36, max(ys) + 36
    cx = left + 20
    els = [{"kind": "box", "x": left, "y": top, "w": 40, "h": bottom - top,
            "stroke": "purple", "fill": "#ddd6fe"},
           centred(cx, bottom + 8, bar["label"], 16, measure, color="purple", font="display")]
    if bar.get("note"):
        # The note sits between the hub's caption and the first chain label, about 96 px apart.
        els.append(centred(cx, bottom + 32, wrapped(bar["note"], 11, 96, measure), 11, measure))
    return els


def chain_logos(chain):
    if "logos" in chain:
        return chain["logos"]
    return [{"id": chain["logo"], "label": chain.get("label")}]


def chain_extent(chain):
    """Top and bottom of a chain relative to its arrow line."""
    has_label = any(item.get("label") for item in chain_logos(chain))
    bottom = LOGO / 2 + (4 + 15 if has_label else 0)
    if chain.get("result"):
        bottom = max(bottom, text_height(chain["result"], 15) / 2)
    return -LOGO / 2 - 32, bottom


def label_width(item, measure):
    return max(LOGO, measure(item["label"], 12) if item.get("label") else 0)


def chains_block(chains, x, start_x, cy, pitch, measure):
    """Output chains spaced around cy: arrow, logo, arrow, logo, ..., arrow, result."""
    extents = [chain_extent(c) for c in chains]
    gaps = [max(pitch / max(1, len(chains) - 1), extents[i][1] - extents[i + 1][0] + 36)
            for i in range(len(chains) - 1)]
    lines = [0.0]
    for gap in gaps:
        lines.append(lines[-1] + gap)
    middle = (lines[0] + extents[0][0] + lines[-1] + extents[-1][1]) / 2
    lines = [line - middle + cy for line in lines]
    els = []
    for chain, line, sy in zip(chains, lines, spread(cy, len(chains))):
        color = chain.get("color", "navy")
        items = chain_logos(chain)
        if chain.get("heading"):
            els.append(text(x, line - LOGO / 2 - 32, chain["heading"], 17, color=color,
                            font="display"))
        els.append(arrow([[start_x, sy], [x - 6, line]], color=color))
        lx = x
        for i, item in enumerate(items):
            els.append(logo(lx, line - LOGO / 2, item["id"], label=item.get("label")))
            if i + 1 < len(items):
                step = max(120, (label_width(item, measure) + label_width(items[i + 1], measure)) / 2 + 16)
                els.append(arrow([[lx + LOGO + 6, line], [lx + step - 6, line]], color=color))
                lx += step
        if chain.get("result"):
            end = lx + LOGO + 6 + 52
            els.append(arrow([[lx + LOGO + 6, line], [end, line]], color=color))
            h = text_height(chain["result"], 15)
            els.append(text(end + 8, line - h / 2, chain["result"], 15, color="dark",
                            font="display"))
    return els


def divider(y, right):
    return {"kind": "line", "points": [[LEFT, y], [right, y]], "dashed": True}


def logo_row(row, line_y, right, measure):
    logos = row["logos"]
    widths = [max(44, measure(item["label"], 12) if item.get("label") else 0) for item in logos]
    step = max((right - LEFT) / len(logos), max(widths) + 24)
    els = [divider(line_y, max(right, LEFT + step * len(logos))),
           text(LEFT, line_y + 16, row["heading"], 17, font="display")]
    for i, item in enumerate(logos):
        els.append(logo(LEFT + i * step, line_y + 50, item["id"], size=44, label=item.get("label")))
    return els


def tile_strip(strip, line_y, right, measure):
    tiles = strip["tiles"]
    need = max(84 + max([measure(t["title"], 16)] + [measure(line, 12) for line in t.get("lines", [])])
               + 80 for t in tiles)
    width = max((right - LEFT - 18 * (len(tiles) - 1)) / len(tiles), need)
    right = LEFT + len(tiles) * width + 18 * (len(tiles) - 1)
    els = [divider(line_y, right), text(LEFT, line_y + 16, strip["heading"], 17, font="display")]
    for i, tile in enumerate(tiles):
        els.append({"kind": "tile", "x": LEFT + i * (width + 18), "y": line_y + 54,
                    "w": width, "h": 84, **tile})
    return els


def middle_band(els, measure):
    """Push the diagram body down if it would rise into the title block."""
    top = bounds(els, measure)[1]
    return shift(els, 110 - top) if top < 110 else els


def bottom_section(spec, above, measure, key, draw):
    if not spec.get(key):
        return []
    _, _, right, bottom = bounds(above, measure)
    return draw(spec[key], bottom + DIVIDER_GAP, max(MIN_RIGHT, right + 24), measure)


def flow_map(spec, measure):
    lanes = spec["lanes"]
    overhang = max((label_width(lane["logos"][0], measure) - LOGO) / 2 for lane in lanes)
    lane_x = 250 if spec.get("source") else LEFT + overhang
    els, starts, centres = [], [], []
    for i, lane in enumerate(lanes):
        logo_y = 135 + 115 * i
        centres.append(logo_y + LOGO / 2)
        if lane.get("heading"):
            els.append(text(lane_x, logo_y - 25, lane["heading"], 15, font="display"))
        x = lane_x
        for j, item in enumerate(lane["logos"]):
            if j:
                prev = lane["logos"][j - 1]
                x += max(90, (label_width(prev, measure) + label_width(item, measure)) / 2 + 16)
            els.append(logo(x, logo_y, item["id"], label=item.get("label")))
        starts.append((extent(els[-1], measure)[2] + 10, logo_y + LOGO / 2))
    cy = (centres[0] + centres[-1]) / 2

    if spec.get("source"):
        source = spec["source"]
        els.append(logo(50, cy - 50, source["logo"], size=100, label=source.get("label")))
        if source.get("note"):
            els.append(centred(100, cy + 72, source["note"], 11, measure))
        n = len(lanes)
        for i, ly in enumerate(centres):
            sy = cy + (i - (n - 1) / 2) * 16
            points = [[160, sy], [240, ly]] if sy == ly else [[160, sy], [202, ly], [240, ly]]
            els.append(arrow(points))

    hub_x = max(s[0] for s in starts) + 214
    knee = hub_x - 8 - 132
    inbound = converge(starts, hub_x - 8, cy, knee)
    hub = hub_block(spec["hub"], hub_x, cy, 12, measure)
    if spec.get("bar"):
        clear = min(el["x"] for el in hub if el["kind"] == "text") - 16 - 40
        els += bar_block(spec["bar"], min((knee + hub_x - 8) / 2 - 20, clear), inbound, measure)
    els += inbound + hub
    els += chains_block(spec["chains"], hub_x + HUB + 110, hub_x + HUB + 8, cy, 218, measure)
    els = title_block(spec) + middle_band(els, measure)
    return els + bottom_section(spec, els, measure, "row", logo_row)


def concept_map(spec, measure):
    rows = spec["rows"]
    els = [text(LEFT, 126, spec["rows_heading"], 17, color="title", font="display")]
    right = 0
    for i, row in enumerate(rows):
        y = 160 + 66 * i
        els.append(logo(LEFT, y, row["icon"], size=46))
        els.append(text(100, y + 3, row["name"], 14, color="dark"))
        right = max(right, 100 + measure(row["name"], 14))
        if row.get("note"):
            els.append(text(100, y + 25, row["note"], 11))
            right = max(right, 100 + measure(row["note"], 11))
    centres = [160 + 66 * i + 23 for i in range(len(rows))]
    cy = (centres[0] + centres[-1]) / 2
    start_x = right + 34
    hub_x = start_x + 270
    hub_right = hub_x + HUB
    chain_x = hub_right + (170 if spec.get("bar") else 110)

    if spec.get("bar"):
        probe = chains_block(spec["chains"], chain_x, hub_right + 8, cy, 196, measure)
        els += bar_block(spec["bar"], hub_right + 52, [el for el in probe if el["kind"] == "arrow"],
                         measure)
    els += converge([(start_x, y) for y in centres], hub_x - 8, cy, hub_x - 8 - 142)
    els += hub_block(spec["hub"], hub_x, cy, 11, measure)
    els += chains_block(spec["chains"], chain_x, hub_right + 8, cy, 196, measure)
    els = title_block(spec) + middle_band(els, measure)
    strip = bottom_section(spec, els, measure, "strip", tile_strip)
    y = bounds(els + strip, measure)[3] + 16
    for i, note in enumerate(spec.get("footnotes", [])):
        strip.append(text(LEFT, y + 20 * i, note, 12))
    return els + strip


def api_tiles(spec, measure):
    els = title_block(spec)
    els.append(text(LEFT, 136, spec["hosts_heading"], 18, color="title", font="display"))
    x = LEFT
    for host in spec["hosts"]:
        els.append(logo(x, 170, host["logo"], size=44))
        els.append(text(x + 58, 168, host["name"], 16, color="navy"))
        right = x + 58 + measure(host["name"], 16)
        if host.get("note"):
            els.append(text(x + 58, 192, host["note"], 12))
            right = max(right, x + 58 + measure(host["note"], 12))
        x = max(x + 430, right + 48)

    tiles = spec["tiles"]
    lines = max(len(t.get("lines", [])) for t in tiles)
    h = max(96, 66 + 15 * lines)
    w = max([660] + [84 + 80 + max(
        [measure(t["title"], 16)] + [measure(line, 12) for line in t.get("lines", [])]
        + [64 * len(t.get("tags", [])) + 4 + measure(t.get("note", ""), 11)]) for t in tiles])
    col2 = LEFT + w + 40
    if spec.get("link"):
        els.append(arrow([[LEFT + w, 232], [LEFT + w, 272]], color="navy"))
        els.append(text(LEFT + w + 12, 252 - text_height(spec["link"], 15) / 2, spec["link"], 15,
                        font="display"))
    els.append(text(LEFT, 286, spec["tiles_heading"], 18, color="title", font="display"))
    for i, tile in enumerate(tiles):
        els.append({"kind": "tile", "x": (LEFT, col2)[i % 2], "y": 320 + (h + 12) * (i // 2),
                    "w": w, "h": h, **tile})

    y = 320 + (h + 12) * ((len(tiles) + 1) // 2) - 12 + 16
    x = LEFT
    for entry in spec.get("legend", []):
        els.append({"kind": "tag", "x": x, "y": y, "label": entry["tag"]})
        els.append(text(x + 66, y + 3, entry["text"], 12))
        x += 66 + measure(entry["text"], 12) + 40
    return els


LAYOUTS = {"flow-map": flow_map, "api-tiles": api_tiles, "concept-map": concept_map}
