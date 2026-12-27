// Shared motion for every template: a quick transition at each step change, with a band
// of light across the frame, and captions that light up the word being spoken.
// Everything is a pure function of t, like the rest of the templates.
// The matching sounds (whoosh on the cut, pop on the reveal) are in engine/sfx.py.
const Fx = (() => {
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const out3 = (u) => 1 - Math.pow(1 - clamp(u), 3);
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const DUR = 0.34;  // seconds a transition takes

  // How an element comes into step i, which starts at `start`: pushed in from the right,
  // from the left, or zoomed in, in turn, with a little motion blur. Settled after DUR.
  // A full-frame picture (the 3D canvas) only zooms, from a touch too close, so no edge shows.
  function enter(t, start, i, full = false) {
    const u = (t - start) / DUR;
    if (start == null || u >= 1 || u < 0) return { transform: "", filter: "none", opacity: 1 };
    const e = out3(u), k = ((i % 3) + 3) % 3;
    const transform = full ? `scale(${1.08 - 0.08 * e})` : k === 0 ? `translateX(${(1 - e) * 70}px)` : k === 1 ? `translateX(${-(1 - e) * 70}px)` : `scale(${0.92 + 0.08 * e})`;
    return { transform, filter: `blur(${((1 - e) * 6).toFixed(2)}px)`, opacity: 0.45 + 0.55 * e };
  }
  // Applies enter() to an element; `extra` is the transform the template already wants.
  function apply(el, t, start, i, extra = "", opacity = 1, full = false) {
    if (!el) return;
    const m = enter(t, start, i, full);
    el.style.transform = `${m.transform} ${extra}`.trim();
    el.style.filter = m.filter;
    el.style.opacity = opacity * m.opacity;
  }

  // A soft diagonal band of light that crosses the frame during the transition.
  function sweep(t, start, light = false) {
    let el = document.getElementById("fx-sweep");
    if (!el) {
      el = document.createElement("div");
      el.id = "fx-sweep";
      Object.assign(el.style, { position: "absolute", top: "-200px", left: "0", width: "360px", height: "2320px", zIndex: "15",
        pointerEvents: "none", transform: "skewX(-18deg)", mixBlendMode: "screen" });
      document.body.appendChild(el);
    }
    const u = start == null ? 2 : (t - start + 0.06) / (DUR + 0.12);
    const on = u >= 0 && u <= 1;
    el.style.display = on ? "block" : "none";
    if (!on) return;
    el.style.background = `linear-gradient(90deg, transparent, rgba(255,255,255,${light ? 0.35 : 0.16}), transparent)`;
    el.style.left = `${-400 + out3(u) * 1880}px`;
  }

  // Captions: the chunk of words on screen, with the word being said right now in colour.
  // chunk: the words shown; first: index of its first word in the line; total: words in the line;
  // said: the voice's word timings ({words: [start seconds]}) or null; tIn: seconds into the step;
  // from, to: when this chunk starts and the next one starts (seconds into the step).
  function karaoke(chunk, first, total, said, tIn, from, to) {
    const m = said && said.words ? said.words.length : 0;
    let lit = 0;
    chunk.forEach((_, j) => {
      const at = m ? said.words[Math.min(m - 1, Math.round(((first + j) / Math.max(1, total)) * m))]
        : from + (j * Math.max(0.2, to - from)) / chunk.length;
      if (tIn >= at) lit = j;
    });
    return chunk.map((w, j) => (j === lit ? `<b>${esc(w)}</b>` : esc(w))).join(" ");
  }

  return { DUR, enter, apply, sweep, karaoke };
})();
