"""Image providers, best first. Keyed providers have no 45s limit; anonymous Pollinations is the slow last resort.
 PEXELS_API_KEY (stock photos, free) | CF_ACCOUNT_ID + CF_API_TOKEN (Cloudflare FLUX, free daily quota) | POLLINATIONS_API_KEY | anonymous"""
import base64, hashlib, io, json, os, time, urllib.parse, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageStat
from .util import UA

LAND = False   # long-form: landscape media
def _req(url, data=None, headers=None, timeout=150):
    return urllib.request.urlopen(urllib.request.Request(url, data, {"User-Agent": UA, **(headers or {})}), timeout=timeout).read()

def _cloudflare(prompt, seed):
    u = f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID']}/ai/run/@cf/black-forest-labs/flux-1-schnell"
    r = json.loads(_req(u, json.dumps({"prompt": prompt[:2000], "steps": 6, "seed": seed}).encode(),
                        {"Authorization": "Bearer " + os.environ["CF_API_TOKEN"], "Content-Type": "application/json"}))
    return base64.b64decode(r["result"]["image"])

def _pexels(query, seed):
    r = json.loads(_req("https://api.pexels.com/v1/search?" + urllib.parse.urlencode({"query": query, "orientation": "portrait", "per_page": 8}),
                        {"Authorization": os.environ["PEXELS_API_KEY"]}))
    ph = r.get("photos") or []
    if not ph: raise RuntimeError("no pexels result")
    return _req(ph[seed % len(ph)]["src"]["portrait"])

def _pixabay(query, seed, kind="photo"):
    r = json.loads(_req("https://pixabay.com/api/?" + urllib.parse.urlencode({"key": os.environ["PIXABAY_API_KEY"], "q": query, "orientation": "horizontal" if LAND else "vertical",
                                                                              "image_type": kind, "per_page": 12, "safesearch": "true", **({"min_width": 1600} if LAND else {"min_height": 1200})})))
    hits = r.get("hits") or []
    if not hits: raise RuntimeError("no pixabay result")
    return _req(hits[seed % len(hits)]["largeImageURL"])

def _pixabay_video(query, seed, kind="all"):
    r = json.loads(_req("https://pixabay.com/api/videos/?" + urllib.parse.urlencode({"key": os.environ["PIXABAY_API_KEY"], "q": query, "video_type": kind,
                                                                                    "per_page": 20, "safesearch": "true"})))
    hits = [h for h in (r.get("hits") or []) if h.get("duration", 0) >= 3]
    if not hits: raise RuntimeError("no pixabay video")
    v = hits[seed % len(hits)]["videos"]
    for size in (("large", "medium", "small", "tiny") if LAND else ("medium", "small", "large", "tiny")):
        if v.get(size, {}).get("url"): return _req(v[size]["url"], timeout=120)
    raise RuntimeError("no pixabay video url")

def _nasa(query, seed):
    """NASA Image and Video Library: public-domain real space photos. No key."""
    r = json.loads(_req("https://images-api.nasa.gov/search?" + urllib.parse.urlencode({"q": query, "media_type": "image", "page_size": 20})))
    items = [i for i in r["collection"]["items"] if i.get("links")]
    if not items: raise RuntimeError("no nasa result")
    href = items[seed % len(items)]["links"][0]["href"]
    for suffix in ("~large.jpg", "~medium.jpg", "~thumb.jpg"):
        try: return _req(href.replace("~thumb.jpg", suffix).replace(" ", "%20"))
        except Exception: continue
    raise RuntimeError("nasa download failed")

def _commons(query, seed):
    """Wikimedia Commons: only items whose licence says public domain / CC0."""
    r = json.loads(_req("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": "filetype:bitmap " + query, "gsrnamespace": 6, "gsrlimit": 25, "prop": "imageinfo",
        "iiprop": "url|size|extmetadata", "iiurlwidth": 1200, "format": "json"})))
    ok = []
    for pg in (r.get("query", {}).get("pages", {}) or {}).values():
        ii = (pg.get("imageinfo") or [{}])[0]; lic = (ii.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "")).lower()
        if ii.get("thumburl") and ("public domain" in lic or "cc0" in lic or lic == "pd") and ii.get("width", 0) >= 800: ok.append(ii["thumburl"])
    if not ok: raise RuntimeError("no commons public-domain result")
    return _req(ok[seed % len(ok)])

ATTR = []   # credits for CC-BY / CC-BY-SA pictures used (required by those licences)
def _commons_cc(query, seed):
    """Wikimedia Commons photos of real people/events (e.g. Comic-Con panels): CC0, public domain, CC-BY, CC-BY-SA only. Credit is recorded in ATTR."""
    import re as _r
    r = json.loads(_req("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": "filetype:bitmap " + query, "gsrnamespace": 6, "gsrlimit": 30, "prop": "imageinfo",
        "iiprop": "url|size|extmetadata", "iiurlwidth": 1600, "format": "json"})))
    ok = []
    for pg in (r.get("query", {}).get("pages", {}) or {}).values():
        ii = (pg.get("imageinfo") or [{}])[0]; em = ii.get("extmetadata", {}); lic = em.get("LicenseShortName", {}).get("value", "")
        if ii.get("thumburl") and ii.get("width", 0) >= 700 and _r.match(r"(?i)(public domain|cc0|pd|cc[ -]by(-sa)?[ -]\d)", lic):
            who = _r.sub("<[^>]+>", "", em.get("Artist", {}).get("value", "Wikimedia Commons"))[:60]
            ok.append((ii["thumburl"], f"{who} / {lic} / {pg.get('title', '').replace('File:', '')[:50]}"))
    if not ok: raise RuntimeError("no commons result")
    u, credit = ok[seed % len(ok)]; d = _req(u)
    if credit not in ATTR: ATTR.append(credit)
    return d

def _openverse(query, seed):
    """Openverse: CC0 / public domain / CC-BY / CC-BY-SA images cleared for commercial use. Credit recorded in ATTR."""
    r = json.loads(_req("https://api.openverse.org/v1/images/?" + urllib.parse.urlencode({"q": query, "license_type": "commercial", "license": "cc0,pdm,by,by-sa", "page_size": 20, "size": "large", "aspect_ratio": "wide" if LAND else "tall"}), headers={"User-Agent": "video-automation/1.0"}))
    ok = [x for x in r.get("results", []) if x.get("url") and not x.get("mature")]
    if not ok: raise RuntimeError("no openverse result")
    x = ok[seed % len(ok)]; d = _req(x["url"], headers={"User-Agent": "video-automation/1.0"})
    credit = f"{(x.get('creator') or 'unknown')[:50]} / CC {x.get('license', '').upper()} {x.get('license_version', '')} / {(x.get('title') or '')[:40]}".strip()
    if credit not in ATTR: ATTR.append(credit)
    return d

_SPACE = ("space", "astronom", "universe", "planet", "cosmos", "physics", "black hole", "galax", "solar", "nasa")
_REAL = _SPACE + ("history", "nature", "animal", "geograph", "science", "earth", "ancient", "engineer")

def _hf(prompt, seed):
    return _req("https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell", json.dumps({"inputs": prompt[:1000], "parameters": {"seed": seed}}).encode(),
                {"Authorization": "Bearer " + os.environ["HF_TOKEN"], "Content-Type": "application/json", "Accept": "image/jpeg"})

_gem_dead = set()
def _gemini(prompt, seed):
    key = os.environ["GEMINI_API_KEY"]; last = None
    for model in ("gemini-3.1-flash-image", "gemini-2.5-flash-image"):
        if model in _gem_dead: continue
        body = {"contents": [{"parts": [{"text": "Generate a vertical 9:16 image, no text or watermark: " + prompt}]}],
                "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]}}
        if True: body["generationConfig"]["imageConfig"] = {"aspectRatio": "9:16"}
        try:
            r = json.loads(_req(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}", json.dumps(body).encode(),
                                {"Content-Type": "application/json"}, timeout=120))
            for part in r["candidates"][0]["content"]["parts"]:
                if "inlineData" in part: return base64.b64decode(part["inlineData"]["data"])
            last = "no image in reply"
        except urllib.error.HTTPError as e:
            last = f"{model} http {e.code}"
            if e.code in (400, 403, 404, 429): _gem_dead.add(model)   # not free for this key / quota gone: stop trying it
        except Exception as e: last = str(e)
    raise RuntimeError(last or "gemini image unavailable")

import threading
_poll_lock = threading.Lock()
def _pollinations(prompt, seed, model):
    with _poll_lock: return _pollinations_locked(prompt, seed, model)

def _pollinations_locked(prompt, seed, model):
    url = "https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt) + f"?width={1920 if LAND else 1080}&height={1080 if LAND else 1920}&nologo=true&model={model}&seed={seed}"
    h = {"Authorization": "Bearer " + os.environ["POLLINATIONS_API_KEY"]} if os.environ.get("POLLINATIONS_API_KEY") else {}
    for _ in range(6):
        try: return _req(url, headers=h)
        except urllib.error.HTTPError as e:
            if e.code == 402: print("  anonymous limit hit, waiting 46s (add a key in .env to skip this)"); time.sleep(46)
            else: time.sleep(4)
        except Exception: time.sleep(4)
    raise RuntimeError("pollinations failed")

def _ok(data, seen):
    """Reject tiny/blank/too-dark/duplicate images so we never ship a bad frame."""
    try: im = Image.open(io.BytesIO(data)).convert("RGB")
    except Exception: return False
    if im.width < 480 or im.height < 480 or len(data) < 8000: return False
    st = ImageStat.Stat(im.convert("L"))
    if st.stddev[0] < 12 or st.mean[0] < 8: return False
    h = hashlib.md5(im.resize((16, 16)).tobytes()).hexdigest()
    if h in seen: return False
    seen.add(h); return True

def _still_from_video(mp4_path):
    from .util import FF
    import subprocess
    jpg = mp4_path[:-4] + ".jpg"
    subprocess.run([FF, "-y", "-v", "error", "-ss", "1", "-i", mp4_path, "-frames:v", "1", "-q:v", "2", jpg], check=True)
    return open(jpg, "rb").read()

def _one(cfg, i, sc, seen, outdir):
    """Returns (jpg_bytes, video_path_or_None). Stock-friendly scenes try Pixabay video -> Pixabay image -> Pollinations;
    abstract scenes try Pollinations -> Pixabay image. Whichever provider fails, the other is the fallback."""
    prompt = f"{sc['image_prompt']}, {cfg['image_style']}"
    q = sc.get("stock_query") or " ".join(sc["image_prompt"].split()[:4])
    kind = cfg.get("_pix_kind", "photo"); vkind = cfg.get("_vkind", "film")
    pix = bool(os.environ.get("PIXABAY_API_KEY")) and cfg.get("image_source", "mixed") in ("mixed", "pixabay", "stock")
    poll = ("img", lambda s: _pollinations(prompt, s, cfg["image_model"]))
    stock = []
    if pix:
        if cfg.get("use_video", True) and sc.get("media", "stock") != "generated": stock.append(("vid", lambda s: _pixabay_video(q, s, vkind)))
        stock.append(("img", lambda s: _pixabay(q, s, kind)))
    chain = ([poll] + stock[-1:]) if sc.get("media") == "generated" else (stock + [poll])
    cat = (cfg.get("_category") or "").lower()
    if cfg.get("real_footage", True) and sc.get("media", "stock") != "generated":   # real public-domain pictures first when the topic suits them
        if any(k in cat or k in q.lower() for k in _REAL): chain.insert(0, ("img", lambda s: _commons(q, s)))
        if any(k in cat or k in q.lower() for k in _SPACE): chain.insert(0, ("img", lambda s: _nasa(q, s)))
    if cfg.get("_long") and (sc.get("stock_query") or "").strip():   # MCU commentary: real cast / director / convention photos first, comic-style art as fallback
        sq = sc["stock_query"]; chain = [("img", lambda s: _commons_cc(sq, s)), ("img", lambda s: _openverse(sq, s)), ("img", lambda s: _commons_cc(sq + " cosplay", s)), ("img", lambda s: _openverse("marvel cosplay comic con", s)), poll]
    if os.environ.get("GEMINI_API_KEY") and cfg.get("gemini_images"): chain.insert(0, ("img", lambda s: _gemini(prompt, s)))
    if os.environ.get("CF_ACCOUNT_ID") and os.environ.get("CF_API_TOKEN"): chain.insert(0, ("img", lambda s: _cloudflare(prompt, s)))
    for attempt in range(4):
        seed = i * 7 + 3 + attempt * 1000
        for kind_, fn in chain:
            try:
                d = fn(seed)
                if kind_ == "vid":
                    vp = os.path.join(outdir, f"vid{i}.mp4"); open(vp, "wb").write(d); still = _still_from_video(vp)
                    if _ok(still, seen): return still, vp
                    os.remove(vp); print(f"  scene {i + 1}: video rejected, trying next source")
                elif _ok(d, seen): return d, None
                else: print(f"  scene {i + 1}: image rejected by quality check, retrying")
            except Exception as e: print(f"  scene {i + 1}: provider failed ({str(e)[:70]})")
    raise RuntimeError(f"no valid media for scene {i + 1}")

def _placeholder(i):
    import random
    a = [(20 + 40 * ((i * 3) % 4), 40, 90 + 30 * (i % 3)), (90, 30 + 30 * (i % 4), 120), (15, 70 + 20 * (i % 3), 110)][i % 3]
    w, h = (1920, 1080) if LAND else (1080, 1920)
    g = Image.linear_gradient("L").resize((w, h)); im = Image.composite(Image.new("RGB", (w, h), (10, 10, 20)), Image.new("RGB", (w, h), a), g)
    b = io.BytesIO(); im.save(b, "JPEG", quality=90); return b.getvalue()

def make_images(cfg, script, outdir):
    keyed = bool(os.environ.get("CF_ACCOUNT_ID") and os.environ.get("CF_API_TOKEN") or os.environ.get("PEXELS_API_KEY") or os.environ.get("PIXABAY_API_KEY") or os.environ.get("POLLINATIONS_API_KEY"))
    seen = set(); scenes = script["scenes"]; paths = [os.path.join(outdir, f"img{i}.jpg") for i in range(len(scenes))]
    def job(i):
        try: jpg, vp = _one(cfg, i, scenes[i], seen, outdir)
        except Exception as e:   # never fail a whole video over one scene: use a clean gradient frame
            print(f"  scene {i + 1}: using placeholder ({str(e)[:60]})"); jpg, vp = _placeholder(i), None
        open(paths[i], "wb").write(jpg); print("media", i + 1, "/", len(scenes), "(video)" if vp else "(image)")
    if keyed:
        with ThreadPoolExecutor(8) as ex: list(ex.map(job, range(len(scenes))))
    else:
        for i in range(len(scenes)): job(i)
    return paths
