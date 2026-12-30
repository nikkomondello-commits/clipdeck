"""Cuts short pieces out of the same finished stream with ClipDeck's own functions and checks that they have sound. The pieces are deleted again."""
import json, subprocess, time
from pathlib import Path
import engine, services
def inside(f):
    t = subprocess.run([engine.FFMPEG, "-hide_banner", "-i", str(f)], capture_output=True, text=True, errors="replace").stderr
    return [l.strip().split(": ", 1)[1][:60] for l in t.splitlines() if "Stream #" in l]
def timed(name, f):
    t = time.time()
    try: r = f(); print(f"{time.time()-t:6.1f} s  {name}: {r}", flush=True); return r
    except Exception as e: print(f"{time.time()-t:6.1f} s  {name}: {type(e).__name__}: {str(e)[:400]}", flush=True)
print("deno: go")
st = lambda p: {"login": "jynxzi", "name": "Jynxzi", "links": json.dumps({"kick": "https://kick.com/xqc"}), "platforms": json.dumps([p])}
for p in ("twitch", "kick"):
    v = services.finished_stream(st(p), p)
    full = services.look(v["url"]); f = [f for f in full["formats"] if f.get("height") == 480][-1]
    for at in (60, 9000):
        out = Path(f"{p}{at}.mp4")
        timed(f"{p}: ClipDeck now, at {at}", lambda: (services.download(v["url"], out, at, at + 40), out.stat().st_size, inside(out), "seconds of sound", len(engine.loudness(out, 1.0)))[1:])
        out.unlink(missing_ok=True)
        # the way it was: ffmpeg jumps into the stream and copies
        subprocess.run([engine.FFMPEG, "-y", "-loglevel", "error", "-ss", str(at), "-t", "40", "-i", f["url"], "-c", "copy", "-f", "mp4", str(out)], timeout=300)
        timed(f"{p}: the old way, at {at}", lambda: (out.stat().st_size, inside(out), "seconds of sound", len(engine.loudness(out, 1.0))))
        out.unlink(missing_ok=True)
twitch = services.finished_stream(st("twitch"), "twitch")
t = time.time(); found = services.stream_moments(twitch, Path("."), 3, "chess"); print(f"{time.time()-t:6.1f} s  loudest chess moments of the whole stream:", [(services.clock(m["start"]), m["known"]) for m in found])
