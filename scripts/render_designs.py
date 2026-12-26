"""Designs gallery: one still for every layout x look, drawn by the real renderer.

Nobody draws a design by hand. The layouts are the ones the Make videos
workflow offers (its "format" choices), and the looks are engine/looks.py, so
a new layout or look shows up in the gallery on the next run by itself.

    python scripts/render_designs.py --list                  # layouts, as JSON (for the workflow matrix)
    python scripts/render_designs.py --layouts grid,story --out designs
    python scripts/render_designs.py --merge designs         # write designs/designs.json for the board

Each layout's sample spec comes from, in order:
  1. scripts/samples/design_<layout>.json (add one to choose the sample yourself)
  2. scripts/samples/<layout>*.json
  3. a sample in scripts/sample_cheatsheets.py whose layout (or format) is <layout>
  4. the LINQ story sample, with "layout": <layout>
A layout that fails to draw is listed with its error, and the rest go on.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SAMPLES = ROOT / "scripts" / "samples"
WIDTH = 432  # stills are shown small on the board; 432x768 JPEGs keep the branch light

LABELS = {
    "story": "3D story", "editor": "Code editor", "versus": "Versus", "grid": "Cheat sheet grid",
    "spotlight": "Spotlight list", "flowchart": "Flowchart", "terminal": "Terminal",
    "whiteboard": "Whiteboard", "archmap": "Architecture map", "bugfix": "Bug fix",
    "beforeafter": "Before / after", "chat": "Chat demo",
    "quiz": "Quiz", "mythfact": "Myth vs fact", "timeline": "Timeline", "stats": "Stats chart",
    "mindmap": "Mind map", "mobile": "Mobile screens", "devtools": "Browser DevTools",
    "datatable": "Data table",
    "layers": "3D layer stack", "packet": "3D packet journey", "memory": "3D memory",
    "pods": "3D containers and pods", "datastruct": "3D data structures", "cloudcity": "3D cloud city",
    "breakfix": "Break it, fix it", "countdown": "Top 3 countdown",
}


def layouts() -> list[str]:
    """The layouts the Make videos workflow can make, in its order."""
    text = (ROOT / ".github" / "workflows" / "make-videos.yml").read_text(encoding="utf-8")
    m = re.search(r"^\s+format:\s*\n(?:\s+\w+:.*\n)*?\s+options:\s*\[([^\]]*)\]", text, re.M)
    if not m:
        raise SystemExit("couldn't find the format options in make-videos.yml")
    names = [n.strip().strip("'\"") for n in m.group(1).split(",")]
    return [n for n in names if n and n != "explainer"]


def sample_for(layout: str) -> dict:
    own = SAMPLES / f"design_{layout}.json"
    files = [own] if own.exists() else sorted(SAMPLES.glob(f"{layout}*.json"))
    if files:
        return json.loads(files[0].read_text(encoding="utf-8"))
    from scripts.sample_cheatsheets import ALL

    for spec in ALL.values():
        if spec.get("layout") == layout or (not spec.get("layout") and spec.get("format") == layout):
            return copy.deepcopy(spec)
    base = json.loads((SAMPLES / "story_linq_groupby.json").read_text(encoding="utf-8"))
    if layout == "story":
        return base
    return {**base, "layout": layout}


def render(layout_names: list[str], out: Path) -> None:
    from engine import looks
    from engine.cheatsheet_renderer import render_cheatsheet

    out.mkdir(parents=True, exist_ok=True)
    for layout in layout_names:
        items = []
        try:
            base = sample_for(layout)
        except Exception as exc:  # noqa: BLE001
            base, why = None, f"no sample: {exc}"
        for name in looks.LOOKS:
            item = {"layout": layout, "look": name, "file": f"{layout}__{name}.jpg"}
            t0 = time.time()
            try:
                if base is None:
                    raise RuntimeError(why)
                spec = {k: v for k, v in copy.deepcopy(base).items() if not k.startswith("_")}
                spec.setdefault("format", "story" if spec.get("steps") or spec.get("layout") else "grid")
                spec["look"] = looks.by_name(name)
                with tempfile.TemporaryDirectory() as tmp:
                    poster = Path(tmp) / "poster.png"
                    # fps=1: the real renderer, but only a few frames; the poster frame is the still.
                    render_cheatsheet(spec=spec, work_dir=Path(tmp), out_mp4=Path(tmp) / "v.mp4", fps=1,
                                      poster_png=poster, voice=None)
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(poster), "-vf", f"scale={WIDTH}:-2",
                                    "-q:v", "4", str(out / item["file"])], check=True)
                item["ok"] = True
            except Exception as exc:  # noqa: BLE001
                item.update(ok=False, error=str(exc)[:300])
            print(f"[designs] {layout} x {name}: {'ok' if item['ok'] else item['error']} ({time.time() - t0:.0f} s)",
                  flush=True)
            items.append(item)
        (out / f"_{layout}.json").write_text(json.dumps(items, indent=1), encoding="utf-8")


def merge(out: Path, commit: str = "") -> dict:
    from engine import looks

    items = []
    for part in sorted(out.glob("_*.json")):
        items += json.loads(part.read_text(encoding="utf-8"))
        part.unlink()
    order = layouts()
    found = sorted({i["layout"] for i in items}, key=lambda n: order.index(n) if n in order else len(order))
    manifest = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "commit": commit,
        "layouts": [{"name": n, "label": LABELS.get(n, n.replace("_", " ").capitalize())} for n in found],
        "looks": [{"name": n, "dark": bool(l.get("dark")), "accent": l.get("accent"), "backdrop": l.get("backdrop")}
                  for n, l in looks.LOOKS.items()],
        "items": items,
    }
    (out / "designs.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    ok = sum(1 for i in items if i.get("ok"))
    print(f"[designs] {ok} of {len(items)} stills drawn")
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true", help="print the layouts as JSON")
    ap.add_argument("--layouts", default="", help="comma-separated layouts to draw (default: all)")
    ap.add_argument("--out", default="designs")
    ap.add_argument("--merge", metavar="DIR", help="combine the per-layout lists in DIR into designs.json")
    ap.add_argument("--commit", default="")
    args = ap.parse_args()
    if args.list:
        print(json.dumps(layouts()))
    elif args.merge:
        merge(Path(args.merge), args.commit)
    else:
        render([n for n in args.layouts.split(",") if n] or layouts(), Path(args.out))


if __name__ == "__main__":
    main()
