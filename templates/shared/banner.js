// The subscribe banner: the last moments of every Short, where the hook was at the start,
// so the finished picture stays visible and the video loops back cleanly.
(() => {
  const css = `#banner { position: absolute; left: 40px; top: 192px; width: 1000px; height: 260px; box-sizing: border-box; z-index: 50; opacity: 0; pointer-events: none;
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 20px; padding: 0 30px; border-radius: 36px; text-align: center;
      background: var(--panel, var(--surface, #161b26)); color: var(--panel-ink, var(--ink, #fff)); border: 4px solid var(--acc, #ffc83d); box-shadow: 0 30px 90px rgba(0,0,0,.45); }
    #banner .big { font-size: 60px; font-weight: 900; line-height: 1.14; max-height: 140px; overflow: hidden; overflow-wrap: anywhere; }
    #banner .btn { padding: 18px 54px; border-radius: 60px; background: #ff3d3d; color: #fff; font-size: 44px; font-weight: 900; }`;
  const clamp = (x) => Math.min(1, Math.max(0, x));
  // draw(now, start, brand): hidden before `start`; pass start = null for no banner.
  window.drawBanner = (now, start, brand) => {
    let el = document.getElementById("banner");
    if (start === null || start === undefined) { if (el) el.style.opacity = 0; return; }
    if (!el) {
      if (!document.getElementById("banner-css")) document.head.insertAdjacentHTML("beforeend", `<style id="banner-css">${css}</style>`);
      el = document.body.appendChild(document.createElement("div"));
      el.id = "banner";
      el.innerHTML = '<div class="big"></div><div class="btn">&#9654; SUBSCRIBE</div>';
    }
    const big = `Subscribe to ${brand || "Tech Yatra"}`;
    if (el.firstChild.textContent !== big) el.firstChild.textContent = big;
    const u = clamp((now - start) / 0.35), a = u < 0.5 ? 2 * u * u : 1 - Math.pow(-2 * u + 2, 2) / 2;
    el.style.opacity = a;
    el.style.transform = `translateY(${(a - 1) * 40}px)`;
    el.lastChild.style.transform = `scale(${1 + 0.06 * (0.5 - 0.5 * Math.cos(Math.max(0, now - start - 0.35) * 7.5))})`;
  };
})();
