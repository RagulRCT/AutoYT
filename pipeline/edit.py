import os, subprocess
from .util import FF
W, H, FPS = 1080, 1920, 30

def _t(s): h = int(s // 3600); m = int(s % 3600 // 60); return f"{h}:{m:02d}:{s % 60:05.2f}"
def _bgr(hexrgb): return hexrgb[4:6] + hexrgb[2:4] + hexrgb[0:2]

# Caption presets: size, words per chunk, outline, box background, vertical margin, alignment, upper-case, highlight scale
CAP_STYLES = {
 "classic":  {"size": 92, "per": 3, "out": 7, "box": False, "mv": 520, "al": 2, "upper": True,  "scale": 115},
 "boxed":    {"size": 76, "per": 3, "out": 0, "box": True,  "mv": 430, "al": 2, "upper": False, "scale": 108},
 "pop":      {"size": 130, "per": 1, "out": 9, "box": False, "mv": 760, "al": 2, "upper": True,  "scale": 100},
 "lower":    {"size": 70, "per": 4, "out": 5, "box": False, "mv": 250, "al": 2, "upper": False, "scale": 100},
 "top":      {"size": 84, "per": 2, "out": 8, "box": False, "mv": 360, "al": 8, "upper": True,  "scale": 112},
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

def render(cfg, images, scenes, total, wav, outdir, out_mp4):
    ass = os.path.join(outdir, "caps.ass"); make_ass(cfg, scenes, ass)
    inputs, filt = [], []
    ends = [s["end"] + 0.18 for s in scenes]; starts = [0.0] + ends[:-1]
    for i, img in enumerate(images):
        d = ends[i] - starts[i]; n = int(round(d * FPS))
        vid = os.path.join(outdir, f"vid{i}.mp4")
        if os.path.exists(vid):   # stock video clip: loop/trim to the scene length, cover-crop to portrait
            inputs += ["-stream_loop", "-1", "-t", f"{d:.3f}", "-i", vid]
            filt.append(f"[{i}:v]fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,format=yuv420p[v{i}]"); continue
        inputs += ["-i", img]
        z = "min(zoom+0.0007,1.18)" if i % 2 == 0 else "if(eq(on,0),1.18,max(zoom-0.0007,1.0))"
        x = "iw/2-(iw/zoom/2)" + ("+on*0.6" if i % 3 == 1 else "-on*0.6" if i % 3 == 2 else "")
        filt.append(f"[{i}:v]crop=iw:ih*0.93:0:0,scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
                    f"zoompan=z='{z}':x='{x}':y='ih/2-(ih/zoom/2)':d={n}:s={W}x{H}:fps={FPS},setsar=1[v{i}]")
    n_img = len(images)
    filt.append("".join(f"[v{i}]" for i in range(n_img)) + f"concat=n={n_img}:v=1:a=0[cat]")
    filt.append(f"[cat]eq=saturation=1.1:contrast=1.04,ass=caps.ass[outv]")
    cmd = [FF, "-y", "-v", "error", *inputs, "-i", wav, "-filter_complex", ";".join(filt), "-map", "[outv]", "-map", f"{n_img}:a",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-r", str(FPS), "-shortest", out_mp4]
    subprocess.run(cmd, cwd=outdir, check=True)
    return out_mp4
