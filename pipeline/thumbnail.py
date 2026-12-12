"""Click-worthy thumbnail: punchy crop, boosted colour/contrast, vignette, big 2-tone text with a colour accent bar and a category tag.
Pillow builds the image; ffmpeg+libass draws the text (libass shapes Tamil correctly, Pillow here has no raqm). Layout/colour vary per video."""
import os, random, subprocess
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageChops
from .util import FF
W, H = 1280, 720
ACCENTS = [("00D4FF", "FFD400"), ("3D3DFF", "FFFFFF"), ("FF4D00", "FFE600"), ("00C853", "FFFFFF"), ("FF1744", "FFE600"), ("C77DFF", "FFFFFF")]  # (BGR accent for last word, tag colour) as RRGGBB below

def _bgr(rgb): return rgb[4:6] + rgb[2:4] + rgb[0:2]

def _base(src, layout):
    im = Image.open(src).convert("RGB"); iw, ih = im.size
    ch = int(iw * H / W); top = int(ih * random.choice([0.18, 0.25, 0.32]))
    im = im.crop((0, top, iw, min(ih, top + ch)))
    z = 1.18; w, h = im.size; im = im.crop((int(w * (1 - 1 / z) / 2), int(h * (1 - 1 / z) / 2), int(w * (1 + 1 / z) / 2), int(h * (1 + 1 / z) / 2))).resize((W, H), Image.LANCZOS)
    im = ImageEnhance.Color(im).enhance(1.55); im = ImageEnhance.Contrast(im).enhance(1.25); im = ImageEnhance.Brightness(im).enhance(1.08)
    im = im.filter(ImageFilter.UnsharpMask(2, 120, 3))
    vig = Image.new("L", (W, H), 0); d = ImageDraw.Draw(vig); d.ellipse((-W * 0.25, -H * 0.3, W * 1.25, H * 1.3), fill=255); vig = vig.filter(ImageFilter.GaussianBlur(120))
    im = Image.composite(im, Image.new("RGB", (W, H), (0, 0, 0)), ImageChops.add(vig, Image.new("L", (W, H), 70)))
    side = Image.new("L", (W, H)); d = ImageDraw.Draw(side)   # darken the text side so the words pop and the subject stays bright
    for x in range(W):
        a = int(170 * max(0, 1 - x / (W * 0.62))) if layout != "right" else int(170 * max(0, 1 - (W - x) / (W * 0.62)))
        d.line([(x, 0), (x, H)], fill=a)
    return Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), im, side)

def make(cfg, script, imgs, out, language="English"):
    d = os.path.dirname(out); text = (script.get("thumb_text") or script["title"]).replace("\n", " ").strip(" !.")
    if language != "Tamil": text = text.upper()
    layout = random.choice(["left", "left", "right"]); accent, tag = random.choice(ACCENTS)
    _base(imgs[0], layout).save(os.path.join(d, "thumb_base.jpg"), quality=93)
    font = cfg["fonts"].get(language, "Arial Black"); words = text.split(); per = 2 if language == "Tamil" else 2
    lines = [" ".join(words[i:i + per]) for i in range(0, len(words), per)][:4] or [text]
    size = {1: 190, 2: 170, 3: 140, 4: 118}[len(lines)] if language != "Tamil" else {1: 170, 2: 150, 3: 125, 4: 105}[len(lines)]
    al = 1 if layout == "left" else 3; mx = 60
    last = lines[-1].split(); lines[-1] = " ".join(last[:-1] + [r"{\c&H00" + _bgr(accent) + r"&}" + last[-1]]) if len(last) > 1 else r"{\c&H00" + _bgr(accent) + "&}" + lines[-1]
    body = r"\N".join(lines)
    bar_x = mx if layout == "left" else W - mx - 560
    tagtxt = (cfg.get("_category") or "").upper()[:18] if language != "Tamil" else ""
    ass = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\n"
           "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
           f"Style: T,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,12,6,{al},{mx},{mx},90,1\n"
           f"Style: G,{font},46,&H00000000,&H00000000,&H00000000,&H00000000,-1,0,0,0,100,100,2,0,1,0,0,7,0,0,0,1\n\n"
           "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
           f"Dialogue: 0,0:00:00.00,0:00:05.00,T,,0,0,0,,{body}\n"
           f"Dialogue: 1,0:00:00.00,0:00:05.00,G,,0,0,0,,{{\\pos({bar_x},{H - 62})\\p1\\1c&H00{_bgr(accent)}&}}m 0 0 l 560 0 540 22 -20 22{{\\p0}}\n")
    if tagtxt:
        ass += (f"Dialogue: 1,0:00:00.00,0:00:05.00,G,,0,0,0,,{{\\pos({mx if layout=='left' else W-mx-300},40)\\p1\\1c&H00{_bgr(tag)}&}}m 0 0 l 300 0 300 64 0 64{{\\p0}}\n"
                f"Dialogue: 2,0:00:00.00,0:00:05.00,G,,0,0,0,,{{\\an5\\pos({(mx if layout=='left' else W-mx-300)+150},72)\\fs40}}{tagtxt}\n")
    open(os.path.join(d, "thumb.ass"), "w", encoding="utf-8").write(ass)
    subprocess.run([FF, "-y", "-v", "error", "-i", "thumb_base.jpg", "-vf", "ass=thumb.ass", "-frames:v", "1", "-q:v", "2", os.path.basename(out)], cwd=d, check=True)
    return out
