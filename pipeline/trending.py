"""Find what is growing fast in the MCU niche right now (recent videos with the highest views per hour) so new topics ride real demand.
Uses the already-authorised YouTube token (search.list = 100 quota units). Silent no-op on any failure."""
import datetime, json, urllib.parse, urllib.request
from .upload import _access

def _get(url, params, tok):
    return json.loads(urllib.request.urlopen(urllib.request.Request(url + "?" + urllib.parse.urlencode(params), headers={"Authorization": "Bearer " + tok}), timeout=30).read())

def growing(cfg, days=10, top=10):
    qs = cfg.get("long", {}).get("trend_queries", ["MCU theory", "Avengers Doomsday"])
    tok = _access(); since = (datetime.datetime.utcnow() - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ"); ids = {}
    for q in qs[:3]:
        try:
            r = _get("https://www.googleapis.com/youtube/v3/search", {"part": "snippet", "q": q, "type": "video", "order": "viewCount", "publishedAfter": since, "maxResults": 15, "relevanceLanguage": "en", "videoDuration": "long"}, tok)
            for i in r.get("items", []): ids[i["id"]["videoId"]] = i["snippet"]
        except Exception as e: print("  trend search skipped:", str(e)[:80])
    if not ids: return ""
    st = _get("https://www.googleapis.com/youtube/v3/videos", {"part": "statistics", "id": ",".join(list(ids)[:50])}, tok).get("items", [])
    now = datetime.datetime.utcnow(); rows = []
    for v in st:
        sn = ids[v["id"]]; pub = datetime.datetime.strptime(sn["publishedAt"][:19], "%Y-%m-%dT%H:%M:%S")
        hrs = max(6, (now - pub).total_seconds() / 3600); views = int(v["statistics"].get("viewCount", 0)); rows.append((views / hrs, views, sn["title"], sn["channelTitle"]))
    rows.sort(reverse=True)
    return "Fastest-growing MCU videos this week (views/hour, title): " + "; ".join(f"{int(r[0])}/h '{r[2]}'" for r in rows[:top]) + ". Learn WHAT angles, title structures and questions are working, then make a DIFFERENT, better take. Never copy a title or script."
