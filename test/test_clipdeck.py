"""Offline checks of the parts that would be costly to get wrong. Run: python test_clipdeck.py"""
import json
import os
import shutil
import tempfile
import time
from pathlib import Path

tmp = Path(tempfile.mkdtemp())
os.environ.update(CLIPDECK_DATA=str(tmp), CLIPDECK_PORT="8765")
import numpy as np

import app
import engine
import poster
import services
import updates

# Pacing: quiet stretches go, speech stays, and times still line up afterwards.
db = np.full(200, -20.0)
db[60:120] = -70
spans = engine.keep_spans(db, 0.05, [{"t": "hm", "a": 4.0, "b": 4.2}], 0, 10)
assert abs(sum(b - a for a, b in spans) - 7.7) < 0.3 and any(a <= 4.0 and b >= 4.2 for a, b in spans), spans
assert engine.keep_spans(np.full(200, -20.0), 0.05, [], 0, 10) == [(0, 10)]
assert engine.remap(5, [(0, 2), (4, 8)]) == 3 and engine.remap(3, [(0, 2), (4, 8)]) == 2
loud = np.full(4000, -30.0)
loud[1000:1010] = loud[3000:3010] = -10
assert sorted(round(p / 10) for p in engine.peaks(loud, 5, 120)) == [100, 300]
assert "{" not in engine.captions([{"t": "a{\\b1}b", "a": 0, "b": 1}], "x{y}\nz", engine.clean_format({}), 5, 1080, 1920).split("[Events]")[1].replace("{\\", "")
wild = engine.clean_format({"shape": "round", "layers": {"face": {"x": 5, "y": -3, "w": "x", "h": 99}}, "captions": {"font": "../x", "color": "red;", "words": 1e9}, "gap": None})
assert wild["shape"] == "tall" and wild["captions"]["font"] in engine.FONT_FILES and all(0 <= b[k] <= 1 for b in wild["layers"].values() for k in "xywh"), wild

# The same moment clipped twice counts once, and links must point at the network they name.
clip = lambda i, views, at: {"id": i, "url": "u", "title": "t", "view_count": views, "duration": 9, "timestamp": at}
merged = services.merge_moments([clip("a", 5, 100), clip("b", 9, 130), clip("c", 7, 900)])
assert [(m["id"], m["people"]) for m in merged] == [("b", 2), ("c", 1)]
assert services.clean_links({"youtube": "https://youtube.com/@x", "x": "https://x.com.evil.io/a", "kick": "javascript:alert(1)"}) == {"youtube": "https://youtube.com/@x"}
assert "Using ClipDeck" not in services.skill("clip-hooks") and services.skill("clip-hooks").startswith("# Clip hooks")

# Other websites cannot press the buttons.
app.start_storage()
web = app.app.test_client()
ok = {"base_url": "http://127.0.0.1:8765"}
assert web.get("/api/ping", **ok).json["app"] == "clipdeck"
assert web.get("/api/state", base_url="http://evil.com").status_code == 403
assert web.post("/api/quit", json={}, headers={"Origin": "http://evil.com"}, **ok).status_code == 403
assert web.post("/api/quit", data="{}", **ok).status_code == 415
app.save_settings(claude_key="sk-hidden")
assert "sk-hidden" not in web.get("/api/state", **ok).text

# No clips without permission.
sid = app.q("insert into streamers(login, name) values('a','A')")
assert "allows clipping" in web.post("/api/clips", json={"streamer_id": sid}, **ok).json["error"]
app.q("update streamers set allowed=1")

# A whole run with stand-ins for the network: skills pass notes, the director's brief reaches the hook writer, and the last check can stop a post.
asked = []
answers = {"number": {"number": 1, "why": "Clean clutch"}, "hook": {"hook": "One bullet left", "title": "A clutch", "description": "d", "start": 0, "end": 30, "cut_why": "Payoff lands at 20", "score": 8, "tags": ["#a", "b,c"], "category": "Gaming", "thumb": "One bullet", "fixes": [{"i": 0, "t": "Vandal"}, {"i": 99, "t": "x"}]},
           "ok": {"ok": False, "reason": "The hook does not match"},
           "briefs": {"summary": "Short hooks win.", "briefs": {k: "" for k in services.TEAM} | {"clip-hooks": "Use numbers in hooks."}, "videos": [{"n": 1, "lesson": "Open on the shot."}, {"n": 77, "lesson": "x"}]}}


def ask(settings, system, prompt, properties, web=False, images=()):
    asked.append(system)
    return next(v for k, v in answers.items() if k in properties)


services.ask = ask
services.top_clips = lambda *a, **k: [dict(m, title=m["id"]) for m in services.merge_moments([clip("a", 5, 100), clip("c", 7, 900), clip("d", 1, 5000)])]
services.download = lambda url, out, *a, **k: Path(out).write_bytes(b"x")
engine.transcribe = lambda *a: [{"t": "vandle", "a": 1, "b": 2}]
engine.probe = lambda p: (1920, 1080, 30.0)
engine.cover = lambda *a: None
engine.render = lambda folder, words, hook, a, b, *look: (Path(folder, "final.mp4").write_bytes(b"x"), {"seconds": 28.0, "cut": 2.0, "punches": 3})[1]
posted, extras = [], []


def post(profile, site, file, title, about, privacy, tags, category, cover):
    if site == "tiktok" and not tiktok_works:
        raise services.Problem("ClipDeck got stuck on TikTok.")
    posted.append((site, title))
    extras.append((tags, category))
    return f"v{len(posted)}", ["tags"] if len(posted) == 1 else []


tiktok_works = True
app.poster.post = post
app.save_settings(accounts={"youtube": {"id": "UC1", "on": True}, "instagram": {"on": False}})
app.set_briefs({"clip-hooks": "Open with the odds."})
app.save_settings(approval=False)
cid = web.post("/api/clips", json={"streamer_id": sid}, **ok).json["id"]
assert app.work_once()
made = app.one("clips", cid)
assert made["status"] == "review" and "does not match" in made["note"] and not posted, made
hook_prompt = next(a for a in asked if "# Clip hooks" in a)
assert "Open with the odds." in hook_prompt and "Clean clutch" in hook_prompt
assert json.loads((tmp / "clips" / str(cid) / "words.json").read_text())[0]["t"] == "Vandal"
assert json.loads(made["sources"])[0]["id"] == "a"  # number 1 on the list the finder saw
senders = {(n["sender"], n["receiver"]) for n in web.get("/api/skills", **ok).json["notes"]}
assert {("clip-finder", "clip-hooks"), ("clip-hooks", "retention-editing"), ("clip-captions", "clip-posting"), ("retention-editing", "clip-posting"), ("clip-posting", "clip-director")} <= senders, senders

# Posting, then learning from results.
answers["ok"] = {"ok": True, "reason": ""}
assert "needs 5 posted clips" in web.post("/api/learn", json={}, **ok).json["error"]
for i in range(5):
    app.q("insert into clips(streamer_id, kind, sources, status, created) values(?,'best',?,'queued',?)", sid, json.dumps([dict(clip(f"n{i}", 1, i * 1000), url="u")]), time.time())
    assert app.work_once() and app.work_once()
assert len(posted) == 5 and extras[0] == (["a", "b,c"], "Gaming"), extras
assert any("tags" in c["note"] for c in app.q("select note from clips where status='posted'"))  # what the page did not take is said
row = dict(views=500, hours=3, subscribers=2, average_seconds=20, average_percent=70, stayed_percent=81, biggest_drop_second=6, likes=5, impressions=900)
total = dict(views=1000, hours=5, subscribers=12, average_seconds=20, average_percent=70, likes=9, comments=3, shares=1, impressions=2000, change=dict(views=25, hours=None, subscribers=-8),
             daily=[dict(date=time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400 * i)), views=100, hours=1, subscribers=1) for i in range(1, 5)], sources=[dict(name="Shorts feed", percent=80)])
services.claude_ready = lambda s: True
services.read_channel = lambda s, pages, day: total
services.read_videos = lambda s, seen: {k: row for k in seen}
poster.read_studio = lambda profile, channel, videos, folder: ({"Overview": "x"}, {v: {} for v in videos}, 12)
assert web.post("/api/studio", json={}, **ok).json == {"ok": True}
r = web.get("/api/analytics?days=28", **ok).json
assert r["now"]["views"] == 1000 and r["before"]["views"] == 800 and r["sources"][0]["views"] == 800 and len(r["daily"]) == 4, r
assert web.get("/api/state", **ok).json["channels"][0]["subs"] == 12
app.keep_subs(None)
assert web.get("/api/state", **ok).json["channels"][0]["subs"] == 12  # unknown never overwrites a known count
assert web.post("/api/learn", json={}, **ok).json == {"ok": True}
page = web.get("/api/skills", **ok).json
assert next(s for s in page["skills"] if s["id"] == "clip-hooks")["brief"] == "Use numbers in hooks."
assert page["videos"][0]["result"] == {"views": 500, "kept": 70, "hold": 81, "drop": 6, "lesson": "Open on the shot."}, page["videos"][0]
assert "Use numbers in hooks." in app.system_for("clip-hooks")

# Two sites, one fails: the retry must not post to the first one again.
app.save_settings(accounts={"youtube": {"id": "UC1", "on": True}, "tiktok": {"on": True}}, approval=True)
tiktok_works, count = False, len(posted)
two = web.post("/api/clips", json={"streamer_id": sid, "clip_ids": ["d"]}, **ok).json["id"]
assert app.work_once()
web.post(f"/api/clips/{two}", json={"action": "post"}, **ok)
assert app.work_once() and app.one("clips", two)["status"] == "failed" and "Posted to YouTube" in app.one("clips", two)["note"]
tiktok_works = True
web.post(f"/api/clips/{two}", json={"action": "retry"}, **ok)
assert app.work_once() and app.one("clips", two)["status"] == "review"
web.post(f"/api/clips/{two}", json={"action": "post"}, **ok)
assert app.work_once() and app.one("clips", two)["status"] == "posted" and [p[0] for p in posted[count:]] == ["youtube", "tiktok"], posted[count:]

# Without Studio, two days of public counts give views for the second day.
(tmp / "studio.json").unlink()
app.q("delete from counts")
day = lambda ago: time.strftime("%Y-%m-%d", time.localtime(time.time() - ago * 86400))
for ago, views, subs in ((1, 100, 10), (0, 180, 13)):
    app.q("insert into counts values(?,'v1','T',?,5,1)", day(ago), views)
    app.q("insert into counts values(?,'','Me',?,0,0)", day(ago), subs)
r = web.get("/api/analytics?days=28", **ok).json
assert r["now"]["views"] == 80 and r["now"]["subscribersGained"] == 3 and len(r["daily"]) == 1 and r["videos"][0]["averageViewPercentage"] == 70, r
assert [poster._number(x) for x in ("12", "1,234", "1.2K", "3.45M", "x")] == [12, 1234, 1200, 3450000, None]

# Formats: a saved one is cleaned, used for all clips, and forgotten everywhere when deleted. A streamer's areas and platforms are kept.
fid = web.post("/api/formats", json={"name": "Mine", "spec": {"layers": {"face": {"on": True, "x": 0.6, "y": 0.05, "w": 0.34, "h": 0.19, "round": 1}}}}, **ok).json["id"]
assert web.post("/api/settings", json={"format": fid}, **ok).json["ok"] and web.get("/api/state", **ok).json["formats"][0]["spec"]["layers"]["face"]["round"] == 1
web.post(f"/api/formats/{fid}/remove", json={}, **ok)
assert app.settings()["format"] == 0
web.post(f"/api/streamers/{sid}", json={"areas": {"face": {"x": 0, "y": 0, "w": 0.3, "h": 0.3}, "junk": {}}}, **ok)
assert list(web.get("/api/state", **ok).json["streamers"][0]["areas"]) == ["face"]
assert updates.number("v1.10.0") > updates.number("1.9.3")

# A crash in the middle of an upload must not post twice.
app.q("update clips set status='posting' where id=?", cid)
app.q("insert into counts values('2026-01-01','','Me',0,0,0)")
app.save_settings(channel={"name": "Me", "subs": 0})
app.start_storage()
assert app.one("clips", cid)["status"] == "failed" and app.settings()["channel"]["subs"] is None  # an old wrong 0 is forgotten
shutil.rmtree(tmp)
print("All checks passed")
