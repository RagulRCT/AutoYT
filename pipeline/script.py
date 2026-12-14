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
    return s if visual else fact_check(topic, s, language)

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
