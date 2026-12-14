"""Free feedback loop: YouTube Analytics API (read-only) -> average % watched per video, stored in history.json, then used to favour templates that hold viewers.
Needs the yt-analytics.readonly scope on the refresh token (re-run --auth once). Without it everything here silently skips."""
import datetime, json, urllib.parse, urllib.request
from .upload import _access

def refresh(hist, max_calls=6):
    todo = [h for h in hist if h.get("youtube_id") and h.get("avg_view_pct") is None and h.get("uploaded_at") and
            (datetime.datetime.utcnow() - datetime.datetime.fromisoformat(h["uploaded_at"].replace("Z", "")[:19])).days >= 2][:max_calls]
    if not todo: return
    tok = _access(); start = (datetime.date.today() - datetime.timedelta(days=60)).isoformat(); end = datetime.date.today().isoformat()
    for h in todo:
        q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": start, "endDate": end, "metrics": "views,averageViewPercentage,subscribersGained", "filters": "video==" + h["youtube_id"]})
        r = json.loads(urllib.request.urlopen(urllib.request.Request("https://youtubeanalytics.googleapis.com/v2/reports?" + q, headers={"Authorization": "Bearer " + tok}), timeout=30).read())
        row = (r.get("rows") or [[0, 0, 0]])[0]; h.update(views=row[0], avg_view_pct=round(row[1], 1), subs_gained=row[2])
    from .util import save_history; save_history(hist)

def weight(hist, kind):
    """Sampling weight for a template: unexplored = 1.5 (try it), otherwise 0.5 + average % watched / 50."""
    xs = [h["avg_view_pct"] for h in hist if h.get("template") == kind and h.get("avg_view_pct") is not None]
    return 1.5 if not xs else 0.5 + (sum(xs) / len(xs)) / 50
