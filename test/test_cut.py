"""The clip editor in the real ClipDeck, in Edge: a video goes in, is played, edited and made. Usage: test_cut.py <video> <sound>"""
import json, sys, urllib.request
from playwright.sync_api import expect, sync_playwright
video, sound = sys.argv[1:3]
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge", args=["--autoplay-policy=no-user-gesture-required"]); pg = b.new_page(viewport={"width": 1360, "height": 900}); errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)[:300])); X = pg.evaluate
    pg.goto("http://127.0.0.1:8765"); pg.click(".menu [data-view=clips]"); pg.set_input_files("#own-file", video)
    expect(pg.locator("#cut-body")).to_be_visible(timeout=300000); expect(pg.locator("#cut-ai")).to_be_enabled(timeout=60000)
    said = X("X.s.words.map(w=>w.t).join(' ')"); assert "bullet" in said.lower(), said
    pg.wait_for_timeout(1500); X("seek(0)"); pg.keyboard.press("Space"); pg.wait_for_timeout(2500); t = X("X.t"); pg.keyboard.press("Space"); assert 1 < t < 3.5, t
    light = X("(()=>{const d=X.canvas.getContext('2d').getImageData(0,0,X.canvas.width,X.canvas.height).data;let n=0;for(let i=0;i<d.length;i+=400)n+=d[i]+d[i+1]+d[i+2];return n/(d.length/400)/3})()"); assert light > 15, light
    X("seek(2)"); pg.keyboard.press("s"); parts = X("X.s.cut.parts.length"); assert parts >= 2; X("X.s.cut.parts[0].speed=2;commit()")
    pg.click("[data-tool=zoom]"); pg.click("[data-tool=text]"); pg.keyboard.type("ONE SHOT"); pg.set_input_files("#cut-file", sound); expect(pg.locator("#tl-sound .block")).to_have_count(1, timeout=30000)
    pg.wait_for_timeout(500); length = X("total()"); id = X("X.id"); pg.screenshot(path="cut.png"); pg.click("#cut-make"); pg.wait_for_function("S.clips.some(c => c.id === %d && ['review', 'failed'].includes(c.status))" % id, timeout=240000)
    c = X("S.clips.find(c => c.id === %d)" % id); assert c["status"] == "review" and abs(c["seconds"] - length) < 0.1, (c["status"], c["note"], c["seconds"], length)
    assert not errors, errors
    b.close(); print(f"{parts} pieces, {length:.1f} seconds, made {c['seconds']:.1f}")
