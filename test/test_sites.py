"""Why does a piece of a long stream arrive without sound? Cuts a few short pieces with ClipDeck's own functions and looks inside. The pieces are deleted again."""
import json, subprocess, sys, time
from pathlib import Path
import engine, services
def inside(f):
    t = subprocess.run([engine.FFMPEG, "-hide_banner", "-i", str(f)], capture_output=True, text=True, errors="replace").stderr
    return [l.strip()[:150] for l in t.splitlines() if "Stream #" in l or "Duration" in l]
def timed(name, f):
    t = time.time()
    try: r = f(); print(f"{time.time()-t:6.1f} s  {name}: {r}", flush=True); return r
    except Exception as e: print(f"{time.time()-t:6.1f} s  {name}: {type(e).__name__}: {str(e)[:400]}", flush=True)
print("deno: go")
st = lambda p: {"login": "jynxzi", "name": "Jynxzi", "links": json.dumps({"youtube": "https://www.youtube.com/@Jynxzi", "kick": "https://kick.com/xqc"}), "platforms": json.dumps([p])}
for p in ("twitch", "kick"):
    v = timed("stream on " + p, lambda p=p: services.finished_stream(st(p), p))
    if not v: continue
    full = services.look(v["url"])
    print("formats", [(f.get("format_id"), f.get("protocol"), f.get("ext"), f.get("vcodec"), f.get("acodec"), f.get("height")) for f in full.get("formats") or []][-8:], flush=True)
    for at in (60, 3000, 9000):
        out = Path(f"{p}{at}.mp4")
        timed(f"download() at {at}", lambda: (services.download(v["url"], out, at, at + 40), out.stat().st_size, inside(out), "loudness", len(engine.loudness(out, 1.0)))[1:])
        out.unlink(missing_ok=True)
    timed("take_running() at 9000", lambda: (services.take_running(v["url"], out, 9000, 9040), out.stat().st_size, inside(out), "loudness", len(engine.loudness(out, 1.0)))[1:])
    out.unlink(missing_ok=True)
