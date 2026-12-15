import os, subprocess
from .util import FF
W, H, FPS = 1080, 1920, 30
def set_size(w, h, fps):
    global W, H, FPS
    W, H, FPS = w, h, fps

def _t(s): h = int(s // 3600); m = int(s % 3600 // 60); return f"{h}:{m:02d}:{s % 60:05.2f}"
def _bgr(hexrgb): return hexrgb[4:6] + hexrgb[2:4] + hexrgb[0:2]

# Caption presets: size, words per chunk, outline, box background, vertical margin, alignment, upper-case, highlight scale
CAP_STYLES = {
 "classic":  {"size": 92, "per": 3, "out": 7, "box": False, "mv": 520, "al": 2, "upper": True,  "scale": 115},
 "boxed":    {"size": 76, "per": 3, "out": 0, "box": True,  "mv": 430, "al": 2, "upper": False, "scale": 108},
 "pop":      {"size": 130, "per": 1, "out": 9, "box": False, "mv": 760, "al": 2, "upper": True,  "scale": 100},
 "lower":    {"size": 70, "per": 4, "out": 5, "box": False, "mv": 250, "al": 2, "upper": False, "scale": 100},
 "top":      {"size": 84, "per": 2, "out": 8, "box": False, "mv": 360, "al": 8, "upper": True,  "scale": 112},
 "head":     {"size": 60, "per": 4, "out": 0, "box": True,  "mv": 110, "al": 8, "upper": False, "scale": 106},   # top strip, used over templates
 "long":     {"size": 54, "per": 7, "out": 0, "box": True,  "mv": 60, "al": 2, "upper": False, "scale": 106},   # landscape long-form: subtitle band
 "bigmiddle": {"size": 104, "per": 2, "out": 8, "box": False, "mv": 0, "al": 5, "upper": True, "scale": 118},
}

def make_ass(cfg, scenes, path):
    st = CAP_STYLES[cfg.get("_cap", "classic")]; tamil = cfg.get("_lang") == "Tamil"
    hi, fg = _bgr(cfg["caption_highlight"]), _bgr(cfg["caption_color"])
    font = cfg.get("_font", "Arial Black"); fsz = int(st["size"] * (0.86 if tamil else 1)); per = min(st["per"], 2) if tamil else st["per"]
    up = st["upper"] and not tamil
    bs, back = (3, "&HB0000000") if st["box"] else (1, "&H80000000")
    out = [f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\n"
           "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
           f"Style: Cap,{font},{fsz},&H00{fg},&H00{fg},&H00000000,{back},-1,0,0,0,100,100,0,0,{bs},{14 if st['box'] else st['out']},3,{st['al']},60,60,{st['mv']},1\n\n"
           "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
    if cfg.get("_ep"):   # series episode badge, top-right, whole video
        out[0] = out[0].replace("\n\n[Events]", "\nStyle: Badge,Arial Black,46,&H00FFFFFF,&H00FFFFFF,&H00000000,&HA0000000,-1,0,0,0,100,100,0,0,3,10,0,9,60,60,150,1\n\n[Events]")
        out.append(f"Dialogue: 1,{_t(0)},{_t(scenes[-1]['end'] + 1)},Badge,,0,0,0,,#{cfg['_ep']}")
    f = (lambda w: w.upper()) if up else (lambda w: w)
    for sc in scenes:
        ws = sc["words"]
        for i in range(0, len(ws), per):
            ch = ws[i:i + per]
            for k, w in enumerate(ch):
                s = w["s"]; e = ch[k + 1]["s"] if k + 1 < len(ch) else max(w["e"], s + 0.2) + 0.05
                txt = " ".join((f"{{\\c&H00{hi}&\\fscx{st['scale']}\\fscy{st['scale']}}}{f(x['w'])}{{\\r}}" if j == k else f(x["w"])) for j, x in enumerate(ch))
                out.append(f"Dialogue: 0,{_t(s)},{_t(e)},Cap,,0,0,0,,{{\\fad(0,0)}}{txt}")
    open(path, "w").write("\n".join(out) + "\n")

GRADES = {
 "natural": "eq=saturation=1.1:contrast=1.04",
 "warm": "eq=saturation=1.2:contrast=1.06,colorbalance=rs=.08:bs=-.08:rm=.05:bm=-.05",
 "cool": "colorbalance=rs=-.06:bs=.1:bm=.05,eq=saturation=1.15:contrast=1.06",
 "teal_orange": "colorbalance=rs=-.08:gs=-.02:bs=.1:rh=.12:bh=-.1,eq=saturation=1.25:contrast=1.08",
 "punchy": "eq=saturation=1.45:contrast=1.15:gamma=0.95",
 "film": "curves=preset=vintage,noise=alls=6:allf=t,eq=saturation=0.95",
 "vignette": "eq=saturation=1.3:contrast=1.08,vignette=PI/5",
 "soft": "eq=saturation=1.05:contrast=0.97:brightness=0.03",
}
TRANS = ["fade", "fadeblack", "wipeleft", "wiperight", "slideleft", "slideright", "slideup", "slidedown", "circleopen", "dissolve", "smoothleft", "smoothright", "radial", "vertopen", "horzopen"]
MOTIONS = ["zin", "zout", "panl", "panr", "panu", "pand", "zin_tl"]

def pick_look(hist=()):
    """Random edit look per video: colour grade, transition style (cut / one repeated / mixed), Ken Burns motions, flips."""
    import random
    last = [(h.get("edit_style") or "").split("|")[0] for h in hist][-2:]
    grade = random.choice([g for g in GRADES if g not in last] or list(GRADES))
    mode = random.choice(["cut", "one", "mixed", "mixed"])
    trans = [random.choice(TRANS)] if mode == "one" else None
    return {"grade": grade, "mode": mode, "trans": trans, "td": round(random.uniform(0.22, 0.4), 2), "speed": random.uniform(0.0005, 0.0011),
            "flip": random.random() < 0.3, "label": f"{grade}|{mode if mode != 'one' else trans[0]}"}

def _motion(kind, n, speed):
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if kind == "zin": return f"min(zoom+{speed:.5f},1.2)", cx, cy
    if kind == "zout": return f"if(eq(on,0),1.2,max(zoom-{speed:.5f},1.0))", cx, cy
    if kind == "zin_tl": return f"min(zoom+{speed:.5f},1.2)", "0", "0"
    if kind == "panl": return "1.14", f"(iw-iw/zoom)*(1-on/{n})", cy
    if kind == "panr": return "1.14", f"(iw-iw/zoom)*on/{n}", cy
    if kind == "panu": return "1.14", cx, f"(ih-ih/zoom)*(1-on/{n})"
    return "1.14", cx, f"(ih-ih/zoom)*on/{n}"

def _audio(cfg, ends, total, vidx, nin):
    """Voice + generated ambient music (ducked under the voice) + whoosh effects at scene changes. No downloads, no licences: all synthesised by ffmpeg.
    Returns (extra input args, filter parts, output label)."""
    import random
    if not cfg.get("music", True) or cfg.get("_nomusic"): return [], [f"[{vidx}:a]anull[aout]"], "[aout]"
    root = random.choice([110.0, 123.47, 130.81, 146.83, 164.81]); mode = random.choice([[1, 6 / 5, 3 / 2], [1, 5 / 4, 3 / 2], [1, 4 / 3, 3 / 2]])
    bpm = random.choice([76, 84, 92, 100, 108]); beat = 60 / bpm; fr = [root * r for r in mode] + [root * 2]
    pad = "+".join(f"0.09*sin(2*PI*{x:.2f}*t)" for x in fr)
    pulse = f"0.45*sin(2*PI*{root / 2:.2f}*t)*exp(-7*mod(t,{beat:.3f}))"
    hat = f"0.12*(random(0)-0.5)*exp(-30*mod(t+{beat / 2:.3f},{beat:.3f}))"
    extra = ["-f", "lavfi", "-t", f"{total + 1:.2f}", "-i", f"aevalsrc=exprs='{pad}+{pulse}+{hat}':s=44100:c=mono"]
    mus = nin; times = [e for e in ends[:-1]]; random.shuffle(times); times = sorted(times[:6]); K = len(times)
    parts = [f"[{vidx}:a]asplit=2[vo][vsc]",
             f"[{mus}:a]lowpass=f=2200,volume=0.22,afade=t=in:d=1.2,afade=t=out:st={max(total - 1.5, 0.1):.2f}:d=1.5[m]",
             "[m][vsc]sidechaincompress=threshold=0.015:ratio=9:attack=10:release=400[duck]"]
    labels = ["[vo]", "[duck]"]
    if K:
        extra += ["-f", "lavfi", "-t", "0.7", "-i", "anoisesrc=d=0.7:c=pink:r=44100:a=0.4"]; w = nin + 1
        parts.append(f"[{w}:a]highpass=f=300,lowpass=f=7000,afade=t=in:d=0.25,afade=t=out:st=0.3:d=0.4,volume=0.5,asplit={K}" + "".join(f"[w{i}]" for i in range(K)))
        for i, tt in enumerate(times):
            ms = max(int((tt - 0.15) * 1000), 0); parts.append(f"[w{i}]adelay={ms}|{ms}[a{i}]"); labels.append(f"[a{i}]")
    parts.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=limit=0.95[aout]")
    return extra, parts, "[aout]"

def render(cfg, images, scenes, total, wav, outdir, out_mp4):
    import random
    look = cfg.get("_look") or pick_look()
    ass = os.path.join(outdir, "caps.ass"); make_ass(cfg, scenes, ass)
    inputs, filt = [], []
    ends = [s["end"] + 0.18 for s in scenes]; starts = [0.0] + ends[:-1]
    bg = os.path.join(outdir, "bg.mp4")
    if os.path.exists(bg):   # template video: one pre-rendered animation, no per-scene images
        inputs = ["-i", bg]; N = 1; look = {**look, "mode": "cut", "trans": None}
        filt.append(f"[0:v]fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,format=yuv420p[cat]")
    else:
        cut = look["mode"] == "cut"; td = look["td"]; N = len(images)
        durs = [ends[i] - starts[i] for i in range(N)]
        flip = ",hflip" if look["flip"] else ""
        for i, img in enumerate(images):
            dd = durs[i] + (0 if cut else td); n = int(round(dd * FPS))
            vid = os.path.join(outdir, f"vid{i}.mp4")
            tail = f",fps={FPS},settb=1/{FPS},format=yuv420p"
            if os.path.exists(vid):   # stock video clip: loop/trim to the scene length, cover-crop to portrait
                inputs += ["-stream_loop", "-1", "-t", f"{dd:.3f}", "-i", vid]
                filt.append(f"[{i}:v]fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1{flip}{tail}[v{i}]"); continue
            if cfg.get("_long"): inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dd:.3f}", "-i", img]
            else: inputs += ["-i", img]
            if cfg.get("_long"):   # long-form: no zoompan (slow); cheap cover-crop, stock video clips already move
                filt.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}{flip},setsar=1{tail}[v{i}]"); continue
            z, x, y = _motion(random.choice(MOTIONS), n, look["speed"])
            PW, PH = (int(W * 2), int(H * 2)) if H > W else (int(W * 1.4) // 2 * 2, int(H * 1.4) // 2 * 2)
            filt.append(f"[{i}:v]crop=iw:ih*0.93:0:0,scale={PW}:{PH}:force_original_aspect_ratio=increase,crop={PW}:{PH}{flip},"
                        f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W}x{H}:fps={FPS},setsar=1{tail}[v{i}]")
        if cut or N == 1:
            filt.append("".join(f"[v{i}]" for i in range(N)) + f"concat=n={N}:v=1:a=0[cat]")
        else:
            acc, off = "v0", 0.0
            for k in range(1, N):
                off += durs[k - 1]; t = look["trans"][0] if look["trans"] else random.choice(TRANS)
                filt.append(f"[{acc}][v{k}]xfade=transition={t}:duration={td}:offset={off:.3f}[x{k}]"); acc = f"x{k}"
            filt.append(f"[{acc}]null[cat]")
    cta = os.path.join(outdir, "cta.mov"); use_cta = os.path.exists(cta) and not cfg.get("_nocta") and total > 6
    gr = GRADES[look['grade']] if not os.path.exists(bg) else 'null'
    if use_cta:
        inputs += ["-itsoffset", f"{total - 2.6:.2f}", "-i", cta]; ci = N; N += 1
        filt.append(f"[cat]{gr},ass=caps.ass[pre];[pre][{ci}:v]overlay=0:1380:eof_action=pass:format=auto[outv]")
    else: filt.append(f"[cat]{gr},ass=caps.ass[outv]")
    extra, aparts, alabel = _audio(cfg, ends, total, N, N + 1)
    cmd = [FF, "-y", "-v", "error", *inputs, "-i", wav, *extra, "-filter_complex", ";".join(filt + aparts), "-map", "[outv]", "-map", alabel,
           "-c:v", "libx264", "-preset", "ultrafast" if cfg.get("_long") else "veryfast", "-crf", "20" if H > W else "24", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-r", str(FPS), "-shortest", out_mp4]
    try: subprocess.run(cmd, cwd=outdir, check=True)
    except subprocess.CalledProcessError:   # safety net: fancy look/audio failed -> re-render plain
        if look["mode"] == "cut" and look["grade"] == "natural" and cfg.get("_nomusic") and cfg.get("_nocta"): raise
        print("  edit look/audio failed, retrying plain"); cfg["_nomusic"] = True; cfg["_nocta"] = True
        cfg["_look"] = {**look, "mode": "cut", "trans": None, "grade": "natural", "label": "natural|cut(fallback)"}
        return render(cfg, images, scenes, total, wav, outdir, out_mp4)
    return out_mp4
