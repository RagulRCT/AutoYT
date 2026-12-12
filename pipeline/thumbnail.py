"""Thumbnail: Pillow makes the darkened 16:9 base, ffmpeg+libass draws the text (libass shapes Tamil correctly, Pillow here has no raqm)."""
import os, subprocess, textwrap
from PIL import Image, ImageDraw, ImageEnhance
from .util import FF
W, H = 1280, 720

def make(cfg, script, imgs, out, language="English"):
    d = os.path.dirname(out); text = (script.get("thumb_text") or script["title"]).replace("\n", " ").strip()
    if language != "Tamil": text = text.upper()
    im = Image.open(imgs[0]).convert("RGB"); iw, ih = im.size
    ch = int(iw * H / W); top = int(ih * 0.25)
    im = im.crop((0, top, iw, min(ih, top + ch))).resize((W, H), Image.LANCZOS)
    im = ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1.3)).enhance(1.12)
    shade = Image.new("L", (W, H)); dr = ImageDraw.Draw(shade)
    for y in range(H): dr.line([(0, y), (W, y)], fill=int(200 * (y / H) ** 1.5))
    im = Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), im, shade); base = os.path.join(d, "thumb_base.jpg"); im.save(base, quality=92)
    font = cfg["fonts"].get(language, "Arial Black"); wrap = 10 if language == "Tamil" else 13
    lines = textwrap.wrap(text, wrap) or [text]; size = 150 if len(lines) <= 2 else 120
    NL = '\\N'
    ass = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\n"
           "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
           f"Style: T,{font},{size},&H0000D4FF,&H0000D4FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,10,4,2,50,50,50,1\n\n"
           "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
           f"Dialogue: 0,0:00:00.00,0:00:05.00,T,,0,0,0,,{NL.join(lines)}\n")
    open(os.path.join(d, "thumb.ass"), "w", encoding="utf-8").write(ass)
    subprocess.run([FF, "-y", "-v", "error", "-i", "thumb_base.jpg", "-vf", "ass=thumb.ass", "-frames:v", "1", "-q:v", "2", os.path.basename(out)], cwd=d, check=True)
    return out
