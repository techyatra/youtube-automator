"""TEMP: re-voice real queued Shorts with the fixed text (spends ElevenLabs credits). Posts nothing."""
import copy, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from engine import cheatsheet_renderer, elevenlabs_voice as el, layouts, narration, voice_text  # noqa: E402

def main() -> None:
    settings = json.loads((ROOT / "config" / "settings.example.json").read_text(encoding="utf-8"))
    out = Path(sys.argv[2]).resolve(); out.mkdir(parents=True, exist_ok=True)
    name = Path(sys.argv[1]).stem
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    for k in [k for k in spec if k.startswith("_") or k == "voice_used"]:
        spec.pop(k)
    before = copy.deepcopy(spec)
    voice_text.tidy_spec(spec)
    for s in spec.get("services") or []:  # the label as the fixed cleaner would cut it
        if s.get("label") == "Azure Functio":
            s["label"] = layouts._text("Azure Functions", 13)
    changes = []
    for a, b in zip([before.get("hook_voice") or before.get("hook")] + [x.get("voice") or x.get("say") for x in before.get("steps", [])],
                    [spec.get("hook_voice") or spec.get("hook")] + [x.get("voice") or x.get("say") for x in spec.get("steps", [])]):
        if el.spoken_text(a) != el.spoken_text(b) or a != b:
            changes.append({"before": el.spoken_text(a), "after": el.spoken_text(b)})
    left = el.Session(settings.get("elevenlabs")).credits_left()
    cheatsheet_renderer.render_cheatsheet(spec=spec, work_dir=out / f"{name}-work", out_mp4=out / f"{name}-after.mp4",
                                          poster_png=out / f"{name}-after.png", voice=narration.clone(settings))
    after_left = el.Session(settings.get("elevenlabs")).credits_left()
    report = {"name": name, "credits_before": left, "credits_after": after_left, "changes": changes,
              "voice_used": spec.get("voice_used"), "seconds": (spec.get("_timing") or {}).get("end")}
    (out / f"{name}-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print("REPORT", json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":  # the renderer starts worker processes that import this file
    main()
