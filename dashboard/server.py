"""AutoYT dashboard + scheduler. python dashboard/server.py -> http://127.0.0.1:8800 (localhost only)."""
import datetime, http.server, json, os, queue, shutil, subprocess, sys, threading, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
from pipeline.util import pt_date
PY = sys.executable
STATE = os.path.join(ROOT, "schedule_state.json"); lock = threading.RLock()
q = queue.Queue(); cur = {"job": None, "proc": None, "log": ""}; queued = []

def cfg(): return json.load(open(os.path.join(ROOT, "config.json")))
def hist():
    p = os.path.join(ROOT, "history.json"); return json.load(open(p)) if os.path.exists(p) else []
def load_state():
    try: return json.load(open(STATE))
    except Exception: return {"enabled": True, "slots": {}}
def save_state(s):
    with lock: json.dump(s, open(STATE + ".tmp", "w"), indent=1); os.replace(STATE + ".tmp", STATE)

def uploads_today():  # YouTube quota resets at midnight Pacific
    today = pt_date()
    return sum(1 for h in hist() if h.get("status") == "uploaded" and h.get("uploaded_at") and pt_date(h["uploaded_at"]) == today)

def enqueue(job):
    with lock: queued.append(job)
    q.put(job)

def run_job(job):
    args = []
    if job["kind"] == "upload": args = ["--upload-run", job["run"]]
    else:
        for k in ("topic", "language", "category"):
            if job.get(k): args += [f"--{k}", job[k]]
        if job.get("slot"): args += ["--slot", job["slot"]]
    cur.update(job=job, log=f"$ run.py {' '.join(args)}\n")
    p = subprocess.Popen([PY, "-u", "run.py", *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True); cur["proc"] = p
    for line in p.stdout: cur["log"] += line
    p.wait(); code = p.returncode
    if job.get("slot"):
        st = load_state(); sl = st["slots"].setdefault(job["slot"], {}); sl["finished"] = time.time(); sl["exit"] = code
        rec = [h for h in hist() if h.get("slot") == job["slot"]][-1:]
        sl["status"] = rec[0]["status"] if rec else "failed"; sl["run"] = rec[0]["run"] if rec else None
        save_state(st)
    cur.update(job=None, proc=None)

def worker():
    while True:
        job = q.get()
        with lock: queued[:] = [j for j in queued if j is not job]
        try: run_job(job)
        except Exception as e: cur["log"] += f"\nWORKER ERROR {e}\n"; cur.update(job=None, proc=None)

def cleanup():
    keep = cfg().get("keep_days", 10) * 86400
    for h in hist():
        d = os.path.join(ROOT, "runs", h["run"])
        if h.get("status") == "uploaded" and os.path.isdir(d) and time.time() - os.path.getmtime(d) > keep: shutil.rmtree(d, ignore_errors=True)

def tick():
    c = cfg(); st = load_state(); now = datetime.datetime.now()
    if not (st.get("enabled") and c.get("scheduler_enabled", True)): return
    for t in c["schedule_times"]:
        h, m = map(int, t.split(":")); due = now.replace(hour=h, minute=m, second=0, microsecond=0)
        key = f"{now.date()}|{t}"; sl = st["slots"].get(key)
        age = (now - due).total_seconds() / 60
        if age < 0 or age > c.get("catchup_minutes", 100): continue
        if sl is None:
            if uploads_today() + sum(1 for j in queued if j["kind"] == "gen") + (1 if cur["job"] and cur["job"]["kind"] == "gen" else 0) >= (c.get("daily_upload_limit", 0) or 10**9):
                st["slots"][key] = {"status": "quota_skipped"}; save_state(st); continue
            st["slots"][key] = {"status": "queued", "queued_at": time.time(), "attempts": 1}; save_state(st)
            enqueue({"kind": "gen", "slot": key}); 
        elif sl.get("status") in ("failed", "upload_failed") and sl.get("attempts", 1) < 2 and not any(j.get("slot") == key for j in queued) and not (cur["job"] and cur["job"].get("slot") == key):
            sl.update(status="queued", attempts=sl.get("attempts", 1) + 1); save_state(st); enqueue({"kind": "gen", "slot": key})
    for k in list(st["slots"]):  # prune old days
        if k.split("|")[0] < str(now.date() - datetime.timedelta(days=14)): st["slots"].pop(k); save_state(st)

def loop():
    n = 0
    while True:
        try:
            tick(); n += 1
            if n % 120 == 0: cleanup()
        except Exception as e: print("tick error", e)
        time.sleep(30)

def schedule_view():
    c = cfg(); st = load_state(); now = datetime.datetime.now(); today = str(now.date()); H = hist(); byslot = {h.get("slot"): h for h in H if h.get("slot")}
    slots = []
    for t in c["schedule_times"]:
        key = f"{today}|{t}"; sl = st["slots"].get(key, {}); rec = byslot.get(key, {})
        hh, mm = map(int, t.split(":")); due = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        status = rec.get("status") or sl.get("status") or ("waiting" if due > now else "missed")
        if cur["job"] and cur["job"].get("slot") == key: status = "running"
        slots.append({"time": t, "key": key, "status": status, "in_sec": int((due - now).total_seconds()), "language": rec.get("language"), "category": rec.get("category"),
                      "topic": rec.get("topic"), "title": rec.get("title"), "youtube_id": rec.get("youtube_id"), "run": rec.get("run"), "error": rec.get("error"), "attempts": sl.get("attempts")})
    tok = os.path.join(ROOT, "token.json")
    return {"enabled": st.get("enabled", True) and c.get("scheduler_enabled", True), "slots": slots, "uploads_today": uploads_today(), "limit": c.get("daily_upload_limit", 0) or len(c.get("schedule_times", [])),
            "queue": [{"kind": j["kind"], "slot": j.get("slot"), "topic": j.get("topic"), "language": j.get("language"), "category": j.get("category")} for j in queued],
            "current": cur["job"], "running": bool(cur["proc"]), "log": cur["log"][-5000:],
            "token_age_days": round((time.time() - os.path.getmtime(tok)) / 86400, 1) if os.path.exists(tok) else None,
            "now": now.strftime("%Y-%m-%d %H:%M:%S"),
            "recent": [h for h in reversed(H)][:60]}

class Hd(http.server.BaseHTTPRequestHandler):
    def _send(self, code, body, ct="application/json"):
        b = body if isinstance(body, bytes) else body.encode(); self.send_response(code)
        self.send_header("Content-Type", ct); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path == "/": return self._send(200, open(os.path.join(ROOT, "dashboard/index.html"), "rb").read(), "text/html; charset=utf-8")
        if self.path == "/api/config": return self._send(200, json.dumps(cfg(), ensure_ascii=False, indent=2))
        if self.path == "/api/schedule": return self._send(200, json.dumps(schedule_view(), ensure_ascii=False))
        for pre, f, ct in (("/video/", "final.mp4", "video/mp4"), ("/thumb/", "thumb.jpg", "image/jpeg")):
            if self.path.startswith(pre):
                p = os.path.join(ROOT, "runs", os.path.basename(self.path[len(pre):]), f)
                if os.path.exists(p): return self._send(200, open(p, "rb").read(), ct)
        self._send(404, "{}")
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0)); d = json.loads(self.rfile.read(n) or b"{}")
        if self.path == "/api/config":
            json.dump(d, open(os.path.join(ROOT, "config.json"), "w"), indent=2, ensure_ascii=False); return self._send(200, '{"ok":true}')
        if self.path == "/api/toggle":
            st = load_state(); st["enabled"] = bool(d.get("enabled")); save_state(st); return self._send(200, "{}")
        if self.path == "/api/run":
            enqueue({"kind": "gen", **{k: d[k] for k in ("topic", "language", "category") if d.get(k)}}); return self._send(200, '{"queued":true}')
        if self.path == "/api/run-slot":  # human trigger of a specific slot now
            st = load_state(); st["slots"][d["key"]] = {"status": "queued", "attempts": 1}; save_state(st); enqueue({"kind": "gen", "slot": d["key"]}); return self._send(200, "{}")
        if self.path == "/api/upload":
            enqueue({"kind": "upload", "run": os.path.basename(d["run"])}); return self._send(200, '{"queued":true}')
        if self.path == "/api/cancel":
            if cur["proc"]: cur["proc"].terminate()
            return self._send(200, "{}")
        self._send(404, "{}")
    def log_message(self, *a): pass

if __name__ == "__main__":
    threading.Thread(target=worker, daemon=True).start(); threading.Thread(target=loop, daemon=True).start()
    http.server.ThreadingHTTPServer(("127.0.0.1", 8800), Hd).serve_forever()
