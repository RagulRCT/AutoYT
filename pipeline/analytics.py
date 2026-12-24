"""Self-learning loop. Every run: (1) pull views/likes/comments for recent uploads (Data API, 1 call), (2) pull average % watched + subs gained (Analytics API, >=2 days old),
(3) score each video, (4) feed the winners/flops back into topic + script prompts, favour winning pillars/templates, and sometimes make a Part 2 of a winner.
Needs the youtube.force-ssl + yt-analytics.readonly scopes on the refresh token (re-run `python3 run.py --auth` once). Without them each part silently skips."""
import datetime, json, urllib.parse, urllib.request
from .upload import _access

def _age_days(h):
    try: return (datetime.datetime.utcnow() - datetime.datetime.fromisoformat(h["uploaded_at"].replace("Z", "")[:19])).total_seconds() / 86400
    except Exception: return 0

def refresh(hist, max_calls=6):
    ups = [h for h in hist if h.get("youtube_id") and h.get("uploaded_at")]
    if not ups: return
    tok = _access(); changed = False
    try:   # views / likes / comments for the 50 most recent uploads, one call
        ids = [h["youtube_id"] for h in ups[-50:]]
        r = json.loads(urllib.request.urlopen(urllib.request.Request("https://www.googleapis.com/youtube/v3/videos?" + urllib.parse.urlencode({"part": "statistics", "id": ",".join(ids)}),
                                                                      headers={"Authorization": "Bearer " + tok}), timeout=30).read())
        st = {i["id"]: i["statistics"] for i in r.get("items", [])}
        for h in ups[-50:]:
            s = st.get(h["youtube_id"])
            if s: h.update(views=int(s.get("viewCount", 0)), likes=int(s.get("likeCount", 0)), comments=int(s.get("commentCount", 0))); changed = True
    except Exception as e: print("  stats skipped:", str(e)[:90])
    todo = [h for h in ups if h.get("avg_view_pct") is None and _age_days(h) >= 2][:max_calls]
    if todo:
        try:
            start = (datetime.date.today() - datetime.timedelta(days=60)).isoformat(); end = datetime.date.today().isoformat()
            for h in todo:
                q = urllib.parse.urlencode({"ids": "channel==MINE", "startDate": start, "endDate": end, "metrics": "views,averageViewPercentage,subscribersGained", "filters": "video==" + h["youtube_id"]})
                r = json.loads(urllib.request.urlopen(urllib.request.Request("https://youtubeanalytics.googleapis.com/v2/reports?" + q, headers={"Authorization": "Bearer " + tok}), timeout=30).read())
                row = (r.get("rows") or [[0, 0, 0]])[0]; h.update(views=row[0], avg_view_pct=round(row[1], 1), subs_gained=row[2]); changed = True
        except Exception as e: print("  retention skipped:", str(e)[:90])
    if changed:
        from .util import save_history; save_history(hist)

def score(h):
    """One number per video: reach, retention, likes, comments and subscribers all count."""
    v = h.get("views") or 0; ret = (h.get("avg_view_pct") or 50) / 50
    return v * ret + 15 * (h.get("likes") or 0) + 40 * (h.get("comments") or 0) + 150 * (h.get("subs_gained") or 0)

def _scored(hist, min_age=1):
    return [h for h in hist if h.get("youtube_id") and h.get("views") is not None and _age_days(h) >= min_age and h.get("kind") != "long"]

def _desc(h): return f"'{h.get('title') or h.get('topic')}' [{h.get('language')}, pillar={h.get('pillar')}, format={h.get('format')}, template={h.get('template')}, views={h.get('views')}, likes={h.get('likes')}, retention={h.get('avg_view_pct')}%]"

def insights(hist):
    """Short text for the LLM: what worked, what flopped. Empty until there are 4+ measured videos."""
    xs = sorted(_scored(hist), key=score, reverse=True)
    if len(xs) < 4: return ""
    return ("LEARNINGS FROM THIS CHANNEL'S OWN RESULTS (use them): BEST videos: " + "; ".join(_desc(h) for h in xs[:3]) +
            ". WORST videos: " + "; ".join(_desc(h) for h in xs[-3:]) +
            ". Make the new video share what the best ones have in common (angle, hook style, specificity, pillar) and avoid what the worst have in common.")

def winner(hist):
    """A clearly strong, not-yet-followed video worth a Part 2 (top score and at least 1.5x the median)."""
    xs = [h for h in _scored(hist, 2) if not h.get("followed_up")]
    allx = sorted(score(h) for h in _scored(hist, 2))
    if len(allx) < 5 or not xs: return None
    best = max(xs, key=score)
    return best if score(best) >= 1.5 * allx[len(allx) // 2] and score(best) > 0 else None

def _avg(hist, key, val):
    xs = [score(h) for h in _scored(hist) if h.get(key) == val]
    return sum(xs) / len(xs) if xs else None

def pillar_weight(hist, name, base=1.0):
    """Favour pillars that did better than the channel average; unexplored ones get a fair chance."""
    allx = [score(h) for h in _scored(hist)]
    a = _avg(hist, "pillar", name)
    if not allx or a is None: return base * 1.2
    mean = sum(allx) / len(allx) or 1
    return base * max(0.4, min(2.5, a / mean))

def weight(hist, kind):
    """Sampling weight for a template: unexplored = 1.5 (try it), otherwise by how well its videos scored vs the rest."""
    a = _avg(hist, "template", kind); allx = [score(h) for h in _scored(hist)]
    if a is None or not allx: return 1.5
    return max(0.4, min(2.5, a / (sum(allx) / len(allx) or 1)))
