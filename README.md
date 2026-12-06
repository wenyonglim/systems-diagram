# systems-diagram

A Claude Code skill that draws clean, minimalist systems maps with real company
logos, as an Excalidraw file plus a high-resolution PNG.

![Flow map of how the 2010 Eyjafjallajökull ash cloud grounded flights](examples/flow-map.png)

![API tiles for an aurora alert bot](examples/api-tiles.png)

![Concept map of the ACCA ATX syllabus](examples/syllabus-map.png)

## Install

```bash
git clone https://github.com/wenyonglim/systems-diagram ~/.claude/skills/systems-diagram
```

PNG rendering needs Node and the `excalidraw` skill in
`~/.claude/skills/excalidraw`, whose node modules the renderer uses. Without
them, the build falls back to the `excalidraw-diagram` skill's renderer, which
cannot draw the serif display font. The logo fetcher needs Pillow
(`pip install pillow`).

## Use

Ask Claude for "a systems diagram of the tools we use" or "an API map with
logos". `SKILL.md` has the workflow, layout rules and logo fixes. A spec names
a layout and gives only the content, and the builder places everything and
reports overlaps. To run it by hand:

```bash
python3 scripts/build_diagram.py examples/flow-map.json out/flow-map.excalidraw --render
```

The flow map follows the 2010 Eyjafjallajökull ash cloud. The aurora alert bot
is made up. The concept map covers the ACCA Advanced Taxation (ATX-UK)
syllabus, with chapter numbers from the BPP Course Book. The volcano and the
tax icons were drawn for these examples. Logos are trademarks of their owners.
