"""Data-driven animated templates (scale / versus / quiz / countdown). No AI at render time: one small LLM call picks the DATA,
Pillow draws every frame and pipes raw frames to ffmpeg. On-screen labels are Latin text (Pillow has no Tamil shaping); Tamil narration + captions come from the normal pipeline.
Each template syncs its beats to the narration scene boundaries ("cues")."""
import json, math, os, random, subprocess, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from .util import FF, llm_json

W, H, FPS = 1080, 1920, 30
KINDS = {"scale": "scale_comparison", "versus": "versus", "quiz": "quiz_challenge", "countdown": "countdown"}   # template -> script format
PALETTES = [  # (bg top, bg bottom, accent, accent2, text)
    ((12, 16, 40), (30, 10, 60), (255, 196, 0), (0, 214, 255), (255, 255, 255)),
    ((8, 30, 38), (4, 60, 70), (255, 99, 71), (120, 255, 190), (255, 255, 255)),
    ((250, 244, 232), (255, 222, 190), (255, 106, 0), (30, 90, 255), (25, 25, 40)),
    ((20, 20, 24), (45, 45, 60), (0, 230, 118), (255, 64, 129), (255, 255, 255)),
    ((30, 8, 20), (80, 10, 40), (255, 214, 10), (255, 120, 190), (255, 255, 255)),
    ((235, 245, 255), (190, 220, 255), (255, 70, 90), (20, 70, 200), (15, 25, 50)),
]
_FONTS = {}

def font(size):
    size = max(8, int(size))
    if size not in _FONTS:
        for p in ("/System/Library/Fonts/Supplemental/Arial Black.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
            if os.path.exists(p): _FONTS[size] = ImageFont.truetype(p, size); break
        else: _FONTS[size] = ImageFont.load_default()
    return _FONTS[size]

def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def back(x):
    x = clamp(x); c = 1.70158; return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def mix(a, b, k): return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))

def gradient(top, bot):
    col = Image.new("RGB", (1, H)); px = col.load()
    for y in range(H): px[0, y] = mix(top, bot, y / (H - 1))
    return col.resize((W, H))

def text(d, xy, s, size, fill, anchor="mm", stroke=0, stroke_fill=(0, 0, 0)):
    d.text(xy, str(s), font=font(int(size)), fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=stroke_fill)

def wrap(s, size, maxw):
    f = font(size); lines, cur = [], ""
    for w in str(s).split():
        t = (cur + " " + w).strip()
        if f.getlength(t) <= maxw or not cur: cur = t
        else: lines.append(cur); cur = w
    return lines + ([cur] if cur else [])

def paragraph(d, cx, y, s, size, fill, maxw=900, gap=1.2, stroke=0):
    for ln in wrap(s, size, maxw): text(d, (cx, y), ln, size, fill, stroke=stroke); y += size * gap
    return y

def pill(d, cx, cy, s, size, bg, fg):
    w = font(size).getlength(str(s)) + size * 1.4; h = size * 1.7
    d.rounded_rectangle((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), radius=h / 2, fill=bg)
    text(d, (cx, cy), s, size, fg)

def _num(v):
    v = float(v)
    return f"{v:,.0f}" if v >= 100 else (f"{v:,.1f}".rstrip("0").rstrip(".") if v != int(v) else f"{int(v)}")

class Cues:
    """Scene-start times from the narration; falls back to even spacing."""
    def __init__(self, marks, total): self.total = total; self.m = [m for m in (marks or [])] or [total * i / 7 for i in range(7)]
    def at(self, i): return self.m[min(i, len(self.m) - 1)] if i >= 0 else self.m[len(self.m) + i]
    def prog(self, t, i, dur=0.7): return clamp((t - self.at(i)) / dur)

# ---------------------------------------------------------------- scale
def f_scale(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); items = data["items"][:3]; n = len(items); vals = [float(i["value"]) for i in items]
    cols = [pal[2], pal[3], mix(pal[2], pal[3], .5)]; ground = 1560; slot = W / n
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im)
        text(d, (W / 2, 280), "TRUE SCALE", 74, pal[2], stroke=0); text(d, (W / 2, 360), data.get("title", "").upper()[:34], 40, pal[4])
        gr = [ease(cues.prog(t, 1 + i, 1.4)) for i in range(n)]
        cur = [vals[i] * gr[i] for i in range(n)]; top = max(max(cur), min(vals) * 1.0)
        pxm = 980 / max(top, 1e-9)
        d.rectangle((0, ground, W, H), fill=mix(pal[0], (0, 0, 0), .45))
        small = min(vals)
        k = 2
        while small * k <= top * 1.02 and k <= 12:   # dashed multiples of the smallest
            y = ground - small * k * pxm
            if y > 440:
                for x in range(0, W, 36): d.line((x, y, x + 18, y), fill=mix(pal[4], pal[0], .55), width=3)
                text(d, (60, y - 22), f"{k}x", 34, mix(pal[4], pal[0], .35))
            k += 1 if top / small < 8 else 2
        for i, it in enumerate(items):
            h = cur[i] * pxm; cx = slot * i + slot / 2; bw = min(slot * 0.62, 260)
            if h > 2:
                d.rectangle((cx - bw / 2, ground - h, cx + bw / 2, ground), fill=cols[i])
                d.rectangle((cx - bw / 2, ground - h, cx - bw / 2 + bw * .22, ground), fill=mix(cols[i], (255, 255, 255), .25))
                for yy in range(int(ground - h + 28), ground - 20, 46):   # windows
                    for xx in (cx - bw * .12, cx + bw * .16): d.rectangle((xx, yy, xx + 16, yy + 20), fill=mix(cols[i], (0, 0, 0), .35))
            ty = max(ground - h - 40, 450)
            if gr[i] > .05: text(d, (cx, ty), f"{_num(cur[i])} {it.get('unit', '')}", 46, pal[4], stroke=4, stroke_fill=mix(pal[0], (0, 0, 0), .5))
            text(d, (cx, ground + 60), it["name"][:16].upper(), 36 if len(it["name"]) < 12 else 28, pal[4])
        if t > cues.at(-2) - 0.2:
            p = back((t - cues.at(-2) + 0.2) / 0.5)
            ratio = max(vals) / max(small, 1e-9); pill(d, W / 2, 1760, data.get("takeaway") or f"~{ratio:.1f}x bigger", int(54 * clamp(p, .01, 1.05)), pal[2], pal[0])
        return im
    return frame

# ---------------------------------------------------------------- versus
def f_versus(data, pal, total, cues):
    a, b = data["a"], data["b"]; days = int(data.get("days", 30)); unit = data.get("unit", "times")
    bg0 = Image.new("RGB", (W, H), (10, 10, 14)); ra, rb = float(a["rate_per_day"]), float(b["rate_per_day"])
    t0, t1 = cues.at(1), max(cues.at(-2), cues.at(1) + 4)
    def counts(day): return int(ra * day + 1e-9), int(rb * day + 1e-9)
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im); prog = clamp((t - t0) / (t1 - t0)); day = prog * days; dn = int(day)
        ca, cb = counts(day); win = ca >= cb
        for side, (lab, c, y0, other) in enumerate(((a["label"], ca, 0, cb), (b["label"], cb, H // 2, ca))):
            win_s = (c > other) and prog > .98; col = pal[2] if win_s else (255, 255, 255)
            cy = y0 + H // 4
            paragraph(d, W / 2, y0 + (270 if side == 0 else 160), lab.upper(), 62, pal[3] if side == 0 else (255, 255, 255), maxw=940)
            text(d, (W / 2, cy + 40), c, 300 if c < 100 else 230, col, stroke=0)
            text(d, (W / 2, cy + 230), unit.upper(), 44, (170, 170, 180))
            nxt = ((a if side == 0 else b)["rate_per_day"])
            last = int(float(nxt) * max(day - 1 / FPS * 6, 0));
            if int(float(nxt) * day) > last and 0 < prog < 1:   # "+1" pop
                text(d, (W / 2 + 250, cy - 120), "+1", 70, pal[2])
            bob = math.sin(t * 6 + side) * 8   # simple figure
            hx, hy = 150, y0 + H // 4 + bob
            d.ellipse((hx - 34, hy - 120, hx + 34, hy - 52), outline=(255, 255, 255), width=7)
            d.line((hx, hy - 52, hx, hy + 70), fill=(255, 255, 255), width=7)
            d.line((hx, hy - 20, hx - 55, hy + 30 + bob), fill=(255, 255, 255), width=7); d.line((hx, hy - 20, hx + 55, hy + 30 - bob), fill=(255, 255, 255), width=7)
            d.line((hx, hy + 70, hx - 40, hy + 160), fill=(255, 255, 255), width=7); d.line((hx, hy + 70, hx + 40, hy + 160), fill=(255, 255, 255), width=7)
        d.line((60, H // 2, W - 60, H // 2), fill=(70, 70, 80), width=4)
        end = t > cues.at(-2) and data.get("takeaway")
        pill(d, W / 2, H // 2, data["takeaway"][:40] if end else f"VS  -  DAY {max(1, min(days, dn + 1))}", 40, pal[2], (10, 10, 14))
        return im
    return frame

# ---------------------------------------------------------------- quiz
def f_quiz(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); opts = data["options"][:4]; ans = int(data["answer"]); letters = "ABCD"
    t_opts = cues.at(1); t_timer = cues.at(-3) if len(cues.m) > 4 else total * .55; t_rev = max(cues.at(-2), t_timer + 3)
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im)
        pill(d, W / 2, 280, "QUIZ TIME", 52, pal[2], pal[0])
        qp = ease(t / 0.6); y = paragraph(d, W / 2, 440 - (1 - qp) * 60, data["question"], 64, pal[4], maxw=920, gap=1.15)
        for i, o in enumerate(opts):
            p = back((t - t_opts - i * 0.35) / 0.5)
            if p <= 0: continue
            x0 = 80 + (1 - clamp(p, 0, 1)) * 900; yy = 800 + i * 185
            rev = t >= t_rev; good = i == ans
            fill = (30, 190, 90) if rev and good else (mix(pal[0], (255, 255, 255), .12) if not rev else mix(pal[0], (0, 0, 0), .25))
            d.rounded_rectangle((x0, yy, x0 + W - 160, yy + 150), radius=40, fill=fill, outline=pal[2] if not rev else (None if not good else (255, 255, 255)), width=4)
            d.ellipse((x0 + 24, yy + 25, x0 + 124, yy + 125), fill=pal[2]); text(d, (x0 + 74, yy + 76), letters[i], 56, pal[0])
            col = pal[4] if not (rev and not good) else mix(pal[4], pal[0], .6)
            s = o if len(o) <= 24 else o[:23] + "."; text(d, (x0 + 160, yy + 76), s, 46 if len(s) < 18 else 38, col, anchor="lm")
        if t_timer <= t < t_rev:
            secs = max(1, int(math.ceil(t_rev - t))); frac = (t_rev - t) / max(t_rev - t_timer, .1)
            cx, cy, r = W / 2, 1640, 90
            d.arc((cx - r, cy - r, cx + r, cy + r), -90, -90 + 360 * frac, fill=pal[2], width=18); text(d, (cx, cy), min(secs, 9), 90, pal[4])
        if t >= t_rev:
            p = back((t - t_rev) / 0.5); text(d, (W / 2, 1640), "ANSWER: " + letters[ans], int(70 * clamp(p, .01, 1.05)), (60, 230, 120), stroke=3, stroke_fill=(0, 0, 0))
            if data.get("fact"): paragraph(d, W / 2, 1745, data["fact"][:90], 38, pal[4], maxw=940, gap=1.15)
        return im
    return frame

# ---------------------------------------------------------------- countdown
def f_countdown(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); items = data["items"][:5]; n = len(items); mx = max(float(i["value"]) for i in items)
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im)
        text(d, (W / 2, 270), f"TOP {n}", 100, pal[2]); paragraph(d, W / 2, 350, data.get("title", "").upper()[:50], 40, pal[4], maxw=940, gap=1.1)
        for k, it in enumerate(items):   # items are listed #n ... #1
            rank = n - k; p = back((t - cues.at(1 + k)) / 0.55)
            if p <= 0: continue
            y = 430 + k * 240; x0 = 60 + (1 - clamp(p, 0, 1)) * 1000; last = k == n - 1
            d.rounded_rectangle((x0, y, x0 + W - 120, y + 215), radius=36, fill=mix(pal[0], (255, 255, 255), .14), outline=pal[2] if last else None, width=6)
            d.ellipse((x0 + 20, y + 40, x0 + 150, y + 170), fill=pal[2] if last else pal[3]); text(d, (x0 + 85, y + 107), f"#{rank}", 56, pal[0])
            text(d, (x0 + 180, y + 62), it["name"][:22].upper(), 44, pal[4], anchor="lm")
            bw = (W - 120 - 200 - 120) * ease((t - cues.at(1 + k) - .2) / 0.9) * float(it["value"]) / mx
            d.rounded_rectangle((x0 + 180, y + 110, x0 + 180 + max(bw, 6), y + 150), radius=18, fill=pal[2] if last else pal[3])
            text(d, (x0 + W - 150, y + 175), f"{_num(it['value'])} {it.get('unit', '')}".strip(), 38, pal[4], anchor="rm")
        return im
    return frame

BUILD = {"scale": f_scale, "versus": f_versus, "quiz": f_quiz, "countdown": f_countdown}

# ---------------------------------------------------------------- data planning (one small free-LLM call)
HINT = {
 "scale": '{"title":"Burj Khalifa vs Pyramids","items":[{"name":"Great Pyramid","value":139,"unit":"m"},{"name":"Burj Khalifa","value":828,"unit":"m"}],"takeaway":"almost 6x taller"} - 2 or 3 REAL things, values in ONE unit, ascending order, well-known measured figures only',
 "versus": '{"a":{"label":"Posting daily","rate_per_day":1},"b":{"label":"Posting weekly","rate_per_day":0.143},"days":30,"unit":"posts","takeaway":"23 more chances to go viral"} - two habits/choices; rate_per_day is how many per day',
 "quiz": '{"question":"Which planet has the longest day?","options":["Mars","Venus","Jupiter","Mercury"],"answer":1,"fact":"A day on Venus lasts longer than its year."} - exactly 4 short options (max 22 chars), a surprising but verifiable answer',
 "countdown": '{"title":"Tallest animals","items":[{"name":"Camel","value":2.1,"unit":"m"},{"name":"Giraffe","value":5.5,"unit":"m"}]} - exactly 5 items ordered from #5 (least impressive) to #1 (most), each with a real numeric value in one unit',
}

def plan(kind, topic):
    prompt = (f"Topic: {topic['topic']}. Build the on-screen DATA for an animated '{kind}' YouTube Short. Use ONLY well-known, verifiable figures (say 'about' via rounding; if unsure choose a different, safer example). "
              f"All text in English (Latin letters), short. Return JSON exactly shaped like this example: {HINT[kind]}")
    d = llm_json(prompt)
    d["title"] = d.get("title") or topic["topic"][:40]
    if kind == "scale": d["items"] = sorted(d["items"], key=lambda i: float(i["value"]))[:3]; assert len(d["items"]) >= 2 and all(float(i["value"]) > 0 for i in d["items"])
    if kind == "countdown": assert len(d["items"]) >= 4 and all(float(i["value"]) > 0 for i in d["items"])
    if kind == "quiz": assert len(d["options"]) == 4 and 0 <= int(d["answer"]) < 4
    if kind == "versus": assert float(d["a"]["rate_per_day"]) != float(d["b"]["rate_per_day"])
    return d

def render(kind, data, marks, total, outdir):
    """Draw frames -> bg.mp4 (+ tframe.jpg for the thumbnail). Returns the mp4 path."""
    pal = random.choice(PALETTES); cues = Cues(marks, total); fr = BUILD[kind](data, pal, total, cues)
    out = os.path.join(outdir, "bg.mp4"); n = int(math.ceil(total * FPS)) + 6
    p = subprocess.Popen([FF, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    keep = int(n * 0.92)
    for i in range(n):
        im = fr(i / FPS)
        if i == keep: im.save(os.path.join(outdir, "tframe.jpg"), quality=92)
        p.stdin.write(im.tobytes())
    p.stdin.close(); assert p.wait() == 0, "template encode failed"
    return out
