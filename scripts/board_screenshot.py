"""Screenshots the ConceptReel board (docs/index.html) in demo mode, on a
laptop-sized and a phone-sized screen, for the preview render."""

from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output" / "_smoke_frames"
TABS = ["channel", "goal", "ideas", "suggestions", "create", "queue", "activity", "uploaded", "feedback", "settings", "questions", "learnings"]
SIZES = {"desk": (1280, 900), "phone": (390, 844)}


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
            page.goto(f"{page_url}?demo=1&tab=questions")
            page.wait_for_timeout(500)
            page.evaluate("document.querySelectorAll('#qaList details').forEach((d, i) => { if (i < 3) d.open = true; })")
            page.screenshot(path=str(OUT / f"board_questions_open_{size}.png"), full_page=True)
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
