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
clip = lambda i, views, at: {"id": i, "url": "u", "title": "t", "view_count": views, "duration": 29, "timestamp": at}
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


prompts = []


def ask(settings, system, prompt, properties, web=False, images=()):
    asked.append(system)
    prompts.append(prompt)
    return next(v for k, v in answers.items() if k in properties)


services.ask = ask
services.top_clips = lambda *a, **k: [dict(m, title=m["id"]) for m in services.merge_moments([clip("a", 5, 100), clip("c", 7, 900), clip("d", 1, 5000)])]
services.download = lambda url, out, *a, **k: Path(out).write_bytes(b"x")
engine.transcribe = lambda *a, **k: [{"t": "vandle", "a": 1, "b": 2}]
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
app.save_channel(1, accounts={"youtube": {"id": "UC1", "on": True}, "instagram": {"on": False}})
app.set_briefs({"clip-hooks": "Open with the odds."})
app.save_channel(1, approval=False)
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
opened = []
poster.read_studio = lambda profile, channel, videos, folder, whole=True: opened.append((profile.name, channel, len(videos))) or ({"Overview": "x"}, {v: {} for v in videos}, 12)
everything = [dict(video=i, title=f"T {i}", views=500, likes=5, comments=1, seconds=20, published="20261201", short=True) for i in ("v1", "v2", "v3", "v4", "v5", "old1", "old2")]
services.public_numbers = lambda channel, also: {"name": "Me", "subs": None, "avatar": "", "videos": everything}
poster.subscribers = lambda profile, channel: 12
app.count_views(app.channel(1))
assert web.post("/api/studio", json={}, **ok).json == {"ok": True}
r = web.get("/api/analytics?days=28", **ok).json
assert r["now"]["views"] == 1000 and r["before"]["views"] == 800 and r["sources"][0]["views"] == 800 and len(r["daily"]) == 4, r
assert web.get("/api/state", **ok).json["channel"]["subs"] == 12
app.keep_subs(app.channel(1), None)
assert web.get("/api/state", **ok).json["channel"]["subs"] == 12  # unknown never overwrites a known count
assert web.post("/api/learn", json={}, **ok).json == {"ok": True}
page = web.get("/api/skills", **ok).json
assert next(s for s in page["skills"] if s["id"] == "clip-hooks")["brief"] == "Use numbers in hooks."
by_hand = next(v for v in web.get("/api/analytics?days=28", **ok).json["videos"] if v["video"] == "old2")
assert by_hand["hold"] == 81 and by_hand["drop"] == 6 and by_hand["title"] == "T old2" and by_hand["lesson"] == "Open on the shot.", by_hand  # videos from before ClipDeck are read too
assert page["videos"][0]["result"] == {"views": 500, "kept": 70, "hold": 81, "drop": 6}, page["videos"][0]
assert "Use numbers in hooks." in app.system_for("clip-hooks")

# Two sites, one fails: the retry must not post to the first one again.
app.save_channel(1, accounts={"youtube": {"id": "UC1", "on": True}, "tiktok": {"on": True}}, approval=True)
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
(tmp / "studio-1.json").unlink()
app.q("delete from counts")
app.q("delete from videos where video!='v1'")
day = lambda ago: time.strftime("%Y-%m-%d", time.localtime(time.time() - ago * 86400))
for ago, views, subs in ((1, 100, 10), (0, 180, 13)):
    app.q("insert into counts values(1,?,'v1','T',?,5,1)", day(ago), views)
    app.q("insert into counts values(1,?,'','Me',?,0,0)", day(ago), subs)
r = web.get("/api/analytics?days=28", **ok).json
assert r["now"]["views"] == 80 and r["now"]["subscribersGained"] == 3 and len(r["daily"]) == 1 and r["videos"][0]["averageViewPercentage"] == 70, r
assert [poster._number(x) for x in ("12", "1,234", "1.2K", "3.45M", "x")] == [12, 1234, 1200, 3450000, None]

# Formats: a saved one is cleaned, used for all clips, and forgotten everywhere when deleted. A streamer's areas and platforms are kept.
fid = web.post("/api/formats", json={"name": "Mine", "spec": {"layers": {"face": {"on": True, "x": 0.6, "y": 0.05, "w": 0.34, "h": 0.19, "round": 1}}}}, **ok).json["id"]
assert web.post("/api/settings", json={"format": fid}, **ok).json["ok"] and web.get("/api/state", **ok).json["formats"][0]["spec"]["layers"]["face"]["round"] == 1
web.post(f"/api/formats/{fid}/remove", json={}, **ok)
assert app.channel(1)["format"] == 0
web.post(f"/api/streamers/{sid}", json={"areas": {"face": {"x": 0, "y": 0, "w": 0.3, "h": 0.3}, "junk": {}}}, **ok)
assert list(web.get("/api/state", **ok).json["streamers"][0]["areas"]) == ["face"]
assert updates.number("v1.10.0") > updates.number("1.9.3")

# Every video on the channel is analyzed, with the words it opens with.
engine.transcribe = lambda *a, **k: [{"t": "watch", "a": 0, "b": 1}, {"t": "this", "a": 1, "b": 2}]
app.now_doing["counted"].clear()
app.analyze(app.channel(1))
assert not app.now_doing["study_error"] and "made by hand | opens with: watch this" in prompts[-1] and app.q("select said from videos where video='old1'")[0]["said"] == "watch this", (app.now_doing, prompts[-1][:600])

# Two channels: each has its own sign-in, streamers, way of working, clips and numbers. The same moment may go on both, but only once on each.
sid2 = app.q("insert into streamers(login, name, allowed) values('b','B',1)")
two = web.post("/api/channels", json={"name": "B clips", "streamers": [sid2]}, **ok).json["id"]
assert app.browser(app.channel(1)).name == "browser" and app.browser(app.channel(two)).name == f"browser-{two}"
web.post(f"/api/settings?channel={two}", json={"autopilot": True, "per_day": 7, "approval": False}, **ok)
assert app.channel(1)["autopilot"] is False and app.channel(1)["per_day"] == 3 and app.channel(two)["per_day"] == 7
before = app.q("select count(*) n from clips where channel=1")[0]["n"]
assert app.autopilot() and app.q("select streamer_id from clips where channel=?", two) == [{"streamer_id": sid2}] and app.q("select count(*) n from clips where channel=1")[0]["n"] == before
assert not app.autopilot()  # the next one is due in 24/7 hours
web.post(f"/api/channels/{two}", json={"streamer": sid, "on": True}, **ok)
app.q("update clips set created=created-86400 where channel=?", two)
assert app.autopilot() and {r["streamer_id"] for r in app.q("select streamer_id from clips where channel=?", two)} == {sid, sid2}  # takes turns
here = web.get(f"/api/state?channel={two}", **ok).json
assert here["channel"]["name"] == "B clips" and len(here["clips"]) == 2 and not any(a["signed_in"] for a in here["accounts"]) and [c["id"] for c in here["channels"]] == [1, two]
app.save_channel(two, accounts={"youtube": {"id": "UC2", "on": True}})
count, seen = len(posted), []
app.poster.post = lambda profile, *a: seen.append(profile.name) or (f"w{len(seen)}", [])
while app.q("select 1 from clips where status in ('queued','approved')"):
    assert app.work_once()
assert seen == [f"browser-{two}"] * 2, seen  # posted from the right account
assert "Sign in" in web.get("/api/analytics", **ok).json.get("error", "Sign in") and web.get(f"/api/analytics?channel={two}", **ok).json["videos"] == []
web.post(f"/api/channels/{two}", json={"remove": True}, **ok)
assert [c["id"] for c in web.get(f"/api/state?channel={two}", **ok).json["channels"]] == [1] and "at least one" in web.post("/api/channels/1", json={"remove": True}, **ok).json["error"]

# A stream that is still running is never taken: it has no end, so its download would not finish.
real_look, real_top = services.look, services.top_clips
page = {"https://www.youtube.com/@j/streams": [{"id": "now", "url": "u", "live_status": "is_live"}, {"id": "being-saved", "url": "u", "live_status": "post_live"}, {"id": "over", "url": "u", "live_status": "was_live"}],
        "https://www.twitch.tv/j/videos?filter=archives&sort=time": [{"id": "v1", "url": "live-vod"}, {"id": "v2", "url": "old-vod"}]}
services.look = lambda url, **o: {"entries": page[url]} if url in page else {"is_live": url == "live-vod", "duration": 900, "chapters": [{"title": "Chess"}]}
person = {"login": "j", "name": "J", "links": json.dumps({"youtube": "https://www.youtube.com/@j"}), "platforms": '["youtube"]'}
assert services.last_stream(person)["id"] == "over" and services.last_stream({**person, "platforms": '["twitch"]'})["id"] == "v2"
services.look = real_look

# Clips are at least 20 seconds when the footage allows it, and a clip that is being made can be stopped.
answers["hook"].update(start=12, end=18)
short = web.post("/api/clips", json={"streamer_id": sid, "clip_ids": ["c"]}, **ok).json["id"]
kept_render, spans_seen = engine.render, []
engine.render = lambda folder, words, hook, a, b, *look: spans_seen.append((a, b)) or kept_render(folder, words, hook, a, b, *look)
assert app.work_once() and round(spans_seen[-1][1] - spans_seen[-1][0], 2) == 20 and spans_seen[-1][0] < 12 and spans_seen[-1][1] >= 18, (spans_seen, app.one("clips", short))
engine.render = kept_render
stop_me = web.post("/api/clips", json={"streamer_id": sid, "clip_ids": ["d"]}, **ok).json["id"]
real_download = services.download


def slow_download(*a, **k):
    services.report(0.5, "5 MB of 10")
    busy = next(c for c in web.get("/api/state", **ok).json["clips"] if c["id"] == stop_me)
    assert busy["progress"]["part"] == 0.5 and busy["progress"]["detail"] == "5 MB of 10" and busy["progress"]["started"] <= busy["progress"]["step_at"] <= time.time(), busy
    assert web.post(f"/api/clips/{stop_me}", json={"action": "remove"}, **ok).json["status"] == "removed"
    services.report(0.6)
    raise AssertionError("it went on after Stop")


services.download = slow_download
assert app.work_once() and app.one("clips", stop_me)["status"] == "removed" and not app.now_doing["step"]
services.download = real_download

# A video of the person's own: found parts, their own layout, and never posted without being seen.
app.save_channel(1, approval=False)
engine.prepare = lambda whole, folder: 200.0
engine.find_areas = lambda p: [{"name": "Face cam", "x": 0, "y": 0, "w": 0.2, "h": 0.3}]
engine.best_part = lambda p, n: (60.0, 105.0)
engine.ruled = lambda p, out: out
services.name_areas = lambda s, picture, found: found + [{"name": "Minimap", "x": 0.8, "y": 0, "w": 0.2, "h": 0.3}]
cuts = []
engine.cut_part = lambda whole, out, a, b: cuts.append((a, b)) or Path(out).write_bytes(b"x")
own = web.put("/api/videos/file?name=My%20game.mp4", data=b"video", **ok).json["id"]
for _ in range(50):
    if app.now_doing.get("video_ready") == own:
        break
    time.sleep(0.1)
c = web.get(f"/api/clips/{own}", **ok).json
assert [f["name"] for f in c["found"]] == ["Face cam", "Minimap"] and c["trim"] == [60, 105] and c["areas"]["face"]["w"] == 0.2 and c["title"] == "My game", c
piece = {"id": "map1", "name": "Minimap", "x": 0.7, "y": 0.4, "w": 0.3, "h": 0.2, "round": 1, "area": {"x": 0.8, "y": 0, "w": 0.2, "h": 0.3}}
web.post(f"/api/clips/{own}", json={"action": "layout", "spec": {"pieces": [piece]}, "areas": c["areas"], "trim": [61, 90]}, **ok)
used = []
engine.render = lambda folder, words, hook, a, b, fmt, areas: used.append((a, b, fmt, areas)) or (Path(folder, "final.mp4").write_bytes(b"x"), {"seconds": 28.0, "cut": 2.0, "punches": 3})[1]
assert app.work_once() and app.one("clips", own)["status"] == "review" and cuts == [(61, 90)], app.one("clips", own)
assert used[0][0] == 0 and used[0][2]["pieces"][0]["name"] == "Minimap" and used[0][3]["face"]["w"] == 0.2 and "Clip from" not in app.one("clips", own)["description"], used
web.post(f"/api/clips/{own}", json={"action": "layout", "spec": {}, "areas": {}, "trim": [61, 90]}, **ok)
assert app.work_once() and len(cuts) == 1  # only the layout changed, so the video is not cut again
app.save_channel(1, approval=True)

# A crash in the middle of an upload must not post twice.
app.q("update clips set status='posting' where id=?", cid)
app.start_storage()
assert app.one("clips", cid)["status"] == "failed"

# Data from 1.1 moves over: the channel keeps its sign-in, settings, streamers and numbers.
shutil.rmtree(tmp)
(tmp / "clips").mkdir(parents=True)
db = app.sqlite3.connect(tmp / "clipdeck.db")
db.executescript("""create table streamers(id integer primary key, login text unique, name text, links text default '{}', allowed int default 0, last_used real default 0, moments text default '{}', gone int default 0);
    insert into streamers(login, name, allowed) values('hikaru','Hikaru',1);
    create table counts(day text, video text, title text, views int, likes int, comments int, primary key(day, video));
    insert into counts values('2026-12-28','v1','T',90,5,1),('2026-12-28','','Me',0,0,0),('2026-12-29','','Me',11,0,0);
    create table studio(day text primary key, data text); insert into studio values('2026-12-28','{}');""")
db.commit()
db.close()
(tmp / "studio.json").write_text('{"read": 5, "channel": null, "videos": {}}')
(tmp / "settings.json").write_text(json.dumps({"accounts": {"youtube": {"id": "UC1", "on": True}}, "autopilot": True, "per_day": 9, "channel": {"name": "Me", "subs": 0}, "claude_key": "k"}))
for _ in range(2):  # a second start must change nothing
    app.start_storage()
    ch = app.channel(1)
    assert ch["autopilot"] and ch["per_day"] == 9 and ch["accounts"]["youtube"]["id"] == "UC1" and ch["streamers"] == [1] and "subs" not in ch["info"] and app.settings()["claude_key"] == "k", ch
    assert app.q("select channel, video, views from counts order by day, video") == [{"channel": 1, "video": "v1", "views": 90}, {"channel": 1, "video": "", "views": 11}] and app.studio_file(ch)["read"] == 5
    assert app.q("select channel, day from studio") == [{"channel": 1, "day": "2026-12-28"}] and len(app.every_channel()) == 1
shutil.rmtree(tmp)
print("All checks passed")
