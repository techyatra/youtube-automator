// Shared building blocks for the layouts in templates/layouts/.
// A layout calls Kit.layout({ build, render }). Everything is a pure function of
// t, so frames can be screenshotted one by one: no CSS transitions or timers.
// Timing comes from spec._plan (engine/timing.py).
const Kit = (() => {
  const $ = (s, root = document) => root.querySelector(s);
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const lerp = (a, b, u) => a + (b - a) * u;
  const ease = (u) => { u = clamp(u); return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2; };
  const easeOut = (u) => 1 - Math.pow(1 - clamp(u), 3);
  const back = (u) => { u = clamp(u); const c = 1.7; return 1 + (c + 1) * Math.pow(u - 1, 3) + c * Math.pow(u - 1, 2); };
  const prog = (t, start, dur) => clamp((t - start) / Math.max(0.001, dur));
  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const list = (v) => (Array.isArray(v) ? v : []);

  // The text typed so far.
  const typed = (text, p) => String(text ?? "").slice(0, Math.round(String(text ?? "").length * clamp(p)));
  // A number counting from `a` to `b`.
  const count = (a, b, p) => Math.round(lerp(a, b, easeOut(p)));
  // A soft highlight pulse: 0..1, repeating from `at`.
  const pulse = (t, at = 0, period = 1.1) => (t < at ? 0 : 0.5 - 0.5 * Math.cos(((t - at) / period) * Math.PI * 2));
  // Only touch the DOM when the content changed.
  const html = (el, h) => { if (el.__h !== h) { el.__h = h; el.innerHTML = h; } };

  // Shrinks an element's font until it fits its box (never below min); past that the text wraps,
  // or, with wrap = false, is cut with an ellipsis so it can't push into what sits below it.
  function fit(el, min = 42, wrap = true) {
    let size = parseFloat(getComputedStyle(el).fontSize);
    const over = () => el.scrollWidth > el.clientWidth + 1 || el.scrollHeight > el.clientHeight + 1;
    while (size > min && over()) el.style.fontSize = `${(size -= 2)}px`;
    if (!over()) return;
    if (wrap) { el.style.whiteSpace = "normal"; el.style.overflowWrap = "anywhere"; }
    else { el.style.whiteSpace = "nowrap"; el.style.textOverflow = "ellipsis"; }
  }

  const KW = /\b(var|new|public|private|protected|static|class|record|struct|return|if|else|for|foreach|in|await|async|void|int|string|bool|true|false|null|using|select|from|where|join|on|group|by|order|const|let|function|def|import|interface|this|try|catch|throw|SELECT|FROM|WHERE|JOIN|ON|GROUP|BY|ORDER)\b/g;
  function highlight(code) {
    return String(code ?? "").split(/(\/\/.*$|(?:^|\s)#.*$|"[^"]*"|'[^']*')/m).map((p) => {
      if (/^\s*(\/\/|#)/.test(p)) return `<span class="cm">${esc(p)}</span>`;
      if (p.startsWith('"') || p.startsWith("'")) return `<span class="st">${esc(p)}</span>`;
      return esc(p).replace(/\b([A-Z][a-z][A-Za-z0-9]*)\b|\b(\d+)\b/g, (m, ty, nu) => (ty ? `\u0001${ty}\u0002` : `\u0003${nu}\u0002`))
        .replace(KW, '<span class="kw">$1</span>').replace(/\u0001/g, '<span class="ty">').replace(/\u0003/g, '<span class="nu">').replace(/\u0002/g, "</span>");
    }).join("");
  }

  // ---- icons: 100x100, drawn in the current colour ----
  const ICONS = {
    server: '<rect x="18" y="12" width="64" height="22" rx="6"/><rect x="18" y="40" width="64" height="22" rx="6"/><rect x="18" y="68" width="64" height="22" rx="6"/><path d="M30 23h2M30 51h2M30 79h2"/>',
    api: '<rect x="10" y="20" width="80" height="60" rx="10"/><path d="M36 38 24 50 36 62M64 38 76 50 64 62M55 34 45 66"/>',
    db: '<ellipse cx="50" cy="22" rx="32" ry="12"/><path d="M18 22v56c0 7 14 12 32 12s32-5 32-12V22M18 50c0 7 14 12 32 12s32-5 32-12"/>',
    cache: '<path d="M56 8 24 56h22l-6 36 36-52H54z"/>',
    queue: '<rect x="8" y="32" width="24" height="36" rx="5"/><rect x="38" y="32" width="24" height="36" rx="5"/><rect x="68" y="32" width="24" height="36" rx="5"/><path d="M16 82h68m-10-8 10 8-10 8"/>',
    user: '<circle cx="50" cy="32" r="18"/><path d="M18 90c0-22 14-34 32-34s32 12 32 34"/>',
    cloud: '<path d="M28 76h46a18 18 0 0 0 2-36 26 26 0 0 0-50-5A21 21 0 0 0 28 76z"/>',
    phone: '<rect x="28" y="8" width="44" height="84" rx="10"/><path d="M44 80h12"/>',
    browser: '<rect x="8" y="16" width="84" height="68" rx="10"/><path d="M8 36h84M20 26h2M31 26h2"/>',
    container: '<path d="M10 30h80v46H10zM26 38v30M42 38v30M58 38v30M74 38v30"/>',
  };
  const icon = (name, size = 80) => `<svg viewBox="0 0 100 100" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="6" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ICONS.server}</svg>`;

  // ---- boxes on a grid of up to two columns, and the arrows between them ----
  function grid(items, { width = 1000, height = 880, boxW = 360, wideW = 620, boxH = 160 } = {}) {
    const cells = items.map((n, i) => ({ c: Number.isInteger(n.col) ? clamp(n.col, 0, 1) : 0, r: Number.isInteger(n.row) ? clamp(n.row, 0, 3) : i }));
    const clash = new Set(cells.map((x) => `${x.c},${x.r}`)).size < cells.length || cells.some((x) => x.r > 3);
    if (clash) cells.forEach((x, i) => { if (items.length <= 4) { x.c = 0; x.r = i; } else { x.c = i % 2; x.r = Math.floor(i / 2); } });
    const one = new Set(cells.map((x) => x.c)).size === 1;
    const rows = Math.max(1, ...cells.map((x) => x.r + 1));
    const rowH = Math.min(260, height / rows), top = (height - rows * rowH) / 2;
    const w = one ? wideW : boxW, h = Math.min(boxH, rowH - 56);
    return cells.map(({ c, r }) => {
      const cx = one ? width / 2 : width / 4 + c * (width / 2), cy = top + r * rowH + rowH / 2;
      return { c: one ? 0 : c, r, cx, cy, w, h, x: cx - w / 2, y: cy - h / 2 };
    });
  }
  // The path from box a to box b, clear of the boxes, and a point for its label.
  function route(a, b) {
    const gap = 8;
    if (a.c === b.c && Math.abs(a.r - b.r) === 1) {
      const down = b.r > a.r, y1 = down ? a.y + a.h + gap : a.y - gap, y2 = down ? b.y - gap : b.y + b.h + gap;
      return { d: `M${a.cx} ${y1} L${b.cx} ${y2}`, mx: a.cx, my: (y1 + y2) / 2 };
    }
    if (a.c === b.c) {  // skips a box: bulge out to the side
      const s = a.c === 0 ? -1 : 1, x = a.cx + s * (a.w / 2 + gap);
      return { d: `M${x} ${a.cy} C${x + s * 70} ${a.cy} ${x + s * 70} ${b.cy} ${x} ${b.cy}`, mx: x + s * 40, my: (a.cy + b.cy) / 2 };
    }
    const s = b.c > a.c ? 1 : -1, x1 = a.cx + s * (a.w / 2 + gap), x2 = b.cx - s * (b.w / 2 + gap), mx = (x1 + x2) / 2;
    return { d: `M${x1} ${a.cy} C${mx} ${a.cy} ${mx} ${b.cy} ${x2} ${b.cy}`, mx, my: (a.cy + b.cy) / 2 };
  }
  // An arrow (connector) with an animated dot, inside an <svg>.
  function arrow(svg, d, { width = 7, head = true } = {}) {
    const NS = "http://www.w3.org/2000/svg";
    const make = (tag, attrs) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); svg.appendChild(e); return e; };
    const path = make("path", { d, fill: "none", "stroke-width": width, "stroke-linecap": "round" });
    const tip = make("path", { d: "M-20 -13 L2 0 L-20 13 z", stroke: "none" });
    const dot = make("circle", { r: 15, stroke: "#fff", "stroke-width": 4 });
    const len = path.getTotalLength();
    return {
      len,
      // draw: how much of the line is there; u: where the dot is (null hides it).
      set(draw, color, u = null, reverse = false) {
        path.style.display = draw > 0 ? "" : "none";
        path.setAttribute("stroke", color);
        path.style.strokeDasharray = `${len} ${len}`;
        path.style.strokeDashoffset = len * (1 - draw);
        tip.style.display = head && draw >= 0.98 ? "" : "none";
        const end = path.getPointAtLength(len), before = path.getPointAtLength(Math.max(0, len - 4));
        tip.setAttribute("fill", color);
        tip.setAttribute("transform", `translate(${end.x} ${end.y}) rotate(${(Math.atan2(end.y - before.y, end.x - before.x) * 180) / Math.PI})`);
        dot.style.display = u === null ? "none" : "";
        if (u !== null) {
          const p = path.getPointAtLength(len * clamp(reverse ? 1 - u : u));
          dot.setAttribute("cx", p.x); dot.setAttribute("cy", p.y); dot.setAttribute("fill", color);
        }
      },
    };
  }

  // A code window whose rows can be lit one by one.
  function codeBlock(host, lines, file) {
    host.classList.add("card", "window", "codebox");
    host.innerHTML = `<div class="bar"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i><i style="background:#28c840"></i><span>${esc(file || "Program.cs")}</span></div>` +
      `<div class="rows" style="padding:20px 0">${list(lines).map((l) => `<div class="ln mono"><span class="t">${highlight(l) || " "}</span></div>`).join("")}</div>`;
    return [...host.querySelectorAll(".ln")];
  }
  const lightLine = (row, color, amount) => {
    row.style.borderLeftColor = amount > 0 ? color : "transparent";
    row.style.background = amount > 0 ? `color-mix(in srgb, ${color} ${Math.round(26 * amount)}%, transparent)` : "transparent";
  };

  // ---- the page every layout shares: title, step caption, spoken words, hook, outro ----
  function subtitles(spec, plan, t, si) {
    const step = spec.steps[si], w = plan.steps[si];
    if (!step || !step.say || spec.captions === false) return "";
    const words = String(step.say).split(/\s+/).filter(Boolean), size = words.length > 18 ? 4 : 3;
    const chunks = []; for (let i = 0; i < words.length; i += size) chunks.push(words.slice(i, i + size));
    const said = ((spec._timing || {}).steps_said || [])[si];
    const at = chunks.map((_, k) => (said && said.words && said.words.length
      ? said.words[Math.min(said.words.length - 1, Math.round(((k * size) / words.length) * said.words.length))]
      : (k * Math.max(0.5, (w.end - w.start) * 0.94)) / chunks.length));
    let k = 0; while (k + 1 < chunks.length && t - w.start >= at[k + 1]) k++;
    // The word being said right now is the one in colour.
    return Fx.karaoke(chunks[k], k * size, words.length, said, t - w.start, at[k], at[k + 1] ?? (w.end - w.start));
  }

  // What to show when a spec has no content of its own: one short line per step.
  const ideas = (spec, max = 4) => spec.steps.slice(0, max).map((s, i) => String(s.caption || s.say || `Step ${i + 1}`).slice(0, 18));

  function layout({ build, render }) {
    let spec = null, plan = null, state = null;
    window.setSpec = (given) => {
      spec = { ...given, steps: list(given.steps).map((s) => s || {}) };
      // The renderer always sends _plan; this is only for opening a template by hand.
      plan = spec._plan || {
        hook_end: spec.hook ? 2.4 : 0.4, outro_start: (spec.hook ? 2.4 : 0.4) + spec.steps.length * 4, end: (spec.hook ? 2.4 : 0.4) + spec.steps.length * 4 + 1,
        steps: spec.steps.map((_, i) => ({ start: (spec.hook ? 2.4 : 0.4) + i * 4, end: (spec.hook ? 2.4 : 0.4) + (i + 1) * 4, cue: (spec.hook ? 2.4 : 0.4) + i * 4 })),
      };
      const L = spec.look, C = L.code;
      const mix = (c, pct) => `color-mix(in srgb, ${c} ${pct}%, transparent)`;
      const vars = {
        "--ink": L.ink, "--muted": L.muted, "--acc": L.accent, "--acc2": L.accent2, "--acc-ink": inkOn(L.accent), "--ok": L.success, "--bad": L.danger,
        "--surface": L.surface, "--line": mix(L.ink, 18), "--chip": mix(L.ink, 8),
        "--code-bg": C.bg, "--code-bar": C.bar, "--code-line": C.line, "--code-ink": C.ink, "--num": C.num,
        "--kw": C.kw, "--ty": C.ty, "--st": C.st, "--cm": C.cm, "--nu": C.nu,
      };
      for (const [k, v] of Object.entries(vars)) document.documentElement.style.setProperty(k, v);
      document.body.classList.toggle("light", !L.dark);
      document.body.style.background = backdropCss(L);
      const words = String(spec.hook || "").split(" ");
      document.body.innerHTML = `
        <div id="title"><div class="t1">${esc(spec.title_top)}</div><div class="t2">${esc(spec.title_bottom)}</div></div>
        <div id="stepcap"></div><div id="stage"></div><div id="subs"><span></span></div>
        <div id="hook"><div class="card">${Fx.hookHtml(words)}</div></div>`;
      document.querySelectorAll("#title div").forEach((e) => { e.style.width = "1000px"; e.style.overflow = "hidden"; fit(e, 40, false); });
      // A very long unbroken word shrinks the hook (then breaks) instead of leaving its card.
      fit($("#hook .card"), 48);
      Fx.bigHookInit(spec.hook && spec.opening === "big" ? words : null, L);
      state = build(spec, $("#stage"), plan) || {};
      window.renderFrame(0);
    };
    window.renderFrame = (t) => {
      if (!spec) return;
      // While the hook is spoken, the stage already shows the result (state.peek, or the
      // finished picture), then rewinds to build it. The video ends on that same picture.
      const intro = !!spec.hook && t < plan.hook_end;
      const at = intro ? (state.peek ?? plan.outro_start - 0.05) : t;
      let si = -1; plan.steps.forEach((s, i) => { if (at >= s.start) si = i; });
      // The hook is on screen from the very first frame, above the picture.
      const hookA = spec.hook ? 1 - ease(prog(t, plan.hook_end - 0.25, 0.25)) : 0;
      $("#hook").style.opacity = hookA;
      $("#hook .card").style.transform = `scale(${0.94 + 0.06 * back(prog(t, 0, 0.5))})`;
      Fx.hookPop($("#hook .card"), t);
      Fx.bigHook(t, plan.hook_end);
      drawBanner(t, spec.outro !== "" ? Math.max(plan.hook_end, plan.outro_start - 1) : null, spec.brand, spec.outro);
      const cap = $("#stepcap"), step = spec.steps[si];
      const text = step ? step.caption || "" : "";
      if (cap.__t !== text) { cap.__t = text; cap.__h = null; cap.textContent = text; cap.style.fontSize = ""; cap.style.whiteSpace = ""; fit(cap); }
      // The headline types out letter by letter (sized above on the whole line).
      const typedCap = spec.typewriter === false || !step ? Fx.typeHtml(text, 0, null) : Fx.typeHtml(text, t, plan.steps[si].start);
      if (cap.__h !== typedCap) { cap.__h = typedCap; cap.innerHTML = typedCap; }
      const capA = step ? easeOut(prog(t, plan.steps[si].start, 0.3)) : 0;
      cap.style.opacity = capA * (1 - hookA);
      cap.style.transform = `translateY(${(1 - capA) * 20}px)`;
      // A quick dip hides the cut from the preview back to the start.
      const dip = spec.hook ? clamp(Math.abs(t - plan.hook_end) / 0.2) : 1;
      $("#title").style.opacity = 1 - hookA;
      // A small push in as the second sentence starts, so the picture doesn't sit still.
      const mid = plan.steps[si]?.mid;
      const zoom = intro ? Fx.punch(t, plan.hook_end) : Fx.drift(at, plan.steps[si]?.start, plan.steps[si]?.end);
      const push = `scale(${zoom * (1 + (intro || mid == null ? 0 : Fx.PUSH * ease(prog(at, mid, 0.5))))})`;
      // Each new step comes in with a quick move and a band of light (engine/sfx.py adds the whoosh).
      const from = intro || si < 0 ? null : plan.steps[si].start;
      Fx.apply($("#stage"), at, from, si, push, dip);
      Fx.sweep(at, from, !spec.look.dark);
      const line = intro ? "" : subtitles(spec, plan, t, si);
      html($("#subs span"), line);
      $("#subs").style.opacity = line ? 1 - hookA : 0;
      render(at, { spec, plan, si, state });
    };
    window.__ready = true;
  }

  return { $, clamp, lerp, ease, easeOut, back, prog, esc, list, typed, count, pulse, html, fit, highlight, icon, grid, route, arrow, codeBlock, lightLine, ideas, layout };
})();
