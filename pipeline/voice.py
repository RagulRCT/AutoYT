import asyncio, os, json, subprocess, wave
import edge_tts
from .util import FF
SR = 44100

import re
def clean(text, voice):
    """Make text TTS-friendly: spell out symbols, drop characters the voice reads badly, normalise punctuation for natural pauses."""
    t = text.replace("%", " சதவீதம்" if voice.startswith("ta") else " percent").replace("₹", "ரூபாய் " if voice.startswith("ta") else "rupees ").replace("&", " and ")
    t = re.sub(r"[\*\_#\[\]\(\)\{\}<>\"“”‘’~^|\\]", " ", t); t = re.sub(r"[\u2600-\u27BF\U0001F000-\U0001FAFF]", "", t)
    t = t.replace("—", ", ").replace("–", ", ").replace("...", ", ").replace("…", ", ").replace(" - ", ", ")
    return re.sub(r"\s+", " ", t).strip()

async def _synth(text, voice, rate):
    text = clean(text, voice) or text
    for a in range(6):
        try:
            c = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
            words, audio = [], b""
            async for ch in c.stream():
                if ch["type"] == "audio": audio += ch["data"]
                elif ch["type"] == "WordBoundary":
                    words.append({"w": ch["text"], "s": ch["offset"] / 1e7, "e": (ch["offset"] + ch["duration"]) / 1e7})
            if audio and words: return audio, words
        except Exception as e:
            print("voice retry", a, e); await asyncio.sleep(1.5 * (a + 1))
    raise RuntimeError("voice failed")

def _pcm(mp3, t0, t1):
    return subprocess.run([FF, "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0:.3f}", "-i", mp3, "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                          capture_output=True, check=True).stdout

GEM_MODELS = ("gemini-3.8-flash-lite-tts", "gemini-3.8-flash-tts", "gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts")

def _gem_synth(text, voice, tempo, outdir, i, lang="ta-IN"):
    """Gemini TTS (far more natural than edge-tts for Tamil). Plain text only: any instruction text gets read aloud.
    Returns (pcm bytes at SR, word timings estimated from character counts over the trimmed speech)."""
    import base64, json, re, time, urllib.request, urllib.error
    key = os.environ["GEMINI_API_KEY"]; last = None
    body = json.dumps({"contents": [{"parts": [{"text": text}]}], "generationConfig": {"responseModalities": ["AUDIO"],
            "speechConfig": {"languageCode": lang, "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}).encode()
    for attempt in range(3):
        for m in GEM_MODELS:
            try:
                r = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={key}", body,
                               {"Content-Type": "application/json"}), timeout=90).read())
                part = r["candidates"][0]["content"]["parts"][0]["inlineData"]; raw = base64.b64decode(part["data"])
                src = os.path.join(outdir, f"g{i}.bin"); open(src, "wb").write(raw)
                fmt = [] if raw[:4] == b"RIFF" else ["-f", "s16le", "-ar", "24000", "-ac", "1"]
                af = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,areverse" + (f",atempo={tempo}" if tempo != 1 else "")
                pcm = subprocess.run([FF, "-v", "error", *fmt, "-i", src, "-af", af, "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
                dur = len(pcm) / 2 / SR
                if dur < 0.3: raise RuntimeError("empty audio")
                toks = text.split(); wts = [len(t.strip()) + (3 if t[-1:] in ",.!?;:" else 0) for t in toks]; tot = float(sum(wts)); t = 0.0; words = []
                for tok, wt in zip(toks, wts):
                    d = dur * wt / tot; words.append({"w": tok, "s": t, "e": t + d * 0.92}); t += d
                return pcm, words
            except urllib.error.HTTPError as e: last = f"{m} http {e.code}"
            except Exception as e: last = f"{m} {str(e)[:60]}"
        time.sleep(8 * (attempt + 1))
    raise RuntimeError("gemini tts failed: " + str(last))

def _run_gemini(cfg, script, outdir):
    voice = cfg.get("gemini_tts_voices", {}).get(cfg["_lang"], "Kore"); tempo = cfg.get("gemini_tts_tempo", 1.2)
    pcm = bytearray(); scenes = []
    for i, sc in enumerate(script["scenes"]):
        p, words = _gem_synth(clean(sc["narration"], "ta") or sc["narration"], voice, tempo, outdir, i)
        start = len(pcm) // 2 / SR; pcm += p; end = len(pcm) // 2 / SR
        scenes.append({"start": start, "end": end, "words": [{"w": w["w"], "s": start + w["s"], "e": start + w["e"]} for w in words]})
        pcm += b"\x00\x00" * int(0.18 * SR)
    wav = os.path.join(outdir, "vo.wav")
    with wave.open(wav, "wb") as f: f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR); f.writeframes(bytes(pcm))
    return wav, scenes, len(pcm) // 2 / SR

async def _run(cfg, script, outdir):
    if cfg.get("gemini_tts") and cfg.get("_lang") in cfg.get("gemini_tts_langs", ["Tamil"]) and os.environ.get("GEMINI_API_KEY"):
        try:
            r = await asyncio.to_thread(_run_gemini, cfg, script, outdir); print("  voice: Gemini TTS"); return r
        except Exception as e: print("  Gemini TTS unavailable, using edge-tts:", str(e)[:100])
    pcm = bytearray(); scenes = []
    sem = asyncio.Semaphore(5)
    async def one(sc):
        async with sem: return await _synth(sc["narration"], cfg["_voice"], cfg["voice_rate"])
    res = await asyncio.gather(*[one(sc) for sc in script["scenes"]])
    for i, sc in enumerate(script["scenes"]):
        audio, words = res[i]
        mp3 = os.path.join(outdir, f"v{i}.mp3"); open(mp3, "wb").write(audio)
        t0 = max(0, words[0]["s"] - 0.03); t1 = words[-1]["e"] + 0.12
        start = len(pcm) // 2 / SR
        pcm += _pcm(mp3, t0, t1)
        end = len(pcm) // 2 / SR
        scenes.append({"start": start, "end": end, "words": [{"w": w["w"], "s": start + w["s"] - t0, "e": start + w["e"] - t0} for w in words]})
        pcm += b"\x00\x00" * int(0.18 * SR)
    wav = os.path.join(outdir, "vo.wav")
    with wave.open(wav, "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR); f.writeframes(bytes(pcm))
    return wav, scenes, len(pcm) // 2 / SR

def make_voice(cfg, script, outdir): return asyncio.run(_run(cfg, script, outdir))
