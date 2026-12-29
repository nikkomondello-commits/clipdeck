"""Stand-ins for the upload pages and YouTube Studio, with the page parts poster.py looks for, in a real browser. They check the flow, not the real sites."""
import http.server
import json
import re
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

import poster

YT = '''<input type=file><div id=d hidden><div id=title-textarea><div id=textbox contenteditable>clip-3</div></div><div id=description-textarea><div id=textbox contenteditable></div></div>
<ytcp-thumbnail-uploader><input type=file id=file-loader></ytcp-thumbnail-uploader><button name=VIDEO_MADE_FOR_KIDS_NOT_MFK>no</button><button id=toggle-button onclick="more.hidden=false">Show more</button>
<div id=more hidden><div id=tags-container><input id=text-input></div><div id=category><ytcp-dropdown-trigger style="display:block" onclick="items.hidden=false">Pick</ytcp-dropdown-trigger></div><div id=items hidden><tp-yt-paper-item onclick="window.c='Comedy'">Comedy</tp-yt-paper-item><tp-yt-paper-item onclick="window.c='Gaming'">Gaming</tp-yt-paper-item></div></div>
<button id=next-button>Next</button><div id=vis hidden><button name=PUBLIC onclick="window.p=1">Public</button></div><span class=video-url-fadeable><a href="https://youtube.com/shorts/abcDEF12345">l</a></span><ytcp-video-upload-progress><span class=progress-label id=l>Uploading 10%</span></ytcp-video-upload-progress><button id=done-button>Publish</button></div>
<script>let n=0,f;const $=s=>document.querySelector(s),loader=$('#file-loader');$('input').onchange=e=>{f=e.target.files[0];d.hidden=false;setTimeout(()=>l.textContent='Checks complete',2500)};$('#next-button').onclick=()=>{if(++n==3)vis.hidden=false};
$('#done-button').onclick=()=>{fetch('/sent',{method:'POST',body:JSON.stringify({site:'youtube',size:f.size,title:$('#title-textarea #textbox').innerText,about:$('#description-textarea #textbox').innerText,pub:window.p,label:l.textContent,cover:loader.files[0]?.size,tags:$('#text-input').value,category:window.c})});d.hidden=true}</script>'''
TT = '''<input type=file><div id=c contenteditable=true>clip-3</div><button data-e2e=post_video_button data-disabled=true id=b>Post</button><script>let f;document.querySelector('input').onchange=e=>{f=e.target.files[0];setTimeout(()=>b.dataset.disabled='false',1500)};b.onclick=()=>{fetch('/sent',{method:'POST',body:JSON.stringify({site:'tiktok',size:f.size,title:c.innerText})}).then(()=>location='/tiktokstudio/content')}</script>'''
IG = '''<a role=link href="#"><svg aria-label="New post" width=20 height=20><rect width=20 height=20 /></svg></a><div role=dialog id=g hidden><input type=file><div id=w></div></div><script>let f,k=0;document.querySelector('a').onclick=()=>g.hidden=false;const next=()=>{k++;w.innerHTML=k<3?'<div role=button onclick="next()">Next</div>':'<div aria-label="Write a caption..." contenteditable id=t></div><div role=button onclick="share()">Share</div>'};const share=()=>{fetch('/sent',{method:'POST',body:JSON.stringify({site:'instagram',size:f.size,title:t.innerText})});w.textContent='Your reel has been shared.'};document.querySelector('input').onchange=e=>{f=e.target.files[0];next()}</script>'''
CH = "UCtest0000000000000000ab"
LONG = "<p>Some words that every page of Studio has around its numbers.</p>" * 12
DASH = LONG + "<h3>Channel analytics</h3><p>Current subscribers</p><p>12</p>"
STUDIO = LONG + "<button role=tab>Overview</button><button role=tab onclick=\"x.textContent='Impressions 4,310'\">Content</button><p id=x>Views 1,204</p>"
sent, dash_data, public = [], [True], ['{"content":"1.2K subscribers"}']


class Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        kind, body = "text/html", {"/upload": YT, "/tiktokstudio/upload": TT, "/ig": IG, "/broken": "<input type=file>", "/signin": "<h1>signed in</h1>"}.get(self.path, "ok")
        if self.path == "/studio/":
            body = f"<script>location='/studio/channel/{CH}'</script>"
        elif self.path == f"/studio/channel/{CH}":
            body = DASH + ("<script>fetch('/youtubei/v1/creator/get_creator_channels')</script>" if dash_data[0] else "") if dash_data[0] is not None else LONG
        elif self.path.startswith("/studio/"):
            body = STUDIO
        elif self.path.startswith("/youtubei"):
            kind, body = "application/json", '{"channels":[{"metric":{"subscriberCount":"12","videoCount":"3"}}]}'
        elif self.path.startswith("/page/"):
            body = "<script>var ytInitialData = " + public[0] + "</script>"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        if self.path == "/signin":
            self.send_header("Set-Cookie", "sessionid=1; Max-Age=99999; Path=/")
        self.end_headers()
        self.wfile.write(body.encode())

    def do_POST(self):
        sent.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.end_headers()


def run(clip, cover):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 8999), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base, tmp = "http://127.0.0.1:8999", Path(tempfile.mkdtemp())
    profile, real = tmp / "browser", poster.open_window
    if sys.platform != "win32":  # on Windows this runs with the same window a person gets
        poster.find_browser = lambda: "/usr/bin/google-chrome"
        poster.open_window = lambda p, u, *f: real(p, u, "--no-sandbox", "--headless=new", *f)
    poster.SITES["youtube"].update(upload=base + "/upload", signin=base + "/studio/", page=base + "/page/{}", cookie=("127.0.0.1", "sessionid"))
    poster.SITES["tiktok"].update(upload=base + "/tiktokstudio/upload", cookie=("127.0.0.1", "sessionid"))
    poster.SITES["instagram"].update(upload=base + "/ig", signin=base + "/signin", cookie=("127.0.0.1", "sessionid"))

    # The sign-in window is still open when Done is pressed, and the sign-in lasts.
    poster.sign_in(profile, "instagram")
    time.sleep(6)
    found = poster.check(profile)
    assert found == {"youtube": {"id": CH, "subs": 12}, "tiktok": {}, "instagram": {}}, found
    dash_data[0] = False
    assert poster.subscribers(profile, CH) == 12  # from the words on the dashboard
    dash_data[0] = None
    assert poster.subscribers(profile, CH) == 1200  # from the public page
    public[0] = "{}"
    assert poster.subscribers(profile, CH) is None  # shown nowhere: unknown, not zero
    print("sign-in and subscriber count: ok")

    about = "About it\nhttps://twitch.tv/x"
    got = [poster.post(profile, s, clip, "One bullet <left> | X #shorts", about, "public", ["X", "clutch play", "ranked, fps"], "Gaming", cover) for s in ("youtube", "tiktok", "instagram")]
    assert got == [("abcDEF12345", []), ("posted", []), ("posted", [])], got
    y, t, i = sent
    size = Path(clip).stat().st_size
    assert (y["size"], y["title"], y["pub"], y["label"], y["cover"], y["category"]) == (size, "One bullet left | X #shorts", 1, "Checks complete", Path(cover).stat().st_size, "Gaming"), y
    assert y["tags"] == "X, clutch play, ranked  fps," and y["about"].split() == about.split(), y
    assert t["title"] == i["title"] == "One bullet left | X #x #clutchplay #rankedfps" and t["size"] == i["size"] == size, (t, i)
    print("posting with title, description, tags, category and thumbnail: ok")

    pages, seen, subs = poster.read_studio(profile, CH, ["vid1"], tmp)
    assert "Views 1,204" in pages["Overview"] and "Impressions 4,310" in pages["Content"] and {"Table by day", "Table by traffic source"} <= set(pages) and Path(seen["vid1"]["shot"]).stat().st_size > 3000, pages.keys()
    print("reading Studio: ok")

    # Stuck: the window stays open for the person, and the next job still works.
    poster.STEPS["tiktok"] = lambda page, *a: page.locator("#never").wait_for(timeout=2000)
    try:
        poster.post(profile, "tiktok", clip, "t", "a", "public")
        raise SystemExit("should have been stuck")
    except poster.Problem as e:
        assert "still open" in str(e) and poster._running(profile), e
    assert poster.check(profile)["youtube"]["id"] == CH
    poster.close_window(profile)
    time.sleep(1)
    assert not poster._running(profile)
    shutil.rmtree(tmp, ignore_errors=True)
    print("getting stuck and going on: ok")


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])
