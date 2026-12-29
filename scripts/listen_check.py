"""Temporary: transcribe Shorts with Whisper (word level) to find misspoken words."""
import json, sys
from pathlib import Path
from faster_whisper import WhisperModel

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
model = WhisperModel("large-v3", device="cpu", compute_type="int8")
for wav in sorted(src.glob("*.wav")):
    segs, _ = model.transcribe(str(wav), language="hi", word_timestamps=True, beam_size=5, vad_filter=False)
    words = []
    for s in segs:
        for w in s.words:
            words.append({"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2), "p": round(w.probability, 2)})
    (out / f"{wav.stem}.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    print(wav.stem, " ".join(x["w"] for x in words), flush=True)
