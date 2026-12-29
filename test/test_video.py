"""Listens to a spoken sentence with the real speech model, then makes the whole clip, its thumbnail and a format study with ClipDeck's own ffmpeg."""
import json, shutil, sys, time
from pathlib import Path
import engine
W, models = Path(sys.argv[1]), Path(sys.argv[2])
d = W / "work dir"; shutil.rmtree(d, ignore_errors=True); d.mkdir()
engine.ffmpeg("-stream_loop", 1, "-i", W / "src.mp4", "-i", W / "talk.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-shortest", d / "src.mp4")
t = time.time(); words = engine.transcribe(d / "src.mp4", "small", models); said = " ".join(w["t"] for w in words)
print(f"heard in {time.time()-t:.0f} s: {said}"); assert "bullet" in said.lower() and "stream" in said.lower()
json.dumps(words)
for name, spec in (("own", None), ("round", {"auto": False, "shape": "tall", "layers": {"game": {"on": True, "x": 0, "y": 0, "w": 1, "h": 1}, "face": {"on": True, "x": .6, "y": .05, "w": .34, "h": .19, "round": 1}, "hook": {"on": True, "x": .08, "y": .27, "w": .84, "h": .09}, "captions": {"on": True, "x": .05, "y": .66, "w": .9, "h": .05}}})):
    fmt = engine.clean_format(spec) if spec else None; end = words[-1]["b"] + .3
    done = engine.render(d, words, "One bullet left", 0, end, fmt); engine.cover(d, "One bullet", fmt, None) if fmt else engine.cover(d, "One bullet", engine.OWN, None)
    w, h, fps = engine.probe(d / "final.mp4"); print(name, done, w, h, fps, (d / "final.mp4").stat().st_size, (d / "cover.jpg").stat().st_size, engine.encoder()); assert (w, h) == (1080, 1920)
facts, pics = engine.study(d / "final.mp4", d); print(facts, len(pics)); assert len(pics) == 5
