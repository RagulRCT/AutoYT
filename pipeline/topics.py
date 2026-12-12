import random, re, xml.etree.ElementTree as ET
from .util import http, llm_json

CATS = {
 "space": "space and astronomy: real missions, planets, black holes, scale comparisons, things that sound fake but are true",
 "kids": "kids aged 4-9 (MADE FOR KIDS): joyful animal/nature/science facts or a tiny moral story, simple words, a fun question to the child, nothing scary",
 "scifi": "real science behind sci-fi: time dilation, wormholes, AI, teleportation, future tech, 'could this really happen?'",
 "artifacts": "real ancient artifacts and archaeological mysteries that are well documented (e.g. Antikythera mechanism, Keeladi, Sutton Hoo, Baghdad battery debates) - only facts experts accept",
 "trending": "whatever is genuinely trending today, given a curiosity angle. NO politics, tragedies, crime, medical advice, or private individuals",
}

def weighted(d):
    items = [(k, v) for k, v in d.items() if v > 0]
    return random.choices([k for k, _ in items], [v for _, v in items])[0]

def trends(geo):
    try: root = ET.fromstring(http(f"https://trends.google.com/trending/rss?geo={geo}"))
    except Exception: return []
    ns = {"ht": "https://trends.google.com/trending/rss"}; out = []
    for it in root.iter("item"):
        news = [n.findtext("ht:news_item_title", namespaces=ns) for n in it.findall("ht:news_item", ns)]
        out.append({"trend": it.findtext("title"), "news": [n for n in news if n][:2]})
    return out[:20]

def _tok(s): return set(re.findall(r"\w+", s.lower()))
def _dup(t, done): return any(len(_tok(t) & _tok(d)) / max(1, len(_tok(t) | _tok(d))) > 0.5 for d in done)

def pick_topic(cfg, hist, language, category):
    done = [h["topic"] for h in hist if h.get("topic")][-120:]
    tr = trends(cfg["trends_geo"].get(language, "US"))
    audience = ("Tamil-speaking viewers (Tamil Nadu, Sri Lanka, Singapore, Malaysia); local resonance is a bonus when natural (ISRO, Keeladi, Chola heritage...) but never at the cost of accuracy"
                if language == "Tamil" else "a global English-speaking audience")
    prompt = (f"You are the head of content for a YouTube Shorts channel that gets millions of views. Category: {CATS[category]}.\nAudience: {audience}.\n"
              f"Today's Google Trends (inspiration, use only if it fits naturally): {tr}\nAlready covered (never repeat or paraphrase): {done}\n\n"
              "Brainstorm 10 candidate topics. Great Shorts topics: instantly visual, trigger a curiosity gap in the first 2 seconds, "
              "one surprising verifiable fact with a number or comparison, make people say 'wait, WHAT?' and share it. "
              "Score each honestly 1-10: curiosity (curiosity gap), visual (easy to illustrate with images), appeal (broad appeal), "
              "money (RPM potential: advertiser-friendly, educated/high-income audience interest such as technology, science, engineering, economics, health-safe facts, history; avoid topics advertisers shun), "
              "accuracy (how sure you are every claim is true and well documented; below 8 if shaky).\n"
              'Return JSON: {"candidates":[{"topic":str,"hook":str,"curiosity":int,"visual":int,"appeal":int,"money":int,"accuracy":int,"why":str}]}')
    c = llm_json(prompt)["candidates"]
    ok = [x for x in c if x.get("accuracy", 0) >= 8 and not _dup(x["topic"], done)] or [x for x in c if not _dup(x["topic"], done)] or c
    best = max(ok, key=lambda x: x["curiosity"] * 2 + x["visual"] + x["appeal"] + x.get("money", 5) + x["accuracy"])
    return {"topic": best["topic"], "hook": best.get("hook", ""), "why_trending": best.get("why", ""), "scores": {k: best.get(k) for k in ("curiosity", "visual", "appeal", "money", "accuracy")}}
