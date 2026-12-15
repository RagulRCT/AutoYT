from .util import llm_json
from .topics import FORMATS

LANG = {
 "Tamil": "Write in natural, modern SPOKEN Tamil (Tamil script) like a top Tamil YouTuber: short punchy sentences, everyday words, not bookish or formal Tamil. Keep unavoidable technical names in Tamil script. Write small numbers as Tamil words when natural.",
 "English": "Write in punchy conversational English at a 7th-grade reading level.",
}
SCHEMA = ('{"title": str (<=70 chars, in the video language, curiosity-driven, never a lie), "thumb_text": str (MAX 4 words in the video language: a number, a shocking word or a burning question, e.g. "WHY IT VANISHED?"; never a full sentence), '
          '"description": str (line 1 = "Next: <one-line teaser of the NEXT video idea in this same series, to make viewers binge>", then 2 lines + 3 hashtags), "tags": [str], "scenes": [{"narration": str, "image_prompt": str (ENGLISH, vivid, concrete, no text, no real faces), "media": "stock" or "generated" ("stock" = real, searchable things like galaxies, animals, cities, lab, ancient objects; "generated" = abstract/impossible/specific scenes), "stock_query": str (2-3 plain English keywords for a stock-photo search, e.g. "galaxy stars")}]}')

def write_script(cfg, topic, language, visual=None):
    category = topic['category']
    n = cfg["scenes"]; words = int(cfg["duration_target_sec"] * cfg["words_per_sec"][language])
    kids = "Made for kids aged 4-9: joyful, simple words, include one fun question to the child, nothing scary.\n" if topic.get("kids") else ""
    fmt = topic["format"]
    prompt = (f"Write a YouTube Short script. Topic: {topic['topic']}. Suggested hook: {topic.get('hook','')}. Category: {category}. FORMAT (follow its structure strictly, never fall back to a generic facts list): {FORMATS[fmt]}\n{LANG[language]}\n{kids}"
              f"Exactly {n} scenes, about {words} spoken words in total.\n"
              "RETENTION RULES (this decides if it gets millions of views):\n"
              "1. Scene 1 = the hook: <=12 words, a shocking claim or burning question. NO greeting, NO intro.\n"
              "2. Scene 2 opens a loop: promise a payoff that is only delivered near the end.\n"
              "3. Every scene is a NEW revelation that escalates; concrete numbers and vivid comparisons; zero filler.\n"
              "4. A twist or pattern-interrupt around 65% of the way.\n"
              "5. Final scene delivers the payoff AND echoes the hook so the loop invites a replay; end with a short, SPECIFIC subscribe reason tied to this video (e.g. promise the next mind-blowing one on the same theme), never a generic 'like and subscribe'; vary the wording every video.\n"
              "5-HINGE. Every scene must pick up from the last words of the previous one ('but', 'so', 'and that is why', a repeated key word) - never a standalone fact; the viewer should feel pulled scene to scene.\n"
              "5a. SEAMLESS LOOP: write the very last words so they continue grammatically into the first words of scene 1 (the Short replays automatically); never end with a goodbye or sign-off.\n"
              "5b. Make it unique: unexpected angle, distinctive voice, no stock phrases like 'Did you know' or 'Let's dive in'.\n"
              "5c. PACING MAP: hook (0-2s) -> stakes with a concrete number (2-7s) -> 3-4 escalating beats, each introducing a NEW visual state/reveal that follows from the previous one (7-22s) -> twist/climax with peak contrast (22-28s) -> payoff that loops back into the first line (last 4s). Never let one idea sit longer than ~3 seconds of speech.\n"
              "6. Only verifiable facts; if a number is uncertain say 'about' or leave it out.\n"
              + (f"7. The screen shows an animation driven by this DATA: {visual}. Narrate it IN ORDER, one beat per scene (scene 1 hook, then walk through the data, last scene = verdict + replay hook). Use these exact names and numbers; invent no other figures.\n" if visual else "")
              + f"Return JSON: {SCHEMA}")
    s = llm_json(prompt)
    assert len(s["scenes"]) >= 4, "script too short"
    s = s if visual else fact_check(topic, s, language)
    return polish(topic, s, language)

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

def write_long_script(cfg, topic, language):
    L = cfg["long"]; n = L["scenes"]; wps = cfg["words_per_sec"][language]
    words = int(L["duration_target_sec"] * wps); need = int(L["min_sec"] * wps * 1.08)
    prompt = (f"Write the script of a USEFUL, REAL educational YouTube video of about {L['duration_target_sec'] // 60} minutes (landscape, long form). Topic: {topic['topic']}. Category: {topic['category']}.\n{LANG[language]}\n"
              f"Exactly {n} scenes, about {words} spoken words in total (about {words // n} words per scene; the total MUST be at least {need} words).\n"
              "STRUCTURE: scene 1 = a 1-2 sentence hook that states the concrete question or problem and what the viewer will be able to do/understand by the end (no greeting, no 'welcome', no channel intro). "
              "Then 4-6 CHAPTERS, each 3-5 scenes: one clear idea per chapter, explained step by step with a concrete example, real numbers or a worked calculation, and one practical takeaway the viewer can use. "
              "Put a short chapter title in 'chapter' on the first scene of each chapter (scene 1 also gets a chapter such as 'Intro'). "
              "Open a loop early ('by the end you will know X') and pay it off. Every scene hands over to the next (a question, 'but', 'so'). Mid-video: a surprising fact or common misconception corrected. "
              "Final scenes: a tight recap of the key takeaways, one thing to try today, and one specific reason to watch the next video. No sign-off clichés.\n"
              "QUALITY: this must teach something real and correct. Only verifiable facts; say 'about' when unsure; attribute key claims to a named origin (a textbook, an institution, an official source). "
              "No medical, legal or investment advice; no politics or tragedy; no filler, no repetition, no padding.\n"
              f"Return JSON: {LSCHEMA}")
    best = None
    for attempt in range(3):
        s = llm_json(prompt)
        wc = sum(len(x["narration"].split()) for x in s["scenes"])
        if len(s["scenes"]) >= 14 and (best is None or wc > best[0]): best = (wc, s)
        if wc >= need and len(s["scenes"]) >= 14: break
        print(f"  long script too short ({wc} words, need {need}), retrying")
        prompt += f"\nIMPORTANT: your last attempt had only {wc} words. Write MORE per scene (about {words // n} words each)."
    assert best, "long script failed"
    s = best[1]; s["scenes"][0]["chapter"] = s["scenes"][0].get("chapter") or "Intro"
    return s
