// Shared motion for every template: a quick transition at each step change, with a band
// of light across the frame, and captions that light up the word being spoken.
// Everything is a pure function of t, like the rest of the templates.
// The matching sounds (soft key clicks on typed text and reveals) are in engine/sfx.py.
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

  // ---- the hook: the first two seconds decide whether people keep watching ----
  // The hook card's words, each in its own span so they can pop in one by one;
  // the last two words are the accent colour, as before.
  function hookHtml(words) {
    return words.map((w, i) => {
      const inner = i >= words.length - 2 ? `<em>${esc(w)}</em>` : esc(w);
      return `<span class="hw" style="display:inline-block">${inner}</span>`;
    }).join(" ");
  }
  // Words pop in quickly, all there by 0.75 s (so the thumbnail frame at 1 s has the whole hook).
  function hookPop(box, t) {
    if (!box) return;
    const ws = box.querySelectorAll(".hw"), gap = Math.min(0.09, 0.55 / Math.max(1, ws.length));
    ws.forEach((el, j) => {
      const u = clamp((t - j * gap) / 0.2), b = u < 1 ? 1 + 2.7 * Math.pow(u - 1, 3) + 1.7 * Math.pow(u - 1, 2) : 1;
      el.style.opacity = u > 0 ? Math.min(1, u * 2) : 0;
      el.style.transform = u >= 1 ? "" : `translateY(${(1 - u) * 26}px) scale(${0.6 + 0.4 * b})`;
    });
  }
  // The picture under the hook starts close and settles back: a punch-in that the eye
  // follows. Returns the scale for time t (1 once the hook is over). It was 1.10 over the
  // whole hook, which nobody noticed under the hook card; now it is bigger and quicker.
  const punch = (t, hookEnd) => (hookEnd > 0 && t < hookEnd ? 1 + PUNCH * (1 - out3(t / Math.min(hookEnd, 1.2))) : 1);
  // A slow push-in across each step, so the picture is never quite still.
  const drift = (t, start, end) => (start == null || end == null ? 1 : 1 + DRIFT * clamp((t - start) / Math.max(0.5, end - start)));
  const PUNCH = 0.18, DRIFT = 0.04, PUSH = 0.06;  // was 0.10, 0.02 and 0.035 to 0.045

  // ---- typewriter: a step's headline types out letter by letter ----
  // engine/sfx.py puts one soft key click on every letter, from the same numbers, so keep
  // TYPE_DELAY, TYPE_CPS and TYPE_MAX in step with TYPE_* there.
  const TYPE_DELAY = 0.08, TYPE_CPS = 20, TYPE_MAX = 1.5;
  const typeRate = (n) => Math.max(TYPE_CPS, n / TYPE_MAX);
  // How many letters of `text` are typed at time t, for a step that starts at `start`.
  function typedCount(text, t, start) {
    const n = String(text ?? "").length;
    if (start == null) return n;
    return Math.max(0, Math.min(n, Math.floor((t - start - TYPE_DELAY) * typeRate(n)) + 1));
  }
  // The headline as html: the typed letters, a caret while typing, and the rest kept in
  // place but invisible, so a centred line does not shift as it grows.
  function typeHtml(text, t, start) {
    const s = String(text ?? ""), k = typedCount(s, t, start);
    if (k >= s.length) return esc(s);
    const caret = `<span style="display:inline-block;width:0;overflow:visible"><span style="display:inline-block;width:.08em;height:1em;margin-left:.04em;vertical-align:-.12em;background:currentColor;opacity:.75"></span></span>`;
    return `${esc(s.slice(0, k))}${caret}<span style="opacity:0">${esc(s.slice(k))}</span>`;
  }

  return { DUR, enter, apply, sweep, karaoke, hookHtml, hookPop, punch, drift, PUSH, typedCount, typeHtml };
})();
