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
# The timeline of the clip editor: pieces in another order and at another speed take their words along, and nonsense becomes something safe.
cut = engine.clean_cut({"parts": [{"a": 10, "b": 14, "speed": 2}, {"a": 0, "b": 5}, {"a": 3, "b": 3.01}], "zooms": [{"t": "x", "by": 9}], "texts": [{"text": "a", "a": 99}], "sounds": [{"file": "sound-1.m4a", "at": -4}, {"file": "../secret"}], "hook": None}, 20.0, {"sound-1.m4a"})
assert [p["a"] for p in cut["parts"]] == [10, 0] and engine.lay_out(cut["parts"])[1] == 7 and cut["zooms"][0]["by"] == 0.8 and cut["texts"][0]["a"] < 7 and [x["at"] for x in cut["sounds"]] == [0], cut
assert [(x["t"], a, b) for x, a, b in engine.on_timeline([{"t": "one", "a": 1, "b": 2}, {"t": "late", "a": 12, "b": 13}, {"t": "gone", "a": 7, "b": 8}], cut["parts"], lambda x: x["a"], lambda x: x["b"])] == [("late", 1, 1.5), ("one", 3, 4)]
assert engine.clean_cut("x", 500.0)["parts"] == [{"a": 0.0, "b": engine.MAX_SECONDS, "speed": 1.0, "volume": 1.0}]
own = engine.clean_format(engine.OWN)
for face, areas, on, game in ((None, {}, False, 900 / 1920), ((0.1, 0.2, 0.05), {}, True, 0.625), ((0.5, 0.5, 0.3), {}, False, 1)):  # ClipDeck's own look, spelled out for the editor
    look = engine.spelled_out(own, areas, 1920, 1080, face)
    assert look["spec"]["layers"]["face"]["on"] is on and abs(look["spec"]["layers"]["game"]["h"] - game) < 0.01 and ("face" in look["areas"]) is on and not look["spec"]["auto"], (face, look)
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

# After an update ClipDeck says what is new, until Got it. A first install says nothing.
assert web.get("/api/state", **ok).json["news"] == []
app.save_settings(seen="1.2.1")
told = web.get("/api/state", **ok).json["news"]
assert len(told) >= 5 and any("Live tab" in x for x in told), told
app.save_settings(seen="1.3.0")
assert not any("Live tab" in x for x in web.get("/api/state", **ok).json["news"])
web.post("/api/settings", json={"seen": True}, **ok)
assert web.get("/api/state", **ok).json["news"] == [] and app.settings()["seen"] == app.VERSION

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
engine.has_sound = lambda p: Path(p).read_bytes() != b"silent"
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
folder = tmp / "clips" / str(own)
kept_editor, engine.for_editor = engine.for_editor, lambda folder, words, a, b, fmt, areas: {"length": 200.0, "ratio": 16 / 9, "wave": [], "found": [], "spec": engine.clean_format({}), "areas": areas, "cut": {"parts": [{"a": 0, "b": 9, "speed": 1, "volume": 1}], "zooms": []}}
c = web.get(f"/api/clips/{own}/edit", **ok).json
assert cuts == [(60, 105)] and [f["name"] for f in c["found"]] == ["Face cam", "Minimap"] and c["whole"]["trim"] == [60, 105] and c["state"]["areas"]["face"]["w"] == 0.2 and c["title"] == "My game" and c["new"], c
piece = {"id": "map1", "name": "Minimap", "x": 0.7, "y": 0.4, "w": 0.3, "h": 0.2, "round": 1, "area": {"x": 0.8, "y": 0, "w": 0.2, "h": 0.3}}
edit = c["state"] | {"spec": {"pieces": [piece]}, "hook": "Watch the map"}
edit["cut"] = {"parts": [{"a": 20, "b": 30, "speed": 2}, {"a": 0, "b": 5}, {"a": 7, "b": 7}], "sounds": [{"file": "../x"}], "texts": [{"text": "wow", "a": 3, "b": 4}]}
for later in (True, False):  # closing the editor keeps the work, and only "Make the video" makes it
    web.post(f"/api/clips/{own}", json={"action": "edit", "state": edit, "later": later}, **ok)
    assert (app.one("clips", own)["status"] == "queued") is not later
    if later:
        back = web.get(f"/api/clips/{own}/edit", **ok).json
        assert back["state"]["hook"] == "Watch the map" and not back["new"] and len(back["state"]["cut"]["parts"]) == 2 and not back["state"]["cut"]["sounds"], back
used = []
engine.render = lambda folder, words, hook, a, b, fmt, areas, cut: used.append((hook, fmt, areas, cut)) or (Path(folder, "final.mp4").write_bytes(b"x"), {"seconds": 28.0, "cut": 2.0, "punches": 3})[1]
assert app.work_once() and app.one("clips", own)["status"] == "review", app.one("clips", own)
hook, fmt, areas, cut = used[0]
assert hook == "Watch the map" and fmt["pieces"][0]["name"] == "Minimap" and areas["face"]["w"] == 0.2 and "Clip from" not in app.one("clips", own)["description"]
assert [(p["a"], p["b"], p["speed"]) for p in cut["parts"]] == [(20, 30, 2), (0, 5, 1)] and cut["texts"][0]["text"] == "wow" and not (folder / "draft.json").exists(), cut
web.post(f"/api/clips/{own}", json={"action": "part", "trim": [61, 90]}, **ok)
for _ in range(50):
    if app.now_doing["video_ready"] == own:
        break
    time.sleep(0.1)
assert cuts[-1] == (61, 90) and app.one("clips", own)["status"] == "draft" and not app.one("clips", own)["edit"]
engine.for_editor = kept_editor

# The AI's first edit: it never cuts into a word, keeps the order it chose, and falls back to the measured cut.
engine.loudness, kept_loud = lambda p, step: np.full(600, -20.0), engine.loudness
engine.probe, kept_probe = lambda p: (1920, 1080, 30.0), engine.probe
words = [{"t": f"w{n}", "a": n * 1.0, "b": n + 0.8} for n in range(30)]
answers = {"keep": {"hook": "Best first", "keep": [{"start": 20.4, "end": 28}, {"start": 0, "end": 10.5}], "zooms": [22.0], "texts": [{"text": "nice", "at": 1.0, "seconds": 2}, {"text": "cut away", "at": 15, "seconds": 2}]}} | answers
first = web.post(f"/api/clips/{own}/auto-edit", json={"state": edit | {"words": words}, "wish": "faster"}, **ok).json
assert first["hook"] == "Best first" and [round(p["a"], 1) for p in first["cut"]["parts"]] == [19.9, 0.0] and first["cut"]["parts"][1]["b"] >= 10.8 and [x["text"] for x in first["cut"]["texts"]] == ["nice"] and 9 < first["cut"]["texts"][0]["a"] < 9.3, first
answers["keep"]["keep"] = []
assert len(web.post(f"/api/clips/{own}/auto-edit", json={"state": edit | {"words": words}}, **ok).json["cut"]["parts"]) == 1
engine.loudness, engine.probe = kept_loud, kept_probe
app.save_channel(1, approval=True)

# The live chat: a quiet chat, a wave of many people, one person spamming, and commands to a bot.
import socket
import threading

import live

speed, now, caught = live.Speed(1000), 1000.0, []
rng = np.random.default_rng(5)
for second in range(900):
    now = 1000.0 + second
    for _ in range(rng.poisson(9 if 600 <= second < 612 else 1.2)):
        speed.add(f"p{rng.integers(4000)}", now)
    if 300 <= second < 330:
        for _ in range(30):
            speed.add("spammer", now)
    if m := speed.check(now, 4):
        caught.append((second, m))
assert len(caught) == 1 and 600 <= caught[0][1]["at"] - 1000 <= 606 and caught[0][1]["times"] >= 4 and caught[0][0] <= 625, caught
assert len(speed.graph(now)) == live.BARS and 0.5 < speed.usual(now) < 2
assert live.parse("@color=#FF0000;display-name=Rook :rook!rook@rook.tmi.twitch.tv PRIVMSG #j :CLIP IT : now") == ("Rook", "#FF0000", "CLIP IT : now")
assert live.parse(":tmi.twitch.tv 366 a #j :End") is None and live.parse("@color=red;x :a!a@a PRIVMSG #j :hi")[1] == ""

here = socket.create_server(("127.0.0.1", 0))


def pretend_twitch():
    for _ in range(2):  # the connection drops once
        c = here.accept()[0]
        heard = c.recv(500).decode()
        assert "JOIN #jynxzi" in heard and "PASS" not in heard
        c.sendall(b":x 366 a #jynxzi :End\r\nPING :tmi\r\n:rook!r@r PRIVMSG #jynxzi :he\xc3\xa9 QUEEN\r\n:bot!b@b PRIVMSG #jynxzi :!command\r\n:kn")
        time.sleep(0.2)
        c.sendall(b"ight!k@k PRIVMSG #jynxzi :LMAO\r\n")
        assert b"PONG" in c.recv(500)
        time.sleep(0.3)
        c.close()


threading.Thread(target=pretend_twitch, daemon=True).start()
chat = live.Chat("jynxzi", caught.append, dial=lambda: socket.create_connection(here.getsockname()))
time.sleep(0.4)
assert chat.connected
time.sleep(3.6)
assert [x["text"] for x in chat.picture()["lines"]] == ["heé QUEEN", "LMAO"] * 2 and len(chat.picture(after=3)["lines"]) == 1, chat.picture()["lines"]
chat.stop()

# An explosion becomes a clip on the channels that asked for it, inside their topic and their clips a day.
assert services.about_topic("chess", "WILL I REACH 800 ELO IN CHESS?") and services.about_topic("Rainbow Six", "Tom Clancy's Rainbow Six Siege") and not services.about_topic("chess", "Chesapeake", "") and not services.about_topic("", "x")
app.q("delete from clips where channel=1")
shutil.rmtree(tmp / "clips")
(tmp / "clips").mkdir()
app.save_channel(1, live=True, live_level=4, topic="chess", per_day=2, streamers=[sid], approval=True)
app.on_air[sid] = {"checked": time.time(), "info": {"title": "800 elo", "started": time.time() - 5000, "recording": "vod", "category": "Chess"}}
boom = lambda times: app.caught(sid, "a", {"at": time.time() - 12, "end": time.time(), "times": times})
boom(3)
assert not app.live_log
boom(5.5)
source = json.loads(app.q("select sources from clips where kind='live'")[0]["sources"])[0]
assert source["live"] and source["known"] and round(source["end"] - source["start"]) == 120 and abs(source["start"] - (5000 - 12 - 60)) < 2 and source["boom"] == 60, source  # a minute on both sides
assert abs(source["from"] - (time.time() - 12 - 60)) < 3
app.on_air[sid]["info"]["category"] = "Just Chatting"
boom(6)
app.on_air[sid]["info"]["category"] = "Chess"
boom(6)
boom(7)
assert [m["note"] for m in app.live_log[1:]] == ["Left out: this was Just Chatting", "", "Left out: today's 2 clips are used up"], app.live_log
cut = []
services.take_running = lambda url, out, a, b: cut.append((url, round(b - a))) or Path(out).write_bytes(b"x")
assert app.work_once() and cut and app.one("clips", app.live_log[0]["clip"])["status"] == "review", (cut, app.live_log, app.one("clips", app.live_log[0]["clip"]))
page = web.get("/api/live", **ok).json
assert page["streamers"][0]["on"] and page["air"]["category"] == "Chess" and page["moments"][-1]["status"] == "review" and page["moments"][0]["note"] and page["chat"] is None, page
while app.q("select 1 from clips where status='queued'"):
    app.work_once()

# A piece without sound is never kept: not from an earlier try, and not when it arrives like that.
mute = web.post("/api/clips", json={"streamer_id": sid, "clip_ids": ["d"]}, **ok).json["id"]
(tmp / "clips" / str(mute)).mkdir()
(tmp / "clips" / str(mute) / "src.mp4").write_bytes(b"silent")
kept_download, services.download = services.download, lambda url, out, *a, **k: Path(out).write_bytes(b"silent")
assert app.work_once() and "without sound" in app.one("clips", mute)["note"] and not (tmp / "clips" / str(mute) / "src.mp4").exists(), app.one("clips", mute)
services.download = kept_download
# A clip that an older version made from a few wrong seconds starts over when it is tried again.
long_probe, src = engine.probe, tmp / "clips" / "leftover.mp4"
src.write_bytes(b"x")
moment = [{"start": 100.0, "end": 145.0}]
for seconds, fine in ((5.0, False), (45.0, True)):
    engine.probe = lambda p: (1920, 1080, seconds)
    assert app.complete(src, moment) is fine and app.complete(src, [{"url": "a clip"}])
engine.probe = long_probe
src.unlink()
web.post(f"/api/clips/{mute}", json={"action": "retry"}, **ok)
assert app.work_once() and app.one("clips", mute)["status"] == "review", app.one("clips", mute)

# When there is no open recording, a viewer's clip of the same moment is taken.
services.top_clips = lambda *a, **k: [dict(id="x", url="viewer", at=1050, seconds=30, views=5), dict(id="y", url="other", at=5000, seconds=30, views=900)]
services.download = lambda url, out, *a, **k: cut.append(url) or Path(out).write_bytes(b"x")
services.take_moment({"url": "", "login": "a", "at": 1000}, tmp / "m.mp4")
assert cut[-1] == "viewer"

# Playlists and transcripts.
playlist = "#EXTM3U\n#EXT-X-MAP:URI=\"init-0.mp4\"\n" + "".join(f"#EXTINF:10.000,\n{i}.mp4\n" for i in range(12))
assert services.pieces_between(playlist, 35, 62) == ("init-0.mp4", ["3.mp4", "4.mp4", "5.mp4", "6.mp4"], 30.0, 120.0) and services.pieces_between(playlist, 200, 210)[1] == []
# A stream that just ended comes from YouTube as bits of a few seconds. All bits of the moment are needed, not only one.
bits = {"url": "v", "target_duration": 5, "fragments": [{"url": f"v?sq={n}"} for n in range(100)]}
assert services.bits_between(bits, 61, 74) == (["v?sq=12", "v?sq=13", "v?sq=14"], 60.0, 500.0) and services.bits_between(bits, 600, 610)[0] == []
assert services.bits_between({"fragment_base_url": "http://a/b/", "fragments": [{"path": "init"}] + [{"path": f"{n}.m4s", "duration": 4} for n in range(5)]}, 5, 9) == (["http://a/b/init", "http://a/b/1.m4s", "http://a/b/2.m4s"], 4.0, 20.0)
words = {"events": [{"tStartMs": 0, "segs": [{"utf8": "hello"}, {"utf8": " there"}]}, {"tStartMs": 4000, "aAppend": 1, "segs": [{"utf8": "\n"}]}, {"tStartMs": 5000, "segs": [{"utf8": "chat"}]}, {"tStartMs": 12000, "segs": [{"utf8": "queen"}]}]}
assert services.read_words(json.dumps(words)) == [(0, "hello there chat"), (12, "queen")]

# Autopilot takes a stream when it is over: from the transcript when there is one, once, and within the clips a day. The rest waits for the next days.
app.q("delete from clips where channel=1")
shutil.rmtree(tmp / "clips")
(tmp / "clips").mkdir()
app.save_channel(1, live=False, autopilot=True, per_day=2, topic="chess", streams_seen=[])
over = {"id": "st1", "url": "https://youtube/st1", "title": "CHESS", "platform": "youtube", "timestamp": time.time() - 9000, "chapters": []}
services.last_stream = lambda st: over
services.transcript = lambda video, folder: [(i * 10, "words") for i in range(400)]
answers["moments"] = {"moments": [{"start": 100 * i, "end": 100 * i + 40, "why": f"why {i}", "score": i} for i in range(1, 5)] + [{"start": 9000, "end": 9040, "why": "past the end", "score": 10}]}
app.scout()
queued = [json.loads(c["sources"])[0] for c in app.q("select sources from clips where channel=1 and status='queued' order by id")]
assert [m["start"] for m in queued] == [400, 300] and "only parts that are about chess" in prompts[-1] and not app.scouting, queued
app.scout()
assert app.q("select count(*) n from clips where channel=1")[0]["n"] == 2 and app.room(app.channel(1)) == 0
assert app.find_source(app.one("streamers", sid), "best", app.channel(1), auto=True)[0][0]["start"] == 200

# Something off topic is put aside and the next one is tried. A clip the person picked is made as it is.
answers["about"] = {"about": False}
looks = []
real_fits, services.fits_topic = services.fits_topic, lambda s, topic, picture, title, words: looks.append(title) or len(looks) > 1
engine.ffmpeg = lambda *a, **k: None
services.download = lambda url, out, *a, **k: Path(out).write_bytes(b"x")
first = app.q("select id from clips where channel=1 and status='queued' order by id")[0]["id"]
assert app.work_once() and len(looks) == 2 and app.one("clips", first)["status"] == "review" and json.loads(app.one("clips", first)["sources"])[0]["start"] == 200, (looks, app.one("clips", first))
app.save_channel(1, autopilot=False, topic="")

# Two streamers of the channel play each other: both sides go into the clip, once, and only when they really are together.
app.q("delete from clips where channel=1")
shutil.rmtree(tmp / "clips")
(tmp / "clips").mkdir()
app.q("update streamers set allowed=1, gone=0")
app.save_channel(1, streamers=[sid, sid2], duel=True, topic="", autopilot=False)
engine.probe = lambda p: (1920, 1080, 120.0)
engine.loudness = lambda p, s: np.full(120, -30.0)
now, did = time.time(), []
moment = {"id": "v@1", "url": "vod-a", "title": "CHESS", "platform": "twitch", "views": 0, "live": True, "login": "a", "start": 1000, "end": 1120, "boom": 60, "from": now - 500, "at": now - 440, "game": "Chess", "seconds": 120}
services.take_moment = lambda source, out: Path(out).write_bytes(b"a side")
services.recording_at = lambda login, when: did.append((login, round(when - now))) or {"url": "vod-" + login, "started": now - 4000, "category": "Chess"}
services.take_running = lambda url, out, a, b, most=1080: did.append((url, round(a), round(b), most)) or Path(out).write_bytes(b"b side")
engine.on_a_call = lambda a, b, expect: {"shift": 11.5, "a": 11.6, "b": 11.4}
engine.cam_of = lambda p: {"x": 0, "y": 0, "w": 0.25, "h": 0.3}
engine.who_talks = lambda a, b, call: [(0, 50, "a"), (50, 120, "b")]
engine.both_views = lambda a, b, ca, cb, shift, spans, call, out: did.append(("both", shift, call)) or Path(out).write_bytes(b"both sides")


def live_clip(**changes):
    id = app.q("insert into clips(streamer_id, channel, kind, sources, auto, created) values(?,1,'live',?,1,?)", sid, json.dumps([{**moment, **changes}]), time.time())
    del did[:], prompts[:]
    assert app.work_once() and app.one("clips", id)["status"] == "review", app.one("clips", id)
    return app.one("clips", id)


both = live_clip()
assert did == [("b", -440), ("vod-b", 3490, 3630, 720), ("both", 11.5, True)], did
assert (tmp / "clips" / str(both["id"]) / "src.mp4").read_bytes() == b"both sides" and json.loads(both["areas"])["face"]["w"] == 0.3, (list((tmp / "clips" / str(both["id"])).iterdir()), (tmp / "clips" / str(both["id"]) / "src.mp4").read_bytes(), both["areas"], both["sources"])
writer = next(p for p in prompts if "Transcript, one word" in p)
assert "A and B, who are in the same game" in writer and "exploded at second 60" in writer and "best 25 to 60 seconds" in writer and "twitch.tv/b" in both["description"], writer[-700:]
assert web.get("/api/state", **ok).json["clips"][0]["streamer"] == "A and B"
web.post(f"/api/clips/{both['id']}", json={"action": "save", "hook": "Another hook"}, **ok)
del did[:]
assert app.work_once() and not did  # a new hook does not put them together again
engine.on_a_call = lambda a, b, expect: None
answers["together"] = {"together": False}
apart = live_clip()
assert (tmp / "clips" / str(apart["id"]) / "src.mp4").read_bytes() == b"a side" and not any(d[0] == "both" for d in did)
answers["together"] = {"together": True}  # not on a call, but in the same game
live_clip()
assert did[-1] == ("both", 10.0, False)
live_clip(game="Just Chatting")
assert len(did) == 1  # another category, so the other stream is not even downloaded
app.save_channel(1, duel=False)
live_clip()
assert not did
app.save_channel(1, streamers=[sid])

# A crash in the middle of an upload must not post twice.
app.q("update clips set status='posting' where id=?", both["id"])
app.start_storage()
assert app.one("clips", both["id"])["status"] == "failed"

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
