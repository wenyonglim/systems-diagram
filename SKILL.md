---
name: systems-diagram
description: Draw a clean, minimalist systems map with real company logos (favicons) as an Excalidraw file and PNG, ready to paste into Notion, a deck or an email. Use for "map the tools we use", "systems diagram", "tech stack picture", "which APIs do we pull from", or "architecture diagram with logos". Builds on the excalidraw-diagram renderer.
---

# Systems diagram

Produces two files: an `.excalidraw` source with the logos embedded, and a PNG
rendered from it. The style is minimal: real logos, short labels, thin arrows,
generous white space and almost no boxes. Three layouts are proven, with a worked
spec and rendered preview for each in `examples/`:

| Layout | Use when | Example |
|---|---|---|
| Flow map | "How do our tools fit together?" Lanes of source logos converge on a hub, which fans out to output chains, with a row of everyday tools below. | `examples/flow-map.json` |
| API tiles | "What do we actually connect to?" One tile per system shows the API, auth method, READ, DRAFT or WRITE tags and a job count. Hosts sit above. | `examples/api-tiles.json` |
| Concept map | "How does this subject fit together?" Rows of drawn icons, each with a name and a detail line, converge on a hub. The output arrows cross one shared layer and fan out. A strip of tiles below carries the numbers. | `examples/syllabus-map.json` |

## Fast path

Use this when you know the content and every logo is already in `logos/`. It
takes one command and one look. Do not read the examples or the scripts first,
and do not work out any coordinates.

1. Copy the skeleton for your layout from below and fill in the content.
2. Write the spec and build it in **one** shell command:

   ```bash
   mkdir -p <out> && cat > <out>/diagram.json <<'EOF'
   { ...the spec... }
   EOF
   python3 <skill>/scripts/build_diagram.py <out>/diagram.json <out>/diagram.excalidraw --render
   ```

3. Read the command's output. If it prints `OVERLAP` or `MISSING LOGOS` lines,
   fix the spec and run the same command again before you look at anything.
   Shorten the named text or wrap it with `\n`.
4. When it prints `layout check: clean`, read `<out>/diagram.png` once. If it
   looks right, deliver it.

Flow map. `source`, `bar` and `row` are optional.

```json
{"layout": "flow-map", "title": "...", "subtitle": "...",
 "source": {"logo": "id", "label": "...", "note": "..."},
 "lanes": [{"heading": "...", "logos": [{"id": "id", "label": "..."}]}],
 "bar": {"label": "...", "note": "..."},
 "hub": {"logo": "id", "label": "...", "note": "..."},
 "chains": [{"heading": "...", "color": "green", "logos": [{"id": "id", "label": "..."}], "result": "line one\nline two"}],
 "row": {"heading": "...", "logos": [{"id": "id", "label": "..."}]}}
```

API tiles. `tags` take READ, DRAFT or WRITE.

```json
{"layout": "api-tiles", "title": "...", "subtitle": "...",
 "hosts_heading": "Runs on", "hosts": [{"logo": "id", "name": "...", "note": "..."}],
 "link": "call these APIs", "tiles_heading": "Direct API connections",
 "tiles": [{"logo": "id", "title": "...", "lines": ["...", "..."], "tags": ["READ"], "note": "...", "count": 1}],
 "legend": [{"tag": "READ", "text": "..."}]}
```

Concept map. `bar`, `strip` and `footnotes` are optional.

```json
{"layout": "concept-map", "title": "...", "subtitle": "...",
 "rows_heading": "...", "rows": [{"icon": "id", "name": "...", "note": "..."}],
 "hub": {"heading": "...", "logo": "id", "label": "...", "note": "..."},
 "bar": {"label": "...", "note": "..."},
 "chains": [{"heading": "...", "color": "green", "logo": "id", "label": "...", "result": "line one\nline two"}],
 "strip": {"heading": "...", "tiles": [{"logo": "id", "title": "...", "lines": ["...", "..."], "count": 1, "count_label": "jobs"}]},
 "footnotes": ["...", "..."]}
```

Chain colours are `green`, `navy` or `slate`. The templates set the fonts.

## Workflow

1. **Inventory the systems.** If the user says "every system we use", fan out
   read-only subagents in one message, one per source, for example the repo
   code and `.env.example` names, notes, docs and mail signals. Merge their
   lists yourself. For an API map, confirm the auth method from the code,
   never from memory. Show variable names only, never secret values.
2. **Pick the layout** from the table, then cut ruthlessly. Keep around 20 to
   25 logos. Leave minor portals out and tell the user what you dropped.
3. **Get the logos.** Check the cache in `logos/` first. For any new logo:
   - Look for a copy already on the machine, for example
     `~/.vscode/extensions/*/images/**/*.svg`. A local copy needs no download.
   - Otherwise **fetch it straight away, without asking**, before the first
     build, so the user never sees a lettered square. Only company domains go
     to Google's favicon service; files are 2 to 50 KB each. Say in the final
     message which logos were downloaded. Run:
     `python3 scripts/fetch_logos.py name=domain.com ... --sheet <scratch>/sheet.png`
   - **Read the contact sheet image.** The script marks small or tiny files as
     SUSPECT and saves them as `*.candidate.png`. Check the rest by eye too,
     because a generic placeholder can be full size. See the fixes below.
4. **Write a spec JSON** in a scratch folder. Copy the closest example and
   replace its content. Each example names a `layout` and holds no
   coordinates, because the template places everything. Do not work out
   positions yourself. Hand-place `elements` only for something no template
   covers. You can also add a few `elements` to a template spec. The docstring
   in `scripts/build_diagram.py` lists every field.
5. **Build a preview:**
   `python3 scripts/build_diagram.py spec.json <out>.excalidraw --preview`
   The build prints a layout check. Fix every `OVERLAP` line before you look at
   the image, usually by shortening a label. A missing logo becomes a lettered
   grey square and is listed in the output, so the build never fails.
6. **Read the preview PNG once the check is clean.** Fix what you see, then
   build the final PNG with `--render` in place of `--preview`. The PNG lands
   next to the `.excalidraw` file. The rules below matter mainly for
   hand-placed elements, because the templates already follow them.
7. **Deliver.** Save both files where the user can open them, for example
   `docs/diagrams/` in the current project or a folder they name. Show the
   PNG. Tell the user what you left out, and flag anything worth a second
   look, such as a shadow tool or conflicting sources.

## Layout rules

- **An arrow starts at the last logo in its lane.** A lane with fewer logos
  runs flat from its last logo to the shared start point, then angles into the
  hub. An arrow that starts in empty space looks unconnected.
- **Draw shared bars before the arrows.** A layer that arrows "pass through",
  such as an automation bar, goes earlier in the element list so the arrows
  draw on top. Make the bar no longer than the band where arrows cross it.
- **Keep labels off arrows.** Put a label above a horizontal run, or drop the
  label. Arrow labels in this style are optional.
- **Check long names against neighbours.** Logo labels are centred and about
  0.62 x the font size per character wide. Shorten a long name or widen the
  spacing before it runs into the next logo.
- **Use 1.5 px arrows.** Colour each arrow by meaning: slate for inbound, green
  for decisions or approvals and navy for data. Keep purple for the automation
  layer only.
- **Keep the palette cool and muted.** The builder's palette is blues, greens,
  slate and one purple accent. Bright warm colours fight the logos.
- **Give the subtitle one argument**, for example "Every signal converges on one
  ash forecast. Advisories go to the airlines; the pictures go everywhere."
  Leave out explanatory paragraphs.
- **Use the singular after a count of one.** The tile handles "1 job".
- **Draw an icon when a thing has no logo.** Write a 100 x 100 SVG with a
  rounded square in a light tint and a glyph in one or two palette colours,
  and save it in `logos/`. Copy the style of `logos/cgt.svg`. Do not write
  text inside an icon.
- **Set fonts by role.** Add `"font": "title"` to the title. Add
  `"font": "display"` to the subtitle, section headings and short narration. Leave names, tags, numbers and API
  details in the default `body` font. Write display text in sentence case at
  14 px or larger, because the italic capitals and small sizes are hard to read.

## Logo fixes already found

| Problem | Seen with | Fix |
|---|---|---|
| The favicon is 16 to 64 px | NOAA, EUMETSAT | Wikimedia Commons often has an SVG at `https://commons.wikimedia.org/wiki/Special:FilePath/<File_name>.svg`. Send a browser User-Agent. |
| The site has a larger icon than the favicon service returns | Met Office | Read the site's `manifest.json` or its `<link rel="icon">` tags and download the largest icon. |
| A product shows its parent company's generic favicon | Google Calendar | Try the product's own domain or an `app.` subdomain. For Google products, use `https://www.gstatic.com/images/branding/product/2x/<product>_2020q4_96dp.png`. |
| The `.co.uk` favicon is 16 to 32 px | Many UK sites | Try the `.com` domain or an `app.` subdomain, which often serve 128 to 192 px. |
| The logo is a wide wordmark | EUMETSAT | The builder draws every logo in a square. Give the SVG a square `viewBox` with padding, or the logo stretches in Excalidraw. |
| The mark is small inside a blank canvas | British Airways, BBC | Crop the image to the mark's bounding box, then pad it to a square. |
| The favicon is poor and no better file is online | GitHub | Copy the SVG from a VS Code extension folder. Crop the GitHub SVG viewBox to `8 8 24 24`. |

The repo ships only the logos and icons that the three examples use. Git ignores every
other file in `logos/`, so the logos you fetch for your own diagrams stay on
your machine. If `local-notes.md` exists in the skill folder, read it as well.
It holds logo fixes for this machine's private cache, and Git ignores it too.
Add a fix to the table above only when the logo is not private.

## Notes

- The renderer comes from the `excalidraw-diagram` skill, expected at
  `~/.claude/skills/excalidraw-diagram/references/render_excalidraw.py` with
  its own venv. `--render` calls it. If it is missing, install that skill and
  follow its setup. Without it you still get the `.excalidraw` file.
- If that renderer is absent, `--render` falls back to `scripts/render_images.mjs`,
  which uses the node modules of the `excalidraw` skill at
  `~/.claude/skills/excalidraw/scripts`.
- The `title` role is Playfair Display and the `display` role is Playfair
  Display Italic. Both ship in `fonts/`. The `body` role is Cascadia Code. To use another font, put its TTF in `fonts/`
  and override a role in the spec's top-level `fonts` object. The docstring in
  `scripts/build_diagram.py` lists the fields.
- Only the Node renderer draws custom fonts. Excalidraw has no serif font, so
  the `.excalidraw` file shows display text in a built-in font.
- PNGs render at about 2.3x scale, around 4,600 px wide, so they stay sharp
  when Notion or a deck scales them down.
- Logos are trademarks. Using them in internal diagrams is usually fine. For
  anything published externally, check with the user first.
