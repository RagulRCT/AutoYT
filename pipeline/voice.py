import asyncio, os, json, subprocess, wave
import edge_tts
from .util import FF
SR = 44100

async def _synth(text, voice, rate):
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

async def _run(cfg, script, outdir):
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
