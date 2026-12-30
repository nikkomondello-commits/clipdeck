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
    timed("from " + p, lambda p=p: [(c["title"][:30], c["views"], c.get("start"), c["seconds"]) for c in services.from_platform(st, p, 7)][:5])
timed("twitch clips", lambda: len(services.top_clips("jynxzi")))
out = Path("part.mp4")
timed("download 35 s", lambda: (services.download("https://www.youtube.com/watch?v=aqz-KE-bpKQ", out, 60, 95), out.stat().st_size)[1])
import engine; timed("it is", lambda: engine.probe(out))

# What the Live tab and the transcript option need.
import ssl, socket, urllib.request
def head(url):
    r = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20); return (r.status, (r.headers.get("content-security-policy") or "")[-260:], r.headers.get("x-frame-options"))
for parent in ("127.0.0.1", "localhost"):
    timed("player for " + parent, lambda: head(f"https://player.twitch.tv/?channel=jynxzi&parent={parent}"))
live = next((c for c in ("jynxzi", "xqc", "kaicenat", "caseoh_", "eslcs", "gmhikaru", "zackrawrr", "hasanabi", "summit1g", "lirik") if timed("live " + c, lambda: (lambda v: (v.get("is_live"), v.get("title"), v.get("categories"), v.get("timestamp"), v.get("concurrent_view_count")))(services.look(f"https://www.twitch.tv/{c}")))), None)
if live:
    def chat():
        s = ssl.create_default_context().wrap_socket(socket.create_connection(("irc.chat.twitch.tv", 6697), 15), server_hostname="irc.chat.twitch.tv")
        s.sendall(f"NICK justinfan{int(time.time()) % 90000 + 1000}\r\nJOIN #{live}\r\n".encode()); s.settimeout(5); end, n, who, rest = time.time() + 20, 0, set(), b""
        while time.time() < end:
            try: rest += s.recv(65536)
            except socket.timeout: continue
            *lines, rest = rest.split(b"\r\n")
            for l in lines:
                if b" PRIVMSG " in l: n += 1; who.add(l.split(b"!")[0])
        return f"{n} messages from {len(who)} people in 20 s"
    timed("chat of " + live, chat)
    def vod():
        v = services.look(f"https://www.twitch.tv/{live}/videos?filter=archives&sort=time", extract_flat=True, playlistend=1)["entries"][0]
        f = services.look(v["url"]); return v["id"], f.get("is_live"), f.get("live_status"), "started", f.get("timestamp"), "now", int(time.time()), "length", f.get("duration"), [c.get("title") for c in f.get("chapters") or []], [x.get("format_id") for x in f.get("formats") or []][-3:], (f.get("formats") or [{}])[-1].get("url", "")[-60:]
    timed("its running recording", vod)
    timed("categories of a clip", lambda: services.look(services.top_clips(live)[0]["url"]).get("categories"))
def words():
    v = services.look(f"https://www.youtube.com/watch?v={ids[2]}"); a = v.get("automatic_captions") or {}; return v.get("categories"), v.get("tags", [])[:4], list(v.get("subtitles") or {})[:4], "auto", "en" in a or "en-orig" in a, [f.get("ext") for f in a.get("en-orig") or a.get("en") or []]
if ids: timed("transcript", words)
