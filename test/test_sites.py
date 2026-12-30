"""The new parts of ClipDeck against the real sites: public pages, a public chat, and one short piece of a running stream that is deleted again."""
import json, sys, time
from pathlib import Path
import engine, live, services
def timed(name, f):
    t = time.time()
    try: r = f(); print(f"{time.time()-t:6.1f} s  {name}: {r}", flush=True); return r
    except Exception as e: print(f"{time.time()-t:6.1f} s  {name}: {type(e).__name__}: {str(e)[:300]}", flush=True)
print("deno: go")
who = next((c for c in ("jynxzi", "xqc", "caseoh_", "kaicenat", "zackrawrr", "hasanabi", "gmhikaru", "lirik") if (timed("running " + c, lambda: services.running(c)) or {}).get("recording")), None)
if who:
    info, got = services.running(who), []
    chat = live.Chat(who, got.append)
    time.sleep(100); p = chat.picture()
    print("chat:", chat.count, "messages, connected", p["connected"], "rate", p["rate"], "usual", p["usual"], "line", p["line"], "still learning", p["learning"], "bars", [b for b in p["graph"] if b][-12:], "moments", got, flush=True); chat.stop()
    now = time.time(); into = now - info["started"]; out = Path("piece.mp4")
    print("into the stream", round(into), "category", info["category"])
    timed("cut the last 45 s out of the running stream", lambda: (services.take_running(info["recording"], out, into - 50, into - 5), engine.probe(out), out.stat().st_size))
    if out.exists():
        db = engine.loudness(out, 1.0); print("sound", len(db), "s, loudest", round(float(max(db)), 1), "dB"); out.unlink()
    timed("a viewer's clip near a moment", lambda: [(round(c["at"] - now), c["seconds"], c["views"]) for c in sorted(services.top_clips(who), key=lambda c: -(c["at"] or 0))][:3])
st = lambda p: {"login": "jynxzi", "name": "Jynxzi", "links": json.dumps({"youtube": "https://www.youtube.com/@Jynxzi", "kick": "https://kick.com/xqc"}), "platforms": json.dumps([p])}
for p in ("youtube", "twitch", "kick"):
    timed("newest finished stream on " + p, lambda p=p: (lambda v: v and (v["id"], (v.get("title") or "")[:40], v.get("duration"), v.get("timestamp"), [c.get("title") for c in v["chapters"]][:4]))(services.finished_stream(st(p), p)))
clips = timed("clips", lambda: len(services.top_clips("jynxzi")))
timed("which game", lambda: [(c["title"][:24], services.category_of({**c, "platform": "twitch"})) for c in services.top_clips("jynxzi")[:5]])
v = services.finished_stream(st("youtube"), "youtube")
timed("transcript", lambda: (lambda w: (len(w), w[:2]))(services.transcript(v, Path("."))))
