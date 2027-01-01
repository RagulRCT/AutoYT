import random, re, xml.etree.ElementTree as ET
from .util import http, llm_json

# Open-ended: the LLM may pick ANY category; this pool is only inspiration (override with "category_pool" in config.json).
FORMATS = {
 "countdown": "Countdown: 'Top 5 ...' ranked from 5 to 1, each item more shocking than the last; #1 is the jaw-drop.",
 "myth_vs_fact": "Myth vs Fact: state a belief everyone holds, slam it as wrong, reveal the surprising truth with proof.",
 "what_if": "What If: pose a wild hypothetical, walk step by step through the real consequences, end on the creepiest/most amazing one.",
 "mystery_story": "Mini mystery: tell it as a story - setup, the unexplained clue, the twist, what experts now believe.",
 "scale_comparison": "Scale: compare the subject to things the viewer knows, with numbers, getting bigger/smaller each scene until the mind breaks.",
 "versus": "Versus: two choices/habits compared over time with real numbers; show how the small difference compounds; end on a clear verdict.",
 "timeline": "Timeline: walk through 4-5 real dated events in order, each a step in one surprising story; end on what it means today.",
 "bignumber": "Big Number: one mind-blowing headline statistic, then 3 quick facts that make the number feel real.",
 "breakdown": "Breakdown: what something is really made of - shares of a whole, with the surprising biggest or smallest piece.",
 "story_path": "Story path: follow ONE connected story through 4-5 real steps, each step causing or leading to the next, ending on a payoff.",
 "scale_dive": "Scale dive: keep zooming from the smallest to the largest real scale, each step ~10x bigger, ending with a mind-bending comparison.",
 "growth_story": "Growth story: how one real thing grew (or collapsed) over time, with real numbers at each stage and a surprising peak or turning point.",
 "inside_look": "Inside look: take something familiar apart layer by layer, each part with one surprising fact.",
 "quiz_challenge": "Quiz: ask a question the viewer will guess wrong, give a beat to think, reveal; invite them to comment their answer.",
 "pov": "POV: speak as 'you' experiencing it moment by moment in second person, immersive and vivid.",
 "one_fact_deep": "One shocking fact, drilled deeper each scene: what, how, why, so what, what it means for you.",
 "rapid_fire": "Rapid fire: 6-7 lightning facts on one theme, each one sentence, relentless pace, best one last.",
 "before_after": "Before vs After / Then vs Now: a dramatic transformation over time with striking numbers.",
 "explain_like_five": "Explain it like I'm five: a hard idea made simple with one everyday analogy and a lightbulb ending.",
 "secret_behind": "The hidden secret behind something familiar everyone uses/sees daily - the thing nobody told you.",
}
DEFAULT_POOL = ["space","black holes & physics","ancient artifacts & archaeology","history mysteries","animals & weird nature","ocean & deep sea","human body & brain",
 "psychology & behavior","technology & AI","future inventions","engineering marvels","money & economics","food science","geography & maps","mythology & legends",
 "India & Tamil heritage","dinosaurs & prehistoric life","optical illusions & puzzles","survival & extreme places","sports science","famous scientists","everyday science hacks",
 "world records","sci-fi vs reality","weather & disasters (science only)","languages & words","architecture","music & sound science","kids fun facts & stories (made for kids)","trending right now"]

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

def pick_format(hist, want=None):
    recent = [h.get("format") for h in hist if h.get("format")][-6:]
    ok = [f for f in FORMATS if f not in recent] or list(FORMATS)
    return want if want in FORMATS else random.choice(ok)

def pick_style(cfg, hist, want=None):
    recent = [h.get("visual_style") for h in hist if h.get("visual_style")][-3:]
    names = list(cfg["visual_styles"]); ok = [n for n in names if n not in recent] or names
    return want if want in cfg["visual_styles"] else random.choice(ok)

def pick_topic(cfg, hist, language, category=None, want_fmt=None):
    done = [h["topic"] for h in hist if h.get("topic")][-150:]
    recent_cats = [h.get("category") for h in hist if h.get("category")][-10:]
    pool = cfg.get("category_pool") or DEFAULT_POOL
    tr = trends(cfg["trends_geo"].get(language, "US"))
    fmt = pick_format(hist, want_fmt); styles = list(cfg["visual_styles"])
    audience = ("Tamil-speaking viewers (Tamil Nadu, Sri Lanka, Singapore, Malaysia); local resonance is a bonus when natural, never at the cost of accuracy"
                if language == "Tamil" else "a global English-speaking audience")
    pillar = None; P = cfg.get("pillars")
    if P and not category:   # content pillars: rotate a few themes so viewers binge one world, never the same pillar twice in a row
        last = [h.get("pillar") for h in hist if h.get("pillar")][-2:]
        names = [n for n in P if n not in last] or list(P)
        try:
            from . import analytics; ws = [analytics.pillar_weight(hist, n, P[n].get("weight", 1)) for n in names]
        except Exception: ws = [P[n].get("weight", 1) for n in names]
        pillar = random.choices(names, ws)[0]; category = pillar
    scope = (f"Content pillar (stay STRICTLY inside it): {pillar} = {P[pillar]['hint']}. category label must start with '{pillar}'." if pillar else
             f"Category is fixed to: {category}." if category else
             f"Choose ANY category you judge will perform best right now - you are NOT limited to this inspiration list: {pool}. "
             f"Avoid the categories used in the last videos: {recent_cats}; keep the channel varied.")
    extra = (cfg.get("_insights") or "") + (f"\nFOLLOW-UP MODE: make every candidate a PART 2 / deeper sequel to this winning video (new facts, same hook style, no repetition): {cfg['_followup']}" if cfg.get("_followup") else "")
    prompt = (f"You are the head of content for a YouTube Shorts channel that grows to millions of subscribers. {scope}\nAudience: {audience}.\n{extra}\n"
              f"Google Trends today (use only if it fits naturally): {tr}\nAlready covered (never repeat or paraphrase): {done}\n"
              f"Video format for this one (make the idea fit it): {fmt} = {FORMATS[fmt]}\n\n"
              "Brainstorm 10 candidate topics. Great Shorts: instantly visual, a curiosity gap in the first 2 seconds, a surprising verifiable fact with a number or comparison, "
              "'wait, WHAT?' + share-worthy, and makes the viewer want to SUBSCRIBE for more of the same (series potential). "
              "No politics, tragedies, crime, medical advice, or real private individuals. "
              "Score each 1-10: curiosity, visual (easy to illustrate), appeal (broad), money (advertiser-friendly, high-RPM audience), accuracy (how sure every claim is true; <8 if shaky).\n"
              f'Return JSON: {{"candidates":[{{"topic":str,"category":str (short label),"kids":bool (true only if genuinely made for children aged 4-9),"hook":str,"visual_style":one of {styles},'
              '"curiosity":int,"visual":int,"appeal":int,"money":int,"accuracy":int,"why":str}]}')
    c = [x for x in llm_json(prompt)["candidates"] if isinstance(x, dict) and x.get("topic")]
    ok = [x for x in c if x.get("accuracy", 0) >= 8 and not _dup(x["topic"], done)] or [x for x in c if not _dup(x["topic"], done)] or c
    best = max(ok, key=lambda x: x.get("curiosity", 5) * 2 + x.get("visual", 5) + x.get("appeal", 5) + x.get("money", 5) + x.get("accuracy", 5))
    cat = (category or best.get("category") or "trending").strip().lower()
    return {"topic": best["topic"], "hook": best.get("hook", ""), "why_trending": best.get("why", ""), "category": cat, "format": fmt,
            "pillar": pillar, "kids": bool(best.get("kids")) or pillar == "kids" or "kids" in cat, "visual_style": pick_style(cfg, hist, best.get("visual_style")),
            "scores": {k: best.get(k) for k in ("curiosity", "visual", "appeal", "money", "accuracy")}}

def manual_topic(cfg, hist, text, category=None):
    cat = (category or "trending").lower()
    return {"topic": text, "hook": "", "why_trending": "", "category": cat, "format": pick_format(hist), "kids": "kids" in cat, "visual_style": pick_style(cfg, hist)}


def pick_long_topic(cfg, hist, language, category=None):
    """Long-form (5+ min, landscape): useful, real, evergreen explainers."""
    done = [h["topic"] for h in hist if h.get("topic")][-150:]
    P = cfg["long"]["pillars"]; last = [h.get("pillar") for h in hist if h.get("pillar")][-2:]
    names = [n for n in P if n not in last] or list(P); pillar = random.choices(names, [P[n].get("weight", 1) for n in names])[0]
    audience = ("Tamil-speaking viewers (Tamil Nadu, Sri Lanka, Singapore, Malaysia); local examples are a bonus" if language == "Tamil" else "a global English-speaking audience")
    prompt = (f"You are the head of content for {cfg['long'].get('channel', 'a respected educational YouTube channel')}. Pillar: {pillar} = {P[pillar]['hint']}.\nAudience: {audience}.\nAlready covered (never repeat): {done}\n"
              "Brainstorm 8 video topics (8-10 minutes) that MCU fans are searching for right now and would binge: strong theories, debates, rankings, 'explained' and 'what happens next' angles. Title idea should be a curiosity-driven promise with a clear opinion or question. "
              f"{cfg.get('_trend') or ''}\nOnly propose topics with a genuinely fresh angle and a scroll-stopping title; discard anything generic. Use only what was publicly announced or widely reported; anything else is clearly a THEORY. No private individuals, tragedies, or invented leaks. "
              f'Return JSON: {{"candidates":[{{"topic":str,"category":str (short label),"hook":str,"search_demand":int (1-10),"usefulness":int (1-10),"accuracy":int (1-10, how sure every claim is true),"hook_strength":int (1-10),"novelty":int (1-10)}}]}}')
    c = llm_json(prompt)["candidates"]
    ok = [x for x in c if x.get("accuracy", 0) >= 8 and not _dup(x["topic"], done)] or [x for x in c if not _dup(x["topic"], done)] or c
    best = max(ok, key=lambda x: x.get("search_demand", 5) + x.get("usefulness", 5) + x.get("hook_strength", 5) * 2 + x.get("novelty", 5) * 2 + x.get("accuracy", 5))
    return {"topic": best["topic"], "hook": best.get("hook", ""), "why_trending": "", "category": (category or best.get("category") or pillar).lower(), "format": "long_explainer", "pillar": pillar,
            "kids": False, "visual_style": pick_style(cfg, hist, cfg["long"].get("visual_style")), "scores": {k: best.get(k) for k in ("search_demand", "usefulness", "accuracy")}}


FALLBACK = ["Why the sky is blue but sunsets are red", "How a black hole is born", "The size of the observable universe", "Why Indian trains run on time zones nobody notices",
            "How a vaccine teaches your body", "Why we dream", "How GPS knows where you are", "What happens inside a lightning bolt", "Why the Moon always shows one face",
            "How the Great Pyramid was really built", "The speed of light explained with a road trip", "Why onions make you cry", "How a rocket escapes Earth",
            "How Chandrayaan-3 landed on the Moon", "Why the ocean is salty", "How the human heart pumps 100,000 times a day", "How a magnet works",
            "Why Mars is red", "How honey bees make honey", "How compound interest quietly builds wealth"]
def fallback_topic(cfg, hist, language):
    """No LLM available: still ship something good from an evergreen list (never repeats while unused ones remain)."""
    done = [h.get("topic") or "" for h in hist]
    left = [t for t in FALLBACK if not _dup(t, done)] or FALLBACK
    t = random.choice(left); return manual_topic(cfg, hist, t, "science")
