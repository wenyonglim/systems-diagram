// Renders an .excalidraw file to PNG, including embedded image elements.
import { readFileSync, writeFileSync } from "fs";
import { createRequire } from "module";
import { dirname, join } from "path";
import { fileURLToPath } from "url";
const [,, input, output, modulesDir, fontDir, scale = "2.3"] = process.argv;
const require = createRequire(modulesDir + "/");
const { Resvg } = require("@resvg/resvg-js");
const doc = JSON.parse(readFileSync(input, "utf8"));
const els = doc.elements.filter(e => !e.isDeleted);
const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const skillFonts = join(dirname(fileURLToPath(import.meta.url)), "..", "fonts");
let minX = 1e9, minY = 1e9, maxX = -1e9, maxY = -1e9;
for (const e of els) {
  const pts = e.points ? e.points.map(([x, y]) => [e.x + x, e.y + y]) : [[e.x, e.y], [e.x + e.width, e.y + e.height]];
  for (const [x, y] of pts) { minX = Math.min(minX, x); minY = Math.min(minY, y); maxX = Math.max(maxX, x); maxY = Math.max(maxY, y); }
}
const P = 40, W = maxX - minX + 2 * P, H = maxY - minY + 2 * P;
let out = "";
for (const e of els) {
  const dash = e.strokeStyle === "dashed" ? ` stroke-dasharray="6 5"` : "";
  if (e.type === "rectangle") {
    const fill = e.backgroundColor === "transparent" ? "none" : e.backgroundColor;
    out += `<rect x="${e.x}" y="${e.y}" width="${e.width}" height="${e.height}" rx="${e.roundness ? 6 : 0}" fill="${fill}" stroke="${e.strokeColor}" stroke-width="${e.strokeWidth}"${dash}/>`;
  } else if (e.type === "ellipse") {
    out += `<ellipse cx="${e.x + e.width / 2}" cy="${e.y + e.height / 2}" rx="${e.width / 2}" ry="${e.height / 2}" fill="none" stroke="${e.strokeColor}" stroke-width="${e.strokeWidth}"/>`;
  } else if (e.type === "text") {
    const lh = e.fontSize * (e.lineHeight || 1.25);
    const { family, style } = e.customData?.font ?? { family: "Cascadia Code", style: "normal" };
    const anchor = e.textAlign === "center" ? "middle" : e.textAlign === "right" ? "end" : "start";
    const tx = e.textAlign === "center" ? e.x + e.width / 2 : e.textAlign === "right" ? e.x + e.width : e.x;
    e.text.split("\n").forEach((line, i) => {
      out += `<text x="${tx}" y="${e.y + i * lh + e.fontSize * 0.95}" font-family="${esc(family)}, monospace" font-style="${esc(style)}" font-size="${e.fontSize}" fill="${e.strokeColor}" text-anchor="${anchor}">${esc(line)}</text>`;
    });
  } else if (e.type === "arrow" || e.type === "line") {
    const pts = e.points.map(([x, y]) => [e.x + x, e.y + y]);
    out += `<polyline points="${pts.map(p => p.join(",")).join(" ")}" fill="none" stroke="${e.strokeColor}" stroke-width="${e.strokeWidth}" stroke-linejoin="round" stroke-linecap="round"${dash}/>`;
    const head = (tip, from) => {
      const a = Math.atan2(tip[1] - from[1], tip[0] - from[0]), L = 9, s = 0.45;
      const p = d => `${tip[0] - L * Math.cos(a + d)},${tip[1] - L * Math.sin(a + d)}`;
      return `<polyline points="${p(s)} ${tip.join(",")} ${p(-s)}" fill="none" stroke="${e.strokeColor}" stroke-width="${e.strokeWidth}" stroke-linecap="round" stroke-linejoin="round"/>`;
    };
    if (e.endArrowhead) out += head(pts[pts.length - 1], pts[pts.length - 2]);
    if (e.startArrowhead) out += head(pts[0], pts[1]);
  } else if (e.type === "image") {
    const f = doc.files[e.fileId];
    out += `<image x="${e.x}" y="${e.y}" width="${e.width}" height="${e.height}" preserveAspectRatio="xMidYMid meet" href="${f.dataURL}"/>`;
  }
}
const svg = `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="${minX - P} ${minY - P} ${W} ${H}" width="${W}" height="${H}"><rect x="${minX - P}" y="${minY - P}" width="${W}" height="${H}" fill="#ffffff"/>${out}</svg>`;
const png = new Resvg(svg, { fitTo: { mode: "zoom", value: Number(scale) }, font: { fontDirs: [fontDir, skillFonts], loadSystemFonts: true, defaultFontFamily: "Cascadia Code" } }).render().asPng();
writeFileSync(output, png);
console.log(`rendered ${els.length} elements, ${els.filter(e => e.type === "image").length} images -> ${output}`);
