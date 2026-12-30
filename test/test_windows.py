"""Runs the real ClipDeck.exe on Windows from the first start to a self-update. Usage: test_windows.py <folder with the files>"""
import hashlib, json, os, shutil, subprocess, sys, threading, time, urllib.request, winreg
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
W = Path(sys.argv[1]).resolve(); HOME = Path(os.environ["LOCALAPPDATA"]) / "ClipDeck"
desk = Path(os.environ["USERPROFILE"]) / "Desktop" / "my clips"; desk.mkdir(parents=True, exist_ok=True); exe = desk / "ClipDeck.exe"
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
release = {}; OLD, NEW = "1.5.0", "9.9.9"
class Page(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if release and self.path == "/tester/clipdeck/HEAD/ClipDeck.exe": body = release["file"].read_bytes()
        elif release and self.path == "/tester/clipdeck/HEAD/update.json": body = json.dumps({"version": release["version"], "sha256": sha(release["file"])}).encode()
        else: self.send_response(404); self.end_headers(); return
        self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", 8790), Page).serve_forever, daemon=True).start()
def api(path, body=None):
    r = urllib.request.Request("http://127.0.0.1:8765/api/" + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    try: return json.load(urllib.request.urlopen(r, timeout=60))
    except urllib.error.HTTPError as e: return {"status": e.code, "body": e.read().decode()[:300]}
    except OSError: return {}
def log(): return (HOME / "data" / "log.txt").read_text("utf-8", "replace")[-2500:] if (HOME / "data" / "log.txt").exists() else "no log"
def ps(command): return subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True).stdout.strip()
failed = []
def step(name):
    def run(f):
        t = time.time(); print(f"\n=== {name}", flush=True)
        try: out = f(); print(f"PASS {name} ({time.time()-t:.0f} s)", out or "", flush=True)
        except BaseException as e: failed.append(name); print(f"FAIL {name}: {type(e).__name__}: {str(e)[:1500]}\n{log()}", flush=True)
    return run

@step("first start")
def _():
    shutil.copy(W / "ClipDeck-old.exe", exe)
    subprocess.run([str(exe), "--background"], timeout=900)
    assert api("ping").get("version") == OLD, api("ping")
    return ps(f"'{{0:N0}} MB' -f ((Get-ChildItem -Recurse '{HOME}' | Measure-Object Length -Sum).Sum/1MB)")
@step("window opens")
def _():
    subprocess.run([str(exe)], timeout=60); time.sleep(5)
    seen = ps("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | Where-Object { $_.CommandLine -like '*--app=http://127.0.0.1:8765*' } | ForEach-Object { $_.ProcessId }")
    assert seen, "no ClipDeck window"
@step("starts with Windows, connects to Claude Desktop")
def _():
    assert api("startup", {"on": True}).get("ok"), api("startup", {"on": True})
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run") as k: value = winreg.QueryValueEx(k, "ClipDeck")[0]
    assert str(exe) in value, value
    (Path(os.environ["APPDATA"]) / "Claude").mkdir(exist_ok=True)
    r = api("claude-desktop", {}); config = Path(os.environ["APPDATA"]) / "Claude" / "claude_desktop_config.json"
    assert config.exists(), r
    entry = json.loads(config.read_text("utf-8"))["mcpServers"]["clipdeck"]; env = {**os.environ, **entry.get("env", {})}
    say = '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"t","version":"1"}}}\n{"jsonrpc":"2.0","method":"notifications/initialized"}\n{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n'
    p = subprocess.Popen([entry["command"], *entry["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    p.stdin.write(say); p.stdin.flush(); lines = [p.stdout.readline(), p.stdout.readline()]; p.kill()
    names = [t["name"] for t in json.loads(lines[1])["result"]["tools"]]; assert "copy_format" in names, names
    return f"{len(names)} tools for Claude Desktop"
python = next(iter(HOME.glob("cache/environments-v2/app-*/Scripts/python.exe")), None)
def inside(*args, timeout=900):
    r = subprocess.run([str(python), *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env={**os.environ, "PYTHONPATH": str(HOME / "app"), "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}, cwd=W)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-2500:]
    return r.stdout.strip()[-1500:]
@step("core checks")
def _(): return inside(W / "test_clipdeck.py")
@step("listens to speech and makes a video")
def _():
    ps(f"Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SetOutputToWaveFile('{W}\\talk.wav'); $s.Speak('He has one bullet left, and he still wins the round. That was the best shot of the whole stream.'); $s.Dispose()")
    return inside(W / "test_video.py", W, HOME / "data" / "models")
@step("clip editor in Edge")
def _(): return inside(W / "test_cut.py", W / "work dir" / "src.mp4", W / "talk.wav")
@step("sign-in, posting and Studio in Edge")
def _(): return inside(W / "test_pages.py", W / "work dir" / "final.mp4", W / "work dir" / "cover.jpg")
@step("updates itself")
def _():
    assert api("settings", {"per_day": 5}).get("ok")
    release.update(version=NEW, file=W / "ClipDeck-new.exe"); api("settings", {"updates": True})
    for i in range(90):
        time.sleep(1)
        if api("ping").get("version") == NEW: break
    assert api("ping").get("version") == NEW, (api("ping"), api("state").get("update"))
    assert sha(exe) == sha(W / "ClipDeck-new.exe"), "the file on the desktop is still the old one"
    assert api("state")["settings"]["per_day"] == 5
    return f"{i+1} s"
@step("an old copy does not bring the old version back")
def _():
    subprocess.run([str(W / "ClipDeck-old.exe")], timeout=60); assert api("ping").get("version") == NEW, api("ping")
@step("quits")
def _():
    api("quit", {}); time.sleep(3); assert not api("ping")
print("\nlog:\n" + log()); print("\nFAILED: " + ", ".join(failed) if failed else "\nEVERYTHING PASSED"); sys.exit(bool(failed))
