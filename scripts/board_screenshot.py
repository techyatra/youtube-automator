"""Screenshots the ConceptReel board (docs/index.html) in demo mode, on a
laptop-sized and a phone-sized screen, for the preview render."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output" / "_smoke_frames"
TABS = ["channel", "goal", "ideas", "suggestions", "create", "queue", "activity", "uploaded", "feedback", "settings", "howitworks", "questions", "learnings"]
SIZES = {"desk": (1280, 900), "phone": (390, 844)}
# The Designs tab reads stills from a branch; runs on claude/ branches show the preview stills.
STILLS = os.environ.get("DESIGNS_STILLS") or ("claude/designs-preview" if os.environ.get("GITHUB_REF_NAME", "").startswith("claude/") else "designs-stills")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    page_url = (ROOT / "docs" / "index.html").as_uri()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for size, (w, h) in SIZES.items():
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
            errors: list[str] = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            for tab in TABS:
                page.goto(f"{page_url}?demo=1&tab={tab}")
                page.wait_for_timeout(700)
                page.screenshot(path=str(OUT / f"board_{tab}_{size}.png"), full_page=True)
            # How it works in the other looks, to check its colours follow the board's design.
            for look in ("theme=command&palette=indigo", "theme=command&palette=orange", "theme=studio", "theme=vivid"):
                page.goto(f"{page_url}?demo=1&tab=howitworks&{look}")
                page.wait_for_timeout(500)
                name = look.replace("theme=", "").replace("&palette=", "-")
                page.screenshot(path=str(OUT / f"board_howitworks_{name}_{size}.png"), full_page=True)
            page.goto(f"{page_url}?demo=1&tab=questions")
            page.wait_for_timeout(500)
            page.evaluate("document.querySelectorAll('#qaList details').forEach((d, i) => { if (i < 3) d.open = true; })")
            page.screenshot(path=str(OUT / f"board_questions_open_{size}.png"), full_page=True)
            # Designs gallery: all designs, one layout, then pick one for a new video.
            page.goto(f"{page_url}?demo=1&tab=designs&stills={STILLS}")
            page.wait_for_timeout(2500)
            page.screenshot(path=str(OUT / f"board_designs_{size}.png"), full_page=size == "desk")
            if page.locator("#dLayout option").count() > 1:
                page.select_option("#dLayout", index=1)
                page.wait_for_timeout(1500)
                page.screenshot(path=str(OUT / f"board_designs_filtered_{size}.png"), full_page=True)
                page.click("#dGrid [data-use]:not([disabled])")
                page.wait_for_timeout(1200)
                page.screenshot(path=str(OUT / f"board_designs_picked_{size}.png"))
            if size == "desk":
                page.goto(f"{page_url}?demo=1&tab=uploaded")
                page.wait_for_timeout(700)
                page.click("#aiPill")
                page.wait_for_timeout(400)
                page.screenshot(path=str(OUT / "board_ai_dialog_desk.png"))
                for pal in ("indigo", "orange", "blue"):
                    for tab in ("channel", "queue", "activity"):
                        page.goto(f"{page_url}?demo=1&tab={tab}&palette={pal}")
                        page.wait_for_timeout(700)
                        page.screenshot(path=str(OUT / f"look_{pal}_{tab}.png"), full_page=tab != "channel")
            if size == "phone":
                for pal in ("indigo", "orange", "blue"):
                    page.goto(f"{page_url}?demo=1&tab=channel&palette={pal}")
                    page.wait_for_timeout(500)
                    page.screenshot(path=str(OUT / f"look_{pal}_phone.png"))
                    page.click("#menuBtn")
                    page.wait_for_timeout(400)
                    page.screenshot(path=str(OUT / f"look_{pal}_phone_menu.png"))
            if errors:
                raise SystemExit("Board page errors: " + "; ".join(errors))
            page.close()
        browser.close()
    print("board screenshots saved")


if __name__ == "__main__":
    main()
