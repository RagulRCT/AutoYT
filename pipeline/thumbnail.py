"""Click-worthy thumbnail: punchy crop, boosted colour/contrast, vignette, big 2-tone text with a colour accent bar and a category tag.
Pillow builds the image; ffmpeg+libass draws the text (libass shapes Tamil correctly, Pillow here has no raqm). Layout/colour vary per video."""
import os, random, subprocess
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageChops
from .util import FF
W, H = 1080, 1920   # vertical 9:16 for Shorts
ACCENTS = [("00D4FF", "FFD400"), ("3D3DFF", "FFFFFF"), ("FF4D00", "FFE600"), ("00C853", "FFFFFF"), ("FF1744", "FFE600"), ("C77DFF", "FFFFFF")]  # (BGR accent for last word, tag colour) as RRGGBB below

def _bgr(rgb): return rgb[4:6] + rgb[2:4] + rgb[0:2]

def _base(src, layout):
    im = Image.open(src).convert("RGB"); iw, ih = im.size
    if iw / ih > W / H: cw = int(ih * W / H); x0 = (iw - cw) // 2; im = im.crop((x0, 0, x0 + cw, ih))
    else: chh = int(iw * H / W); y0 = random.choice([0.0, 0.1, 0.2]) * (ih - chh); im = im.crop((0, int(y0), iw, int(y0) + chh))
    z = 1.12; w, h = im.size; im = im.crop((int(w * (1 - 1 / z) / 2), int(h * (1 - 1 / z) / 2), int(w * (1 + 1 / z) / 2), int(h * (1 + 1 / z) / 2))).resize((W, H), Image.LANCZOS)
    im = ImageEnhance.Color(im).enhance(1.55); im = ImageEnhance.Contrast(im).enhance(1.25); im = ImageEnhance.Brightness(im).enhance(1.08)
    im = im.filter(ImageFilter.UnsharpMask(2, 120, 3))
    vig = Image.new("L", (W, H), 0); d = ImageDraw.Draw(vig); d.ellipse((-W * 0.3, -H * 0.2, W * 1.3, H * 1.2), fill=255); vig = vig.filter(ImageFilter.GaussianBlur(140))
    im = Image.composite(im, Image.new("RGB", (W, H), (0, 0, 0)), ImageChops.add(vig, Image.new("L", (W, H), 80)))
    side = Image.new("L", (W, H)); d = ImageDraw.Draw(side)   # darken the text half (top or bottom) so the words pop
    for y in range(H):
        a = int(185 * max(0, 1 - y / (H * 0.6))) if layout == "top" else int(185 * max(0, 1 - (H - y) / (H * 0.6)))
        d.line([(0, y), (W, y)], fill=a)
    return Image.composite(Image.new("RGB", (W, H), (0, 0, 0)), im, side)

def make(cfg, script, imgs, out, language="English"):
    d = os.path.dirname(out); text = (script.get("thumb_text") or script["title"]).replace("\n", " ").strip(" !.")
    tamil = language == "Tamil"
    if not tamil: text = text.upper()
    layout = random.choice(["top", "bottom", "bottom"]); accent, tag = random.choice(ACCENTS)
    if land: layout = random.choice(["top", "bottom"])
    _base(imgs[0], layout).save(os.path.join(d, "thumb_base.jpg"), quality=93)
    font = cfg["fonts"].get(language, "Arial Black"); words = text.split()[:5]
    lines = words or [text]
    longest = max(len(w) for w in lines)
    land = W > H
    size = ({1: 190, 2: 150, 3: 125, 4: 108, 5: 96} if land else {1: 260, 2: 220, 3: 190, 4: 165, 5: 145})[len(lines)]
    size = int(min(size, (1150 if land else 940) / ((0.95 if tamil else 0.74) * longest)))
    last = lines[-1]; lines[-1] = r"{\c&H00" + _bgr(accent) + r"&}" + last
    body = r"\N".join(lines)
    al, mv = ((8, 70) if layout == "top" else (2, 90)) if land else ((8, 300) if layout == "top" else (2, 400))
    bar_y = (30 if layout == "top" else H - 70) if land else (230 if layout == "top" else H - 370)
    tagtxt = (cfg.get("_category") or "").upper()[:18] if not tamil else ""
    tag_y = (H - 90 if layout == "top" else 24) if land else (H - 260 if layout == "top" else 90)
    ass = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {W}\nPlayResY: {H}\n\n[V4+ Styles]\n"
           "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding\n"
           f"Style: T,{font},{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,12,6,{al},50,50,{mv},1\n"
           f"Style: G,{font},46,&H00000000,&H00000000,&H00000000,&H00000000,-1,0,0,0,100,100,2,0,1,0,0,7,0,0,0,1\n\n"
           "[Events]\nFormat: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text\n"
           f"Dialogue: 0,0:00:00.00,0:00:05.00,T,,0,0,0,,{body}\n"
           f"Dialogue: 1,0:00:00.00,0:00:05.00,G,,0,0,0,,{{\\pos({(W-560)//2},{bar_y})\\p1\\1c&H00{_bgr(accent)}&}}m 0 0 l 560 0 540 22 -20 22{{\\p0}}\n")
    if tagtxt:
        ass += (f"Dialogue: 1,0:00:00.00,0:00:05.00,G,,0,0,0,,{{\\pos({(W-300)//2},{tag_y})\\p1\\1c&H00{_bgr(tag)}&}}m 0 0 l 300 0 300 64 0 64{{\\p0}}\n"
                f"Dialogue: 2,0:00:00.00,0:00:05.00,G,,0,0,0,,{{\\an5\\pos({W//2},{tag_y+32})\\fs40}}{tagtxt}\n")
    open(os.path.join(d, "thumb.ass"), "w", encoding="utf-8").write(ass)
    subprocess.run([FF, "-y", "-v", "error", "-i", "thumb_base.jpg", "-vf", "ass=thumb.ass", "-frames:v", "1", "-q:v", "2", os.path.basename(out)], cwd=d, check=True)
    return out
