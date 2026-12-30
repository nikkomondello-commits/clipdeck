"""Times ClipDeck's own look at the real sites. Reads public pages only; the one download is a short part of an openly licensed film."""
import json, sys, time, traceback
from pathlib import Path
import services
def timed(name, f):
    t = time.time()
    try: r = f(); print(f"{time.time()-t:6.1f} s  {name}: {r}", flush=True); return r
    except Exception as e: print(f"{time.time()-t:6.1f} s  {name}: {type(e).__name__}: {str(e)[:300]}", flush=True)
import shutil; print("deno:", shutil.which("deno"))
yt = "https://www.youtube.com/@Jynxzi"
for tab in ("streams", "videos"):
    timed("list " + tab, lambda: [(e.get("title", "")[:30], e.get("view_count"), e.get("duration"), e.get("live_status")) for e in services.look(f"{yt}/{tab}", extract_flat=True, playlistend=8)["entries"]])
ids = [e["id"] for e in (services.look(f"{yt}/videos", extract_flat=True, playlistend=6).get("entries") or [])] if "--noyt" not in sys.argv else []
for i in ids[:4]:
    timed("page as now", lambda: (lambda v: (v.get("duration"), v.get("view_count"), "heat", len(v.get("heatmap") or [])))(services.look(f"https://www.youtube.com/watch?v={i}")))
    timed("page, no player", lambda: (lambda v: (v.get("duration"), v.get("view_count"), "heat", len(v.get("heatmap") or [])))(services.look(f"https://www.youtube.com/watch?v={i}", extractor_args={"youtube": {"player_skip": ["js"], "skip": ["hls", "dash", "translated_subs"]}})))
st = {"login": "youtube/jynxzi", "name": "Jynxzi", "links": json.dumps({"youtube": yt, "kick": "https://kick.com/xqc", "tiktok": "https://www.tiktok.com/@jynxzi"}), "platforms": '["youtube"]'}
for p in ("youtube", "kick", "tiktok"):
    timed("from " + p, lambda: [(c["title"][:30], c["views"], c.get("start"), c["seconds"]) for c in services.from_platform(st, p, 7)][:5])
timed("twitch clips", lambda: len(services.top_clips("jynxzi")))
out = Path("part.mp4")
timed("download 35 s", lambda: (services.download("https://www.youtube.com/watch?v=aqz-KE-bpKQ", out, 60, 95), out.stat().st_size)[1])
import engine; timed("it is", lambda: engine.probe(out))
