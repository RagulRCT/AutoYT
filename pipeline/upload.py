"""YouTube upload via Data API v3 (stdlib only). One-time: python run.py --auth  (needs client_secret.json from Google Cloud, free).
NOTE: uploads from an un-audited API project are forced private by YouTube."""
import json, os, urllib.parse, urllib.request, http.server, threading, webbrowser
from .util import ROOT, http as _http
SECRET, TOKEN = os.path.join(ROOT, "client_secret.json"), os.path.join(ROOT, "token.json")
SCOPE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl https://www.googleapis.com/auth/yt-analytics.readonly"   # analytics scope = read-only stats; old tokens without it just skip the feedback loop

def _client():
    if os.environ.get("GOOGLE_CLIENT_ID"):   # cloud (GitHub Actions secrets)
        return {"client_id": os.environ["GOOGLE_CLIENT_ID"], "client_secret": os.environ["GOOGLE_CLIENT_SECRET"],
                "token_uri": "https://oauth2.googleapis.com/token", "auth_uri": "https://accounts.google.com/o/oauth2/auth"}
    d = json.load(open(SECRET)); return d.get("installed") or d.get("web")

def refresh_token():
    return os.environ.get("YT_REFRESH_TOKEN") or json.load(open(TOKEN))["refresh_token"]

def authorize():
    c = _client(); code = {}
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(s):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(s.path).query); code["c"] = q.get("code", [""])[0]
            s.send_response(200); s.end_headers(); s.wfile.write(b"Authorized. You can close this tab.")
        def log_message(s, *a): pass
    srv = http.server.HTTPServer(("127.0.0.1", 8765), H)
    url = c["auth_uri"] + "?" + urllib.parse.urlencode({"client_id": c["client_id"], "redirect_uri": "http://127.0.0.1:8765", "response_type": "code",
                                                         "scope": SCOPE, "access_type": "offline", "prompt": "consent"})
    print("Open this URL:", url); webbrowser.open(url); srv.handle_request()
    tok = json.loads(_http(c["token_uri"], urllib.parse.urlencode({"code": code["c"], "client_id": c["client_id"], "client_secret": c["client_secret"],
                                                                  "redirect_uri": "http://127.0.0.1:8765", "grant_type": "authorization_code"}).encode()))
    json.dump(tok, open(TOKEN, "w")); os.chmod(TOKEN, 0o600); print("token saved")

def _access():
    c = _client()
    r = json.loads(_http(c["token_uri"], urllib.parse.urlencode({"client_id": c["client_id"], "client_secret": c["client_secret"],
                                                                "refresh_token": refresh_token(), "grant_type": "refresh_token"}).encode()))
    return r["access_token"]

def set_thumbnail(vid, jpg):
    at = _access()
    req = urllib.request.Request(f'https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}', open(jpg, 'rb').read(), {'Authorization': f'Bearer {at}', 'Content-Type': 'image/jpeg'}, method='POST')
    urllib.request.urlopen(req, timeout=120).read()

def upload(cfg, script, mp4, thumb=None, kids=False, language='English', long=False):
    meta = {"snippet": {"title": script["title"][:100], "description": script["description"] + ("" if long else "\n\n#Shorts"), "tags": script["tags"] + cfg["tags_extra"], "categoryId": "27", "defaultAudioLanguage": "ta" if language == "Tamil" else "en", "defaultLanguage": "ta" if language == "Tamil" else "en"},
            "status": {"privacyStatus": cfg["privacy"], "selfDeclaredMadeForKids": bool(kids), "containsSyntheticMedia": bool(cfg["ai_disclosure"])}}
    at = _access(); size = os.path.getsize(mp4)
    req = urllib.request.Request("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", json.dumps(meta).encode(),
        {"Authorization": f"Bearer {at}", "Content-Type": "application/json", "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    loc = urllib.request.urlopen(req).headers["Location"]
    put = urllib.request.Request(loc, open(mp4, "rb").read(), {"Content-Type": "video/mp4"}, method="PUT")
    vid = json.loads(urllib.request.urlopen(put, timeout=1800).read())["id"]
    if thumb and os.path.exists(thumb):
        try: set_thumbnail(vid, thumb)
        except Exception as e: print("thumbnail not set (channel must be phone-verified):", e)
    return vid


def comment(vid, text):
    """Post the first comment (a question) as the channel; YouTube's API cannot pin it, but an early owner comment still seeds replies. Needs the force-ssl scope."""
    at = _access()
    body = json.dumps({"snippet": {"videoId": vid, "topLevelComment": {"snippet": {"textOriginal": text[:500]}}}}).encode()
    urllib.request.urlopen(urllib.request.Request("https://www.googleapis.com/youtube/v3/commentThreads?part=snippet", body, {"Authorization": f"Bearer {at}", "Content-Type": "application/json"}), timeout=30).read()
