// The end banner: the last moments of every Short, where the hook was at the start, while the
// voice asks the comment question and for a comment and subscribe (engine/narration.py cta_lines).
// It shows the script's comment question ("outro") above Like, Share and Subscribe buttons.
(() => {
  const css = `#banner { position: absolute; left: 40px; top: 192px; width: 1000px; min-height: 260px; box-sizing: border-box; z-index: 50; opacity: 0; pointer-events: none;
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 22px; padding: 28px 30px; border-radius: 36px; text-align: center;
      background: var(--panel, var(--surface, #161b26)); color: var(--panel-ink, var(--ink, #fff)); border: 4px solid var(--acc, #ffc83d); box-shadow: 0 30px 90px rgba(0,0,0,.45); }
    #banner .q { font-size: 50px; font-weight: 900; line-height: 1.14; max-height: 120px; overflow: hidden; overflow-wrap: anywhere; }
    #banner .q:empty { display: none; }
    #banner .row { display: flex; gap: 18px; align-items: center; justify-content: center; }
    #banner .pill { padding: 16px 34px; border-radius: 60px; font-size: 40px; font-weight: 900; border: 4px solid var(--acc, #ffc83d); color: var(--panel-ink, var(--ink, #fff)); }
    #banner .pill.sub { background: #ff3d3d; border-color: #ff3d3d; color: #fff; padding: 16px 44px; }`;
  const clamp = (x) => Math.min(1, Math.max(0, x));
  // draw(now, start, brand, question): hidden before `start`; pass start = null for no banner.
  window.drawBanner = (now, start, brand, question) => {
    let el = document.getElementById("banner");
    if (start === null || start === undefined) { if (el) el.style.opacity = 0; return; }
    if (!el) {
      if (!document.getElementById("banner-css")) document.head.insertAdjacentHTML("beforeend", `<style id="banner-css">${css}</style>`);
      el = document.body.appendChild(document.createElement("div"));
      el.id = "banner";
      el.innerHTML = '<div class="q"></div><div class="row"><div class="pill">LIKE</div><div class="pill">SHARE</div><div class="pill sub">&#9654; SUBSCRIBE</div></div>';
    }
    const q = String(question || "").trim();
    const qEl = el.querySelector(".q");
    if (qEl.textContent !== q) qEl.textContent = q;
    el.title = brand || "Tech Yatra";
    const u = clamp((now - start) / 0.35), a = u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2;
    el.style.opacity = a;
    el.style.transform = `translateY(${(a - 1) * 40}px)`;
    // The three buttons pulse one after another: like, share, subscribe.
    el.querySelectorAll(".pill").forEach((b, i) => {
      const k = Math.max(0, now - start - 0.35 - i * 0.25);
      b.style.transform = `scale(${1 + 0.06 * (0.5 - 0.5 * Math.cos(k * 7.5))})`;
    });
  };
})();
