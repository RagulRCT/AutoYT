import json
from .util import llm_json
from .topics import FORMATS

LANG = {
 "Tamil": "Write in natural, modern SPOKEN Tamil (Tamil script) like a top Tamil YouTuber: short punchy sentences, everyday words, not bookish or formal Tamil. Keep unavoidable technical names in Tamil script. Write small numbers as Tamil words when natural. Use only Tamil words (no Hindi or Sanskrit-heavy words where a common Tamil word exists). NEVER use English/Latin letters, symbols (%, ₹, &, +, /), emojis or brackets in the narration: spell everything out in Tamil script (e.g. 'சதவீதம்', 'ரூபாய்', 'ஏ.ஐ' as 'செயற்கை நுண்ணறிவு'); use commas and full stops so the voice breathes naturally; keep sentences under 12 words.",
 "English": "Write in punchy conversational English at a 7th-grade reading level.",
}
SCHEMA = ('{"title": str (<=70 chars, in the video language, curiosity-driven, never a lie), "thumb_text": str (MAX 4 words in the video language: a number, a shocking word or a burning question, e.g. "WHY IT VANISHED?"; never a full sentence), '
          '"comment": str (one short, specific question to the viewer for the first comment, in the video language, that invites a one-line answer), "description": str (line 1 = one keyword-rich sentence stating exactly what the viewer will learn (the words people would search); line 2 = a question that invites a comment; line 3 = "Next: <one-line teaser of the NEXT video idea in this series>"; then 3 relevant hashtags), "tags": [str] (8-12 search phrases, most specific first), "scenes": [{"narration": str, "image_prompt": str (ENGLISH, vivid, concrete, no text, no real faces), "media": "stock" or "generated" ("stock" = real, searchable things like galaxies, animals, cities, lab, ancient objects; "generated" = abstract/impossible/specific scenes), "stock_query": str (2-3 plain English keywords for a stock-photo search, e.g. "galaxy stars")}]}')

def write_script(cfg, topic, language, visual=None):
    category = topic['category']
    n = cfg["scenes"]; words = int(cfg["duration_target_sec"] * cfg["words_per_sec"][language])
    kids = "Made for kids aged 4-9: joyful, simple words, include one fun question to the child, nothing scary.\n" if topic.get("kids") else ""
    fmt = topic["format"]
    prompt = (f"{cfg.get('_insights') or ''}\nWrite a YouTube Short script. Topic: {topic['topic']}. Suggested hook: {topic.get('hook','')}. Category: {category}. FORMAT (follow its structure strictly, never fall back to a generic facts list): {FORMATS[fmt]}\n{LANG[language]}\n{kids}"
              f"Exactly {n} scenes, about {words} spoken words in total.\n"
              "RETENTION RULES (this decides if it gets millions of views):\n"
              "1. Scene 1 = the hook: <=12 words, a shocking claim or burning question. NO greeting, NO intro.\n"
              "2. Scene 2 opens a loop: promise a payoff that is only delivered near the end.\n"
              "3. Every scene is a NEW revelation that escalates; concrete numbers and vivid comparisons; zero filler.\n"
              "4. A twist or pattern-interrupt around 65% of the way.\n"
              "5. Final scene delivers the payoff AND echoes the hook so the loop invites a replay; end with a short, SPECIFIC subscribe reason tied to this video (e.g. promise the next mind-blowing one on the same theme), never a generic 'like and subscribe'; vary the wording every video.\n"
              "5-HINGE. Link every scene to the previous one by IDEA and a short connector ('but', 'so', 'and that is why'), NEVER by repeating the previous scene's last word or phrase: a scene must not begin with words the previous scene just ended with, and no word or phrase may be said twice in a row anywhere (it sounds like an audio glitch when spoken).\n"
              "5a. LOOP: end on a line that makes the viewer want to re-watch the beginning, but never copy the hook's words; no goodbye or sign-off.\n"
              "5b. Make it unique: unexpected angle, distinctive voice, no stock phrases like 'Did you know' or 'Let's dive in'.\n"
              "5c. PACING MAP: hook (0-2s) -> stakes with a concrete number (2-7s) -> 3-4 escalating beats, each introducing a NEW visual state/reveal that follows from the previous one (7-22s) -> twist/climax with peak contrast (22-28s) -> payoff that loops back into the first line (last 4s). Never let one idea sit longer than ~3 seconds of speech.\n"
              "6a. VOICE: write like one smart, curious friend telling a secret, not a textbook. Every scene must contain at least ONE of: a specific number, a named person/place/thing, a vivid comparison to something in everyday life, or a surprising 'because'. Ban vague words (amazing, incredible, interesting, many, huge) - show the proof instead.\n"
              "6b. ONE core idea per video; cut anything that does not serve it. Make the viewer feel something (awe, surprise, 'that explains so much') at least twice, and give them one line they will want to repeat to a friend.\n"
              "6. Only verifiable facts; if a number is uncertain say 'about' or leave it out.\n"
              + (f"7. The screen shows an animation driven by this DATA: {visual}. Narrate it IN ORDER, one beat per scene (scene 1 hook, then walk through the data, last scene = verdict + replay hook). Use these exact names and numbers; invent no other figures.\n" if visual else "")
              + f"Return JSON: {SCHEMA}")
    s = llm_json(prompt)
    assert len(s["scenes"]) >= 4, "script too short"
    s = s if visual else fact_check(topic, s, language)
    return dedupe(polish(topic, s, language))

def fact_check(topic, s, language):
    prompt = ("You are a strict fact-checker for a science channel. Check every factual claim in this script "
              f"(topic: {topic['topic']}). Remove or soften anything wrong, exaggerated or unverifiable, and delete any claim you cannot attribute to a specific named origin (NASA, ESA, a textbook, a named study), keeping the same language, the same number of scenes, "
              "the hook style and the spoken length. Keep image_prompt in English.\n"
              f"SCRIPT: {s}\nReturn JSON in the SAME schema plus \"issues\": [str] listing what you changed. Schema: {SCHEMA}")
    try:
        f = llm_json(prompt)
        if len(f.get("scenes", [])) == len(s["scenes"]) and all(x.get("narration") and x.get("image_prompt") for x in f["scenes"]):
            f["fact_check_issues"] = f.pop("issues", []); return f
    except Exception as e: print("  fact-check skipped:", e)
    return s


def polish(topic, s, language):
    """Best-of-N for the three things that decide a swipe: the spoken hook, the title and the thumbnail text (one extra free LLM call; skipped on any failure)."""
    first = s["scenes"][0]["narration"]; last = s["scenes"][-1]["narration"]
    prompt = (f"{LANG[language]}\nTopic: {topic['topic']}. Current hook: {first!r}. Current title: {s['title']!r}. Current thumbnail text: {s.get('thumb_text')!r}. Last line of the video: {last!r}.\n"
              "Write 5 alternative HOOKS (max 12 words each, spoken in the first 2 seconds, a concrete shocking claim or a burning question; NO greeting, no 'did you know'; the same facts as the script, "
              "and it must still make sense after the last line, as the video loops), 5 TITLES (max 70 chars, curiosity gap, never a lie), and 5 THUMBNAIL texts (max 4 words). "
              "Include the current ones as candidates too. Score every candidate 1-10 for how likely a stranger is to stop scrolling and keep watching. Pick the single best of each. "
              'Return JSON: {"hook": str, "title": str, "thumb_text": str, "hook_score": int}')
    try:
        r = llm_json(prompt)
        if r.get("hook") and len(r["hook"].split()) <= 16 and r.get("title") and r.get("thumb_text"):
            s["scenes"][0]["narration"] = r["hook"]; s["title"] = r["title"][:90]; s["thumb_text"] = r["thumb_text"]; s["hook_score"] = r.get("hook_score")
    except Exception as e: print("  polish skipped:", str(e)[:80])
    return s


LSCHEMA = ('{"title": str (<=80 chars, in the video language, specific and useful, curiosity without clickbait lies), "thumb_text": str (MAX 4 words), '
           '"description": str (2-3 sentence summary of what the viewer will learn, then 3 hashtags), "tags": [str], "sources": [str] (3-6 real, named, checkable origins: textbooks, institutions, official sites), '
           '"scenes": [{"chapter": str (a short chapter title ONLY on the first scene of each chapter, otherwise ""), "narration": str, "image_prompt": str (ENGLISH, vivid, concrete, no text, no real faces), '
           '"media": "stock" or "generated", "stock_query": str (2-3 plain English keywords for a stock-photo search)}]}')

SC = '{"narration": str, "image_prompt": str (ENGLISH, vivid, concrete, no text, no logos, no UI icons), "media": "stock" or "generated", "stock_query": str (for MCU videos: the REAL actor or director full name alone, e.g. "Robert Downey Jr" or "Anthony Russo" or "Chris Hemsworth", or an event like "San Diego Comic-Con Marvel panel"; leave "" if the scene is about a fictional object/idea)}'

def write_long_script(cfg, topic, language):
    """Outline first, then one small LLM call per chapter (small calls are far less likely to time out or be rate-limited than one huge call)."""
    L = cfg["long"]; n = L["scenes"]; wps = L.get("wps", cfg["words_per_sec"]).get(language, 2.6); total_words = int(L["duration_target_sec"] * wps)
    VOICE = L.get("channel", "an educational channel") + " Clearly label what is CONFIRMED vs RUMOUR vs THEORY; never present a guess as fact; no invented quotes or leaks. Mention film/show names and real cast accurately. Every scene must add a new point, fact, joke or theory step (no padding)."
    o = llm_json(f"Plan a gripping, REAL YouTube commentary video for {VOICE}\nAbout {L['duration_target_sec'] // 60} minutes. Topic: {topic['topic']}. Category: {topic['category']}.\n{LANG[language]}\n"
                 "Return JSON: {\"title\": str (<=80 chars, in the video language, specific and useful, curiosity without lies), \"thumb_text\": str (MAX 4 words), \"description\": str (2-3 sentences on what the viewer will learn, then 3 hashtags), "
                 "\"tags\": [str], \"sources\": [str] (3-6 real, named, checkable origins), \"chapters\": [{\"title\": str (short, in the video language), \"points\": [str] (the facts/steps/example/takeaway this chapter teaches)}]} "
                 "with exactly 6 chapters: the first sets the hook and promise, the last is a recap with one thing to try today. Only verifiable facts; no medical, legal or investment advice.")
    ch = o["chapters"][:6]; k = len(ch); counts = [n // k + (1 if j < n % k else 0) for j in range(k)]; scenes = []; prev = ""
    for j, c in enumerate(ch):
        wc = counts[j]; per = max(25, total_words // n)
        p = (f"You are writing chapter {j + 1}/{k} of a long commentary video for {VOICE}\nTitled {o['title']!r} (topic: {topic['topic']}).\n{LANG[language]}\n"
             f"Chapter: {c['title']}. Cover: {c.get('points')}.\nWrite exactly {wc} scenes, EACH narration about {per} spoken words (at least {int(per * 0.85)}): step by step, concrete example or real number, never filler. "
             + ("Scene 1 is a 1-2 sentence hook stating the question and what the viewer will understand by the end; no greeting, no channel intro. " if j == 0 else f"Continue naturally from: {prev!r}. ")
             + ("End with a tight recap, one thing to try today, and one specific reason to watch the next video; no sign-off cliches. " if j == k - 1 else "End so the next chapter feels like the natural next step. ")
             + f"Only verifiable facts. Return JSON exactly like {{\"scenes\": [{SC}]}}")
        got, bw, ask = [], 0, p
        for t in range(3):
            try:
                r = llm_json(ask); r = r.get("scenes", []) if isinstance(r, dict) else r
                r = [x for x in r if isinstance(x, dict) and x.get("narration")]
                w = sum(len(x["narration"].split()) for x in r)
                if r and w > bw: got, bw = r, w
                if len(r) >= max(2, wc - 1) and w >= wc * per * 0.85: break
                ask = p + f"\nYour last attempt had only {w} words in {len(r)} scenes. Write EXACTLY {wc} scenes of at least {int(per * 1.1)} words EACH, with more detail, examples and numbers."
            except Exception as e: print("  chapter retry:", str(e)[:80])
        if not got: raise RuntimeError(f"chapter {j + 1} failed")
        got[0]["chapter"] = c["title"]
        for x in got[1:]: x["chapter"] = ""
        scenes += got; prev = got[-1]["narration"]
        print(f"  chapter {j + 1}/{k}: {len(got)} scenes, {sum(len(x['narration'].split()) for x in got)} words")
    o["scenes"] = scenes; o.pop("chapters", None)
    try:   # punch up the opening: the first 3 scenes decide retention
        h = [x["narration"] for x in scenes[:3]]
        r = llm_json(f"Rewrite these 3 opening lines of a YouTube MCU commentary ({VOICE}) to be a far stronger hook: open with a bold claim, shocking question or cliffhanger, promise the payoff, zero greeting/filler, keep facts and meaning, same language, similar length.\n{LANG[language]}\nLines: {json.dumps(h, ensure_ascii=False)}\nReturn JSON {{\"lines\": [3 strings]}}")
        ln = r.get("lines") if isinstance(r, dict) else r
        if isinstance(ln, list) and len(ln) == 3 and all(isinstance(x, str) and len(x.split()) >= 8 for x in ln):
            for x, t in zip(scenes[:3], ln): x["narration"] = t
    except Exception as e: print("  hook punch-up skipped:", str(e)[:80])
    return dedupe(o)


import re as _re
def dedupe(s):
    """Remove glitchy repeats: a scene starting with the last word(s) of the previous one, or the same word twice in a row."""
    prev = ""
    for sc in s["scenes"]:
        t = sc["narration"].strip(); pw = prev.split()
        for k in (3, 2, 1):
            if len(pw) >= k:
                tail = " ".join(pw[-k:]).strip(" .,!?:;।").lower()
                if t.lower().lstrip(" .,!?").startswith(tail) and tail:
                    t = t[len(tail):].lstrip(" .,!?:;।-") if len(t.split()) > k + 3 else t; break
        w = t.split(); o = []
        for x in w:
            if o and x.strip(" .,!?:;।").lower() == o[-1].strip(" .,!?:;।").lower() and x.strip(" .,!?:;।"): o[-1] = x; continue
            o.append(x)
        t = " ".join(o)
        sc["narration"] = t; prev = t
    return s


def normalize(s, topic):
    """Whatever the LLM returned, make sure every field the pipeline needs exists."""
    sc = []
    for x in s.get("scenes") or []:
        if not isinstance(x, dict) or not str(x.get("narration", "")).strip(): continue
        x["narration"] = str(x["narration"]).strip(); x.setdefault("chapter", "")
        x["image_prompt"] = str(x.get("image_prompt") or topic["topic"] + ", " + x["narration"][:80])
        x["media"] = x.get("media") if x.get("media") in ("stock", "generated") else "stock"
        x["stock_query"] = str(x.get("stock_query") or " ".join(x["image_prompt"].split()[:3]))
        sc.append(x)
    s["scenes"] = sc; s["title"] = str(s.get("title") or topic["topic"])[:95]; s["thumb_text"] = str(s.get("thumb_text") or " ".join(s["title"].split()[:4]))
    s["description"] = str(s.get("description") or topic["topic"]); s["tags"] = [str(t) for t in (s.get("tags") or []) if t][:15]
    assert len(sc) >= 3, "script has too few usable scenes"
    return s
