// Look helpers shared by the templates (engine/looks.py defines the looks).
// Backdrop patterns drawn over the look's gradient, tinted by the look.
function backdropCss(L) {
  const a = (c, pct) => `color-mix(in srgb, ${c} ${pct}%, transparent)`;
  const ink = L.ink || "#ffffff";
  switch (L.backdrop) {
    case "grid": return `linear-gradient(${a(L.accent, 10)} 2px, transparent 2px) 0 0 / 72px 72px, linear-gradient(90deg, ${a(L.accent, 10)} 2px, transparent 2px) 0 0 / 72px 72px, ${L.bg}`;
    case "glow": return `radial-gradient(circle at 12% 10%, ${a(L.accent, 20)}, transparent 36%), radial-gradient(circle at 90% 82%, ${a(L.accent2, 20)}, transparent 40%), ${L.bg}`;
    case "dots": return `radial-gradient(${a(ink, 14)} 3px, transparent 3.5px) 0 0 / 44px 44px, ${L.bg}`;
    default: return L.bg;
  }
}
// Black or white, whichever reads better on a solid colour (WCAG contrast).
function inkOn(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
  if (!m) return "#111111";
  const lin = [0, 2, 4].map((i) => parseInt(m[1].slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4)));
  const l = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
  return (l + 0.05) / 0.0579 >= 1.05 / (l + 0.05) ? "#111111" : "#ffffff";
}
