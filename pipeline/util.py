import json, os, urllib.request, urllib.parse, urllib.error, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import shutil
FF = (os.environ.get("FFMPEG") or shutil.which("ffmpeg") or
      os.path.expanduser("/tmp/fft/node_modules/ffmpeg-static/ffmpeg"))  # fallback: npm i ffmpeg-static
def _load_env():
    f = os.path.join(ROOT, ".env")
    if os.path.exists(f):
        for ln in open(f):
            ln = ln.strip()
            if ln and not ln.startswith("#") and "=" in ln:
                k, v = ln.split("=", 1); os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
_load_env()
UA = "autotube-local/0.1"

def http(url, data=None, headers=None, timeout=90, retries=3):
    h = {"User-Agent": UA}; h.update(headers or {})
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r: return r.read()
        except Exception as e:
            last = e; time.sleep(2 * (i + 1))
    raise RuntimeError(f"http failed {url[:80]}: {last}")

def load_config():
    return json.load(open(os.path.join(ROOT, "config.json")))

def history():
    p = os.path.join(ROOT, "history.json")
    if not os.path.exists(p): return []
    try: return json.load(open(p))
    except Exception as e:   # corrupt file (e.g. merge-conflict markers): keep a copy, start clean rather than crash every run
        print("  WARNING history.json unreadable, starting fresh:", str(e)[:80]); os.replace(p, p + ".corrupt"); return []

def save_history(h):
    p = os.path.join(ROOT, "history.json"); tmp = p + ".tmp"
    json.dump(h, open(tmp, "w"), indent=2); os.replace(tmp, p)

def utc_now(): 
    import datetime; return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

def pt_date(iso=None):
    """Date in US Pacific time (YouTube API quota resets at midnight PT)."""
    import datetime; from zoneinfo import ZoneInfo
    d = datetime.datetime.fromisoformat(iso) if iso else datetime.datetime.now(datetime.timezone.utc)
    return d.astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()

def _chat(url, key, model, system, prompt):
    body = json.dumps({"model": model, "response_format": {"type": "json_object"},
                       "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}).encode()
    h = {"Content-Type": "application/json"}
    if key: h["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, body, {"User-Agent": UA, **h})
    with urllib.request.urlopen(req, timeout=75) as r:
        return json.loads(json.loads(r.read())["choices"][0]["message"]["content"])

def llm_json(prompt, system="You are a precise assistant. Reply with valid JSON only."):
    """Provider chain: Groq / Gemini if a free key is in env, else keyless Pollinations (1 reply / 45s per IP -> waits)."""
    chain = []
    if os.environ.get("GROQ_API_KEY"): chain.append(("https://api.groq.com/openai/v1/chat/completions", os.environ["GROQ_API_KEY"], "llama-3.3-70b-versatile"))
    if os.environ.get("GEMINI_API_KEY"):   # each Gemini model has its own free quota, so rotate through them when one is rate-limited
        for m in ("gemini-flash-latest", "gemini-flash-lite-latest"):
            chain.append(("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", os.environ["GEMINI_API_KEY"], m))
    chain.append(("https://text.pollinations.ai/openai", None, "openai"))
    last = None
    for attempt in range(8):
        limited = 0
        for url, key, model in chain:
            try:
                r = _chat(url, key, model, system, prompt)
                return {"candidates": r, "scenes": r} if isinstance(r, list) else r   # some models return a bare list
            except urllib.error.HTTPError as e:
                last = e; body = ""
                try: body = e.read().decode("utf-8", "ignore")[:160].replace("\n", " ")
                except Exception: pass
                print(f"  llm {model} http {e.code} {body}")
                if e.code in (429, 503): limited += 1
                if e.code == 402 and "pollinations" in url: print("  llm rate-limited, waiting 48s"); time.sleep(48)
            except Exception as e: last = e; print(f"  llm {model} error {str(e)[:100]}"); time.sleep(3)
        if limited: print(f"  all models rate-limited, waiting {8 * (attempt + 1)}s"); time.sleep(8 * (attempt + 1))
    raise RuntimeError(f"llm failed: {last}")
