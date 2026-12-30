"""Two real streams that have nothing to do with each other: finding their recordings at one moment works, and ClipDeck must not take them for a pair. The pieces are deleted again."""
import time
from pathlib import Path
import engine, services
def timed(name, f):
    t = time.time()
    try: r = f(); print(f"{time.time()-t:6.1f} s  {name}: {r}", flush=True); return r
    except Exception as e: print(f"{time.time()-t:6.1f} s  {name}: {type(e).__name__}: {str(e)[:300]}", flush=True)
print("deno: go")
when, got = time.time() - 400, []
for who in ("xqc", "caseoh_", "kaicenat", "zackrawrr", "hasanabi", "gmhikaru", "lirik", "summit1g", "shroud", "botezlive", "chess", "sodapoppin", "moonmoon"):
    rec = timed("recording of " + who, lambda: services.recording_at(who, when))
    if rec:
        out = Path(who + ".mp4"); start = when - rec["started"]
        timed("two minutes of " + who, lambda: (services.take_running(rec["url"], out, start - 60, start + 60, most=720), engine.probe(out))[1])
        if out.exists(): got.append(out)
    if len(got) == 2: break
if len(got) == 2:
    timed("on a call? (must be None)", lambda: engine.on_a_call(got[0], got[1]))
    timed("with itself, five seconds apart (must be about 5)", lambda: (engine.ffmpeg("-ss", "5", "-i", got[0], "-t", "100", "-c:a", "aac", "-vn", "late.m4a"), engine.on_a_call("late.m4a", got[0]))[1])
    for f in got: timed("face cam of " + f.stem, lambda: engine.cam_of(f))
for f in [*got, Path("late.m4a")]: f.unlink(missing_ok=True)
