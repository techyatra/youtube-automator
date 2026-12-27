"""QA pass on the board (docs/index.html) in demo mode.

Checks every tab at phone, tablet and desktop widths in Chromium, Firefox and
WebKit (Safari's engine): horizontal overflow, cut-off text, tap target sizes,
font sizes, heading order, colour contrast, labels and alt text, keyboard
focus, scrolling, zoom (as narrower layouts), landscape phones, layout shift,
console errors and load time on a throttled 4G connection.

Writes output/_qa/report.json and screenshots to output/_qa/. Posts nothing.
"""

from __future__ import annotations

import json
import sys
import time
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output" / "_qa"
TABS = ["home", "videos", "learn", "channel", "goal", "next", "ideas", "suggestions", "create", "designs", "settings", "howitworks", "questions", "aistatus"]
# The Designs tab reads stills from a branch; runs on claude/ branches check the preview stills.
_STILLS = os.environ.get("DESIGNS_STILLS") or ("claude/designs-preview" if os.environ.get("GITHUB_REF_NAME", "").startswith("claude/") else "designs-stills")
EXTRA = {"designs": f"&stills={_STILLS}"}
WIDTHS = {320: 640, 375: 812, 414: 896, 768: 1024, 1024: 768, 1440: 900, 1920: 1080}
PHONE = {320, 375, 414}

CHECK_JS = r"""
() => {
  const vw = document.documentElement.clientWidth;
  const vis = (el) => { const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none" && el.closest("section:not(.on)") === null; };
  const name = (el) => (el.id ? "#" + el.id : el.tagName.toLowerCase() + (el.className && typeof el.className === "string" ? "." + el.className.trim().split(/\s+/).slice(0, 2).join(".") : "")) + ((el.innerText || el.value || el.getAttribute("aria-label") || "").trim() ? ` "${(el.innerText || el.value || el.getAttribute("aria-label")).trim().slice(0, 30)}"` : "");
  const out = { overflow_x: document.documentElement.scrollWidth - vw, wide: [], cut: [], small_targets: [], small_text: [], low_contrast: [], headings: [], unlabeled: [], no_alt: [], close_targets: [] };
  const all = [...document.querySelectorAll("body *")].filter(vis);
  for (const el of all) {
    const r = el.getBoundingClientRect();
    if (r.right > vw + 1 && getComputedStyle(el).position !== "fixed" && !el.closest("nav")) out.wide.push(name(el) + ` right=${Math.round(r.right)}`);
    const cs = getComputedStyle(el);
    if ((cs.overflow === "hidden" || cs.overflowX === "hidden") && el.scrollWidth > el.clientWidth + 2 && cs.textOverflow !== "ellipsis" && el.children.length === 0) out.cut.push(name(el));
    const own = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (own) {
      const fs = parseFloat(cs.fontSize);
      if (fs < 12) out.small_text.push(`${name(el)} ${fs}px`);
      // contrast against the first solid background up the tree
      const rgb = (s) => (s.match(/[\d.]+/g) || []).map(Number);
      let bgEl = el, bg = null, grad = false;
      while (bgEl) { const b = getComputedStyle(bgEl); if (b.backgroundImage && b.backgroundImage !== "none") { grad = true; break; }
        const c = rgb(b.backgroundColor); if (c.length >= 3 && (c[3] === undefined || c[3] > 0.9)) { bg = c; break; } bgEl = bgEl.parentElement; }
      if (!grad) {
        bg = bg || [255, 255, 255]; const fg = rgb(cs.color);
        const L = (c) => { const [r, g, b] = c.slice(0, 3).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
        const ratio = (Math.max(L(fg), L(bg)) + 0.05) / (Math.min(L(fg), L(bg)) + 0.05);
        const large = fs >= 24 || (fs >= 18.66 && parseInt(cs.fontWeight) >= 700);
        if (ratio < (large ? 3 : 4.5)) out.low_contrast.push(`${name(el)} ${ratio.toFixed(2)}:1 fg rgb(${fg.slice(0,3)}) bg rgb(${bg.slice(0,3)}) ${fs}px`);
      }
    }
  }
  const targets = [...document.querySelectorAll("button, a[href], input, select, textarea, [role=button], nav button, .chips.filt span")].filter(vis);
  for (const t of targets) { const r = t.getBoundingClientRect(); if (r.width < 44 || r.height < 44) out.small_targets.push(`${name(t)} ${Math.round(r.width)}x${Math.round(r.height)}`); }
  for (let i = 0; i < targets.length; i++) for (let j = i + 1; j < targets.length; j++) {
    const a = targets[i].getBoundingClientRect(), b = targets[j].getBoundingClientRect();
    const gapX = Math.max(b.left - a.right, a.left - b.right), gapY = Math.max(b.top - a.bottom, a.top - b.bottom);
    if (gapX < 8 && gapY < 8 && !(gapX < 0 && gapY < 0) && out.close_targets.length < 15) out.close_targets.push(`${name(targets[i])} / ${name(targets[j])}`);
    if (gapX < 0 && gapY < 0) out.close_targets.push(`OVERLAP ${name(targets[i])} / ${name(targets[j])}`);
  }
  out.headings = [...document.querySelectorAll("h1,h2,h3,h4")].filter(vis).map((h) => `${h.tagName} ${parseFloat(getComputedStyle(h).fontSize)}px ${h.innerText.trim().slice(0, 40)}`);
  for (const f of [...document.querySelectorAll("input, select, textarea")].filter(vis)) {
    const lab = (f.id && document.querySelector(`label[for="${f.id}"]`)) || f.closest("label") || f.getAttribute("aria-label");
    if (!lab) out.unlabeled.push(name(f) + ` type=${f.type}`);
  }
  out.no_alt = [...document.querySelectorAll("img")].filter(vis).filter((i) => !i.hasAttribute("alt")).map(name);
  out.doc_height = document.documentElement.scrollHeight;
  return out;
}
"""

FOCUS_JS = r"""
() => { const el = document.activeElement; if (!el || el === document.body) return null; const cs = getComputedStyle(el);
  return { el: (el.id ? "#" + el.id : el.tagName.toLowerCase()) + " " + (el.innerText || el.value || "").trim().slice(0, 25),
           visible: (cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0) || (cs.boxShadow && cs.boxShadow !== "none") }; }
"""


def cap(lst, n=12):
    return sorted(set(lst))[:n] + ([f"... {len(set(lst)) - n} more"] if len(set(lst)) > n else [])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    url = (ROOT / "docs" / "index.html").as_uri()
    report: dict = {"pages": {}, "focus": {}, "console": {}, "perf": {}, "browsers": {}, "dialog": {}}
    with sync_playwright() as p:
        engines = {"chromium": p.chromium, "firefox": p.firefox, "webkit": p.webkit}
        for bname, engine in engines.items():
            browser = engine.launch()
            widths = WIDTHS if bname == "chromium" else {375: 812, 1440: 900}
            for w, h in widths.items():
                ctx = browser.new_context(viewport={"width": w, "height": h}, is_mobile=(w in PHONE and bname != "firefox"),
                                          has_touch=w in PHONE)
                page = ctx.new_page()
                logs: list[str] = []
                page.on("console", lambda m: logs.append(f"{m.type}: {m.text}") if m.type in ("error", "warning") else None)
                page.on("pageerror", lambda e: logs.append(f"pageerror: {e}"))
                page.on("requestfailed", lambda r: logs.append(f"failed request: {r.url} {r.failure}"))
                for tab in TABS:
                    page.goto(f"{url}?demo=1&tab={tab}{EXTRA.get(tab, '')}")
                    page.wait_for_timeout(2000 if tab in EXTRA else 500)
                    res = page.evaluate(CHECK_JS)
                    key = f"{bname} {w} {tab}"
                    report["pages"][key] = {k: (cap(v) if isinstance(v, list) and k != "headings" else v) for k, v in res.items()}
                    if bname == "chromium" and (tab in ("home", "videos", "learn", "channel", "ideas", "aistatus") or w in (375, 1440)):
                        page.screenshot(path=str(OUT / f"{bname}_{w}_{tab}_top.png"))
                        if tab in ("home", "videos") and res["doc_height"] > h * 1.3:
                            page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight / 2 - innerHeight / 2)")
                            page.wait_for_timeout(250)
                            page.screenshot(path=str(OUT / f"{bname}_{w}_{tab}_mid.png"))
                            page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
                            page.wait_for_timeout(250)
                            page.screenshot(path=str(OUT / f"{bname}_{w}_{tab}_bottom.png"))
                    elif bname != "chromium" and tab in ("home", "videos"):
                        page.screenshot(path=str(OUT / f"{bname}_{w}_{tab}_top.png"))
                report["console"][f"{bname} {w}"] = cap(logs, 20)
                # keyboard: Tab order and visible focus on the channel tab
                if w in (375, 1440):
                    page.goto(f"{url}?demo=1&tab=home")
                    page.wait_for_timeout(400)
                    order = []
                    for _ in range(14):
                        page.keyboard.press("Tab")
                        f = page.evaluate(FOCUS_JS)
                        if f:
                            order.append(f)
                    report["focus"][f"{bname} {w}"] = order
                    if bname == "chromium":
                        page.screenshot(path=str(OUT / f"{bname}_{w}_focus.png"))
                    # dialog: open Upload now on the first queued video, check Esc and inner scroll
                    page.goto(f"{url}?demo=1&tab=videos")
                    page.wait_for_timeout(400)
                    btn = page.locator("#queueList [data-act=upload]").first
                    if btn.count():
                        btn.click()
                        page.wait_for_timeout(300)
                        dlg = page.evaluate("() => { const d = document.querySelector('#dlg'); const r = d.getBoundingClientRect(); return {open: d.open, w: Math.round(r.width), h: Math.round(r.height), vw: innerWidth, vh: innerHeight}; }")
                        if bname == "chromium":
                            page.screenshot(path=str(OUT / f"{bname}_{w}_dialog.png"))
                        page.keyboard.press("Escape")
                        page.wait_for_timeout(200)
                        dlg["closed_by_esc"] = not page.evaluate("() => document.querySelector('#dlg').open")
                        report["dialog"][f"{bname} {w}"] = dlg
                ctx.close()
            browser.close()

        # landscape phone and zoom 150% / 200% (as the CSS width a 1280 window has at that zoom)
        browser = p.chromium.launch()
        for label, (w, h) in {"landscape 812x375": (812, 375), "zoom150 of 1280": (853, 600), "zoom200 of 1280": (640, 450)}.items():
            ctx = browser.new_context(viewport={"width": w, "height": h}, has_touch=label.startswith("landscape"))
            page = ctx.new_page()
            for tab in ("home", "videos", "learn", "ideas"):
                page.goto(f"{url}?demo=1&tab={tab}")
                page.wait_for_timeout(400)
                res = page.evaluate(CHECK_JS)
                report["pages"][f"chromium {label} {tab}"] = {k: (cap(v) if isinstance(v, list) and k != "headings" else v) for k, v in res.items()}
                page.screenshot(path=str(OUT / f"chromium_{label.replace(' ', '_')}_{tab}.png"))
            ctx.close()

        # every look (design and colours) on the three main tabs, desktop and phone
        for look in ("theme=command&palette=blue", "theme=command&palette=indigo", "theme=command&palette=orange", "theme=studio", "theme=vivid"):
            name = look.replace("theme=", "").replace("&palette=", "-")
            for w, h in ((1440, 900), (375, 812)):
                ctx = browser.new_context(viewport={"width": w, "height": h}, is_mobile=w < 600)
                page = ctx.new_page()
                for tab in ("home", "videos", "learn"):
                    page.goto(f"{url}?demo=1&tab={tab}&{look}")
                    page.wait_for_timeout(600)
                    page.screenshot(path=str(OUT / f"look_{name}_{w}_{tab}.png"), full_page=w > 600)
                if w < 600 and "command" in look:
                    page.click("#menuBtn")
                    page.wait_for_timeout(400)
                    page.screenshot(path=str(OUT / f"look_{name}_{w}_menu.png"))
                ctx.close()

        # load time and layout shift: throttled 4G and normal
        for net, cond in {"4g": {"offline": False, "latency": 150, "downloadThroughput": 1.6e6 / 8, "uploadThroughput": 0.75e6 / 8},
                          "broadband": None}.items():
            ctx = browser.new_context(viewport={"width": 375, "height": 812}, is_mobile=True)
            page = ctx.new_page()
            cdp = ctx.new_cdp_session(page)
            cdp.send("Network.enable")
            if cond:
                cdp.send("Network.emulateNetworkConditions", cond)
                cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
            page.add_init_script("""window.__cls = 0; new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; }).observe({type: 'layout-shift', buffered: true});""")
            t0 = time.time()
            page.goto(f"{url}?demo=1&tab=channel", wait_until="load")
            load = time.time() - t0
            page.wait_for_timeout(1500)
            nav = page.evaluate("() => { const n = performance.getEntriesByType('navigation')[0]; const p = performance.getEntriesByType('paint'); return {dom: n && Math.round(n.domContentLoadedEventEnd), fcp: (p.find(x => x.name === 'first-contentful-paint') || {}).startTime, bytes: n && n.transferSize}; }")
            report["perf"][net] = {"load_s": round(load, 2), "cls": round(page.evaluate("window.__cls"), 3), **nav,
                                   "html_kb": round((ROOT / "docs" / "index.html").stat().st_size / 1024)}
            ctx.close()
        browser.close()

    (OUT / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps(report["perf"], indent=2))
    bad = {k: v["overflow_x"] for k, v in report["pages"].items() if v["overflow_x"] > 0}
    print("horizontal overflow:", bad or "none")
    sys.exit(0)


if __name__ == "__main__":
    main()
