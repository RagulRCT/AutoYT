"""Data-driven animated templates (scale / versus / quiz / countdown). No AI at render time: one small LLM call picks the DATA,
Pillow draws every frame and pipes raw frames to ffmpeg. On-screen labels are Latin text (Pillow has no Tamil shaping); Tamil narration + captions come from the normal pipeline.
Each template syncs its beats to the narration scene boundaries ("cues")."""
import json, math, os, random, subprocess, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from .util import FF, llm_json

W, H, FPS = 1080, 1920, 30
KINDS = {"scale": "scale_comparison", "versus": "versus", "quiz": "quiz_challenge", "countdown": "countdown", "timeline": "timeline", "bignumber": "bignumber", "myth": "myth_vs_fact", "chain": "what_if", "donut": "breakdown", "pan": "story_path", "zoomdive": "scale_dive", "growth": "growth_story", "explode": "inside_look"}   # template -> script format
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
            ratio = max(vals) / max(small, 1e-9); pill(d, W / 2, 1640, data.get("takeaway") or f"~{ratio:.1f}x bigger", int(54 * clamp(p, .01, 1.05)), pal[2], pal[0])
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
            cx, cy, r = W / 2, 1570, 80
            d.arc((cx - r, cy - r, cx + r, cy + r), -90, -90 + 360 * frac, fill=pal[2], width=18); text(d, (cx, cy), min(secs, 9), 80, pal[4])
        if t >= t_rev:
            p = back((t - t_rev) / 0.5); text(d, (W / 2, 1560), "ANSWER: " + letters[ans], int(70 * clamp(p, .01, 1.05)), (60, 230, 120), stroke=3, stroke_fill=(0, 0, 0))
            if data.get("fact"): paragraph(d, W / 2, 1625, data["fact"][:80], 34, pal[4], maxw=940, gap=1.15)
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


# ---------------------------------------------------------------- timeline
def f_timeline(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); ev = data["events"][:5]; n = len(ev)
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im)
        paragraph(d, W / 2, 290, data.get("title", "TIMELINE").upper()[:50], 56, pal[2], maxw=940, gap=1.1)
        top, step = 520, min(250, 1250 // max(n, 1)); xl = 170
        reach = top + (n - 1) * step * clamp((t - cues.at(1)) / max(cues.at(n) - cues.at(1) + .5, .5))
        d.line((xl, top, xl, reach), fill=pal[3], width=10)
        for k, e in enumerate(ev):
            p = back((t - cues.at(1 + k)) / 0.5)
            if p <= 0: continue
            y = top + k * step; r = int(34 * clamp(p, .01, 1.1)); d.ellipse((xl - r, y - r, xl + r, y + r), fill=pal[2], outline=pal[0], width=6)
            text(d, (xl + 70, y - 38), str(e.get("when", ""))[:14].upper(), 50, pal[2], anchor="lm")
            paragraph_l(d, xl + 70, y + 8, str(e.get("what", ""))[:70], 38, pal[4], 760)
        return im
    return frame

def paragraph_l(d, x, y, s, size, fill, maxw):
    for ln in wrap(s, size, maxw)[:3]: text(d, (x, y), ln, size, fill, anchor="lm"); y += size * 1.2

# ---------------------------------------------------------------- big number counter
def f_bignumber(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); val = float(data["value"]); facts = data.get("facts", [])[:3]
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im)
        paragraph(d, W / 2, 330, data.get("label", "").upper()[:60], 52, pal[4], maxw=940, gap=1.15)
        pr = ease((t - 0.3) / max(cues.at(2) - 0.3, 1.5)); cur = val * pr
        s = f"{cur:,.0f}" if val >= 100 else _num(round(cur, 1))
        sz = min(260, int(980 / (0.62 * max(len(s), 3)))); jit = 1 + .04 * math.sin(t * 25) * (1 - pr)
        text(d, (W / 2, 800), s, sz * jit, pal[2], stroke=4, stroke_fill=mix(pal[0], (0, 0, 0), .5))
        if data.get("unit"): text(d, (W / 2, 800 + sz * .75), str(data["unit"]).upper()[:24], 46, pal[3])
        for k, f in enumerate(facts):
            p = back((t - cues.at(2 + k)) / 0.5)
            if p <= 0: continue
            y = 1120 + k * 165; x0 = 60 + (1 - clamp(p, 0, 1)) * 1000
            d.rounded_rectangle((x0, y, x0 + W - 120, y + 145), radius=32, fill=mix(pal[0], (255, 255, 255), .14))
            d.ellipse((x0 + 24, y + 50, x0 + 84, y + 110), fill=pal[2]); text(d, (x0 + 54, y + 80), k + 1, 36, pal[0])
            paragraph_l(d, x0 + 110, y + 62 if len(str(f)) > 40 else y + 80, str(f)[:80], 36, pal[4], 800)
        return im
    return frame

# ---------------------------------------------------------------- myth vs fact
def f_myth(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); red, green = (235, 60, 60), (40, 200, 100)
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im)
        pm = back(t / 0.5); d.rounded_rectangle((70, 300, W - 70, 880), radius=44, fill=mix(pal[0], (255, 255, 255), .12), outline=red, width=6)
        pill(d, W / 2, 300, "MYTH", int(54 * clamp(pm, .01, 1.05)), red, (255, 255, 255))
        paragraph(d, W / 2, 470, "\"" + str(data["myth"])[:110] + "\"", 52, pal[4], maxw=860, gap=1.2)
        sx = clamp((t - cues.at(2)) / 0.4)
        if sx > 0:
            d.line((100, 600, 100 + (W - 200) * ease(sx), 560), fill=red, width=14)
            if sx >= 1: text(d, (W / 2, 810), "WRONG", int(90 + 8 * math.sin(t * 8)), red, stroke=3, stroke_fill=(0, 0, 0))
        pf = back((t - cues.at(3)) / 0.55)
        if pf > 0:
            x0 = 70 + (1 - clamp(pf, 0, 1)) * 1000; d.rounded_rectangle((x0, 960, x0 + W - 140, 1500), radius=44, fill=mix(pal[0], (255, 255, 255), .12), outline=green, width=6)
            pill(d, x0 + (W - 140) / 2, 960, "FACT", 54, green, (255, 255, 255))
            paragraph(d, x0 + (W - 140) / 2, 1130, str(data["fact"])[:120], 50, pal[4], maxw=860, gap=1.2)
        if t > cues.at(4) and data.get("proof"): paragraph(d, W / 2, 1570, str(data["proof"])[:100], 40, pal[2], maxw=920, gap=1.2)
        return im
    return frame

# ---------------------------------------------------------------- what-if chain
def f_chain(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); steps = data["steps"][:5]; n = len(steps)
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im)
        pill(d, W / 2, 290, "WHAT IF", 52, pal[2], pal[0]); paragraph(d, W / 2, 400, str(data.get("start", ""))[:80].upper(), 46, pal[4], maxw=940, gap=1.15)
        gap = min(230, 1100 // n)
        for k, st in enumerate(steps):
            p = back((t - cues.at(1 + k)) / 0.5)
            if p <= 0: continue
            y = 560 + k * gap; last = k == n - 1; sc = clamp(p, 0, 1.0); hh = 150
            if k: d.polygon([(W / 2 - 30, y - 62), (W / 2 + 30, y - 62), (W / 2, y - 22)], fill=pal[3])
            w = (W - 140) * sc; d.rounded_rectangle((W / 2 - w / 2, y, W / 2 + w / 2, y + hh), radius=36, fill=pal[2] if last else mix(pal[0], (255, 255, 255), .16))
            if sc > .8: paragraph(d, W / 2, y + hh / 2 - (22 if len(str(st)) > 34 else 0), str(st)[:70], 42, pal[0] if last else pal[4], maxw=860, gap=1.15)
        return im
    return frame

# ---------------------------------------------------------------- donut (parts of a whole)
def f_donut(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); parts = data["parts"][:5]; tot = sum(float(x["value"]) for x in parts)
    cols = [pal[2], pal[3], (120, 220, 120), (230, 120, 220), (240, 240, 240)]
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im)
        paragraph(d, W / 2, 300, data.get("title", "").upper()[:50], 54, pal[4], maxw=940, gap=1.15)
        cx, cy, r = W / 2, 760, 340; sweep = 360 * ease((t - 0.5) / max(cues.at(2) - 0.5 + 2, 3)); a = -90.0
        for i, x in enumerate(parts):
            span = 360 * float(x["value"]) / tot; seg = max(0, min(span, sweep - (a + 90)))
            if seg > .5: d.pieslice((cx - r, cy - r, cx + r, cy + r), a, a + seg, fill=cols[i])
            a += span
        d.ellipse((cx - 180, cy - 180, cx + 180, cy + 180), fill=pal[0])
        big = max(parts, key=lambda x: float(x["value"])); text(d, (cx, cy - 20), f"{100 * float(big['value']) / tot:.0f}%", 110, pal[2]); text(d, (cx, cy + 70), str(big["name"])[:14].upper(), 34, pal[4])
        for i, x in enumerate(parts):
            p = back((t - cues.at(2 + i)) / 0.5)
            if p <= 0: continue
            y = 1160 + i * 95; x0 = 120 + (1 - clamp(p, 0, 1)) * 900
            d.rounded_rectangle((x0, y, x0 + 70, y + 70), radius=18, fill=cols[i])
            text(d, (x0 + 100, y + 35), str(x["name"])[:20].upper(), 44, pal[4], anchor="lm"); text(d, (W - 100 + (x0 - 120), y + 35), f"{100 * float(x['value']) / tot:.0f}%", 48, pal[2], anchor="rm")
        return im
    return frame


# ================================================================ complex templates
def _cam(t, cues, first, n, dur=0.9):
    """Float position 0..n-1 that glides node-to-node, each move starting at the narration cue of that node."""
    f = 0.0
    for k in range(1, n):
        f = f + ease((t - cues.at(first + k)) / dur) if t > cues.at(first + k) else f
    return min(f, n - 1)

# ---------------------------------------------------------------- hinged card flow: camera pans along a path, cards swing in on a hinge
def f_pan(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); nodes = data["nodes"][:5]; n = len(nodes); SP = 720
    pts = [(430 if k % 2 == 0 else 650, 300 + k * SP) for k in range(n)]
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im); f = _cam(t, cues, 1, n); cam = 300 + f * SP - 900
        for gy in range(0, 4000, 160):   # parallax grid
            y = gy - cam * 0.55
            if -4 < y < H: d.line((0, y, W, y), fill=mix(pal[0], (255, 255, 255), .06), width=2)
        for k in range(n - 1):   # path: draws itself towards the next node
            seg = clamp(_cam(t, cues, 1, n) - k + 0.35) if t > cues.at(1 + k) - 0.4 else 0
            (x0, y0), (x1, y1) = pts[k], pts[k + 1]; steps = 24
            for i in range(int(steps * seg)):
                a, b = i / steps, (i + 1) / steps; ya = y0 + (y1 - y0) * a - cam; yb = y0 + (y1 - y0) * b - cam
                xa = x0 + (x1 - x0) * ease(a); xb = x0 + (x1 - x0) * ease(b); d.line((xa, ya, xb, yb), fill=pal[3], width=12)
        for k, nd in enumerate(nodes):
            p = back((t - cues.at(k) + 0.1) / 0.7) if k else back(t / 0.7)
            if p <= 0: continue
            x, y = pts[k]; y -= cam
            if y < -300 or y > H + 300: continue
            lay = Image.new("RGBA", (W, 520), (0, 0, 0, 0)); ld = ImageDraw.Draw(lay); cw, ch = 760, 330; x0 = int(x - cw / 2)
            ld.rounded_rectangle((x0, 0, x0 + cw, ch), radius=36, fill=mix(pal[0], (255, 255, 255), .2) + (255,), outline=pal[2], width=6)
            ld.ellipse((x0 - 30, -30, x0 + 50, 50), fill=pal[2]); text(ld, (x0 + 10, 10), k + 1, 44, pal[0])
            text(ld, (x0 + 380, 80), str(nd.get("head", ""))[:20].upper(), 54, pal[2])
            yy = 150
            for ln in wrap(str(nd.get("body", ""))[:90], 38, 680)[:3]: text(ld, (x0 + 380, yy), ln, 38, pal[4]); yy += 50
            ang = (1 - clamp(p, 0, 1)) * 55   # hinge swing from the top-left corner
            lay = lay.rotate(ang, center=(x0, 0), resample=Image.BILINEAR)
            im.paste(lay, (0, int(y - 60)), lay)
        return im
    return frame

# ---------------------------------------------------------------- zoom dive: powers-of-ten, camera keeps zooming out/in to the next scale
def f_zoomdive(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); lv = data["levels"][:5]; n = len(lv); cols = [pal[2], pal[3], mix(pal[2], pal[3], .5), (120, 220, 120), (230, 120, 220)]
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im); f = _cam(t, cues, 1, n, 1.2); cx, cy = W / 2, 900
        for k in reversed(range(n)):   # biggest first so smaller scales stay visible on top
            r = 330 * 3.4 ** (k - f)
            if r < 14 or r > 2600: continue
            fade = clamp(min((r - 14) / 120, 1)); col = mix(pal[0], cols[k], .6 + .4 * fade)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=mix(pal[0], cols[k], .16 * fade), outline=col, width=10)
            if 120 < r < 900 or k == round(f):
                ly = cy - min(r, 700) - 10 if r < 700 else cy - 640
                if 150 < ly < 1650: text(d, (cx, ly), str(lv[k].get("name", ""))[:20].upper(), 54, pal[4], stroke=3, stroke_fill=mix(pal[0], (0, 0, 0), .6))
        i = int(min(round(f), n - 1)); pill(d, W / 2, 1560, str(lv[i].get("size", ""))[:24], 56, pal[2], pal[0])
        pill(d, W / 2, 260, data.get("title", "SCALE DIVE")[:28].upper(), 40, pal[3], pal[0])
        return im
    return frame

# ---------------------------------------------------------------- growth line chart with glowing dot, live counter and milestone pop-ups
def f_growth(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); pts = data["points"][:8]; ys = [float(q["y"]) for q in pts]; mx = max(ys) * 1.08; n = len(pts)
    X0, X1, Y0, Y1 = 130, 970, 1480, 640; unit = str(data.get("unit", ""))[:14]
    t0, t1 = cues.at(1), max(cues.at(-2), cues.at(1) + 4)
    def xy(i, y): return X0 + (X1 - X0) * i / (n - 1), Y0 - (Y0 - Y1) * y / mx
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im); p = ease((t - t0) / (t1 - t0)); pos = p * (n - 1); i0 = int(min(pos, n - 2)); fr = pos - i0
        cur = ys[i0] + (ys[i0 + 1] - ys[i0]) * fr
        paragraph(d, W / 2, 290, data.get("title", "").upper()[:50], 46, pal[4], maxw=940, gap=1.1)
        for g in range(5): yy = Y0 - (Y0 - Y1) * g / 4; d.line((X0, yy, X1, yy), fill=mix(pal[0], (255, 255, 255), .12), width=2)
        line = [xy(i, ys[i]) for i in range(i0 + 1)] + [xy(pos, cur)]
        if len(line) > 1:
            d.polygon(line + [(line[-1][0], Y0), (line[0][0], Y0)], fill=mix(pal[0], pal[2], .25)); d.line(line, fill=pal[2], width=12, joint="curve")
        ex, ey = line[-1]
        for r, a in ((46, .15), (30, .3), (16, 1)): d.ellipse((ex - r, ey - r, ex + r, ey + r), fill=mix(pal[0], pal[4], a) if a < 1 else pal[4])
        text(d, (W / 2, 470), _num(cur) + (" " + unit if unit else ""), 120 if len(_num(cur)) < 8 else 90, pal[2], stroke=3, stroke_fill=mix(pal[0], (0, 0, 0), .5))
        text(d, (W / 2, 560), str(pts[int(min(round(pos), n - 1))].get("x", ""))[:12], 48, pal[3])
        if i0 + 1 < n and fr < .01 or pos >= n - 1.02:   # milestone label
            pass
        for i in range(n):
            if i <= pos + .02 and (i % max(1, n // 4) == 0 or i == n - 1):
                px, py = xy(i, ys[i]); text(d, (px, Y0 + 40), str(pts[i].get("x", ""))[:6], 30, mix(pal[4], pal[0], .3))
        if pos > n - 1.05:
            ratio = ys[-1] / max(ys[0], 1e-9); pill(d, W / 2, 1610, f"{ratio:,.0f}x GROWTH" if ratio >= 2 else "NEW HIGH", 48, pal[2], pal[0])
        return im
    return frame

# ---------------------------------------------------------------- exploded view: layers fly apart, callouts point at each one
def f_explode(data, pal, total, cues):
    bg0 = gradient(pal[0], pal[1]); ly = data["layers"][:5]; n = len(ly); cols = [pal[2], pal[3], mix(pal[2], pal[3], .5), (120, 220, 120), (230, 120, 220)]
    def frame(t):
        im = bg0.copy(); d = ImageDraw.Draw(im)
        pill(d, W / 2, 260, data.get("title", "INSIDE")[:26].upper(), 44, pal[2], pal[0])
        sp = 18 + 190 * back((t - cues.at(1)) / 0.9) if t > cues.at(1) else 18; sp = max(sp, 18); base = 1500 - (n * sp) * 0.2
        wob = math.sin(t * 2) * 6
        for k in range(n):
            y = base - k * sp - 180 + wob * (k + 1) / n; cx = 350; h = 70; w = 290
            pts4 = [(cx - w, y), (cx + w * .6, y - 60), (cx + w, y + 20), (cx - w * .6, y + 80)]
            d.polygon(pts4, fill=mix(pal[0], cols[k], .75), outline=mix(cols[k], (255, 255, 255), .5))
            d.polygon([(cx - w * .6, y + 80), (cx + w, y + 20), (cx + w, y + 20 + h * .4), (cx - w * .6, y + 80 + h * .4)], fill=mix(pal[0], cols[k], .45))
            p = back((t - cues.at(2 + k)) / 0.5)
            if p > 0:
                lx = 680; d.line((cx + w * .5, y + 10, lx - 20, y + 10), fill=cols[k], width=4); d.ellipse((cx + w * .5 - 9, y + 1, cx + w * .5 + 9, y + 19), fill=cols[k])
                text(d, (lx, y - 12), str(ly[k].get("name", ""))[:16].upper(), 36, cols[k], anchor="lm"); text(d, (lx, y + 28), str(ly[k].get("note", ""))[:26], 28, pal[4], anchor="lm")
        return im
    return frame

BUILD = {"scale": f_scale, "versus": f_versus, "quiz": f_quiz, "countdown": f_countdown, "timeline": f_timeline, "bignumber": f_bignumber, "myth": f_myth, "chain": f_chain, "donut": f_donut, "pan": f_pan, "zoomdive": f_zoomdive, "growth": f_growth, "explode": f_explode}

# ---------------------------------------------------------------- data planning (one small free-LLM call)
HINT = {
 "scale": '{"title":"Burj Khalifa vs Pyramids","items":[{"name":"Great Pyramid","value":139,"unit":"m"},{"name":"Burj Khalifa","value":828,"unit":"m"}],"takeaway":"almost 6x taller"} - 2 or 3 REAL things, values in ONE unit, ascending order, well-known measured figures only',
 "versus": '{"a":{"label":"Posting daily","rate_per_day":1},"b":{"label":"Posting weekly","rate_per_day":0.143},"days":30,"unit":"posts","takeaway":"23 more chances to go viral"} - two habits/choices; rate_per_day is how many per day',
 "quiz": '{"question":"Which planet has the longest day?","options":["Mars","Venus","Jupiter","Mercury"],"answer":1,"fact":"A day on Venus lasts longer than its year."} - exactly 4 short options (max 22 chars), a surprising but verifiable answer',
 "countdown": '{"title":"Tallest animals","items":[{"name":"Camel","value":2.1,"unit":"m"},{"name":"Giraffe","value":5.5,"unit":"m"}]} - exactly 5 items ordered from #5 (least impressive) to #1 (most), each with a real numeric value in one unit',
 "timeline": '{"title":"How the iPhone changed","events":[{"when":"2007","what":"First iPhone launches"},{"when":"2008","what":"App Store opens"}]} - exactly 4 or 5 REAL dated events in order, when = year or short date',
 "bignumber": '{"label":"Heartbeats in an average lifetime","value":2500000000,"unit":"beats","facts":["Heart pumps about 7,500 litres a day","Never rests, not even once"]} - one real headline number plus exactly 3 short supporting facts',
 "myth": '{"myth":"We only use 10% of our brains","fact":"Brain scans show we use virtually all of it","proof":"Even sleep lights up many regions"} - a widespread false belief, the true fact, one short proof line',
 "chain": '{"start":"the Moon vanished tonight","steps":["Tides nearly vanish","Earth wobbles on its axis","Seasons go wild","Nights get far darker"]} - exactly 4 or 5 short cause-and-effect steps, last = most dramatic, scientifically sound',
 "donut": '{"title":"What air is made of","parts":[{"name":"Nitrogen","value":78},{"name":"Oxygen","value":21},{"name":"Other","value":1}]} - 3 to 5 REAL shares of a whole, values as percent',
 "pan": '{"title":"Rise of Netflix","nodes":[{"head":"1997","body":"Founded as a DVD rental by mail"},{"head":"2007","body":"Starts streaming online"},{"head":"2013","body":"First original show House of Cards"},{"head":"2020","body":"Passes 200 million subscribers"}]} - exactly 4 or 5 REAL connected story steps, head = year/short label (max 14 chars), body max 70 chars',
 "zoomdive": '{"title":"Powers of ten","levels":[{"name":"Atom","size":"0.1 nanometres"},{"name":"Cell","size":"10 micrometres"},{"name":"Human","size":"1.7 metres"},{"name":"Earth","size":"12,742 km"}]} - exactly 4 or 5 REAL things ordered small to large, each with its true size text',
 "growth": '{"title":"Internet users worldwide","unit":"billion","points":[{"x":"2000","y":0.4},{"x":"2005","y":1.0},{"x":"2010","y":2.0},{"x":"2015","y":3.2},{"x":"2020","y":4.6}]} - 5 to 7 REAL well-known data points over time, y numeric in one unit, rounded',
 "explode": '{"title":"Inside a smartphone","layers":[{"name":"Screen","note":"shows the image"},{"name":"Battery","note":"stores power"},{"name":"Chip","note":"the brain"},{"name":"Case","note":"protects it"}]} - exactly 4 or 5 REAL layers/parts from top to bottom, short note max 24 chars',
}

def plan(kind, topic):
    prompt = (f"Topic: {topic['topic']}. Build the on-screen DATA for an animated '{kind}' YouTube Short. Use ONLY well-known, verifiable figures (say 'about' via rounding; if unsure choose a different, safer example). "
              f"All text in English (Latin letters), short. Return JSON exactly shaped like this example: {HINT[kind]}")
    d = llm_json(prompt)
    d["title"] = d.get("title") or topic["topic"][:40]
    if kind == "scale": d["items"] = sorted(d["items"], key=lambda i: float(i["value"]))[:3]; assert len(d["items"]) >= 2 and all(float(i["value"]) > 0 for i in d["items"])
    if kind == "countdown": assert len(d["items"]) >= 4 and all(float(i["value"]) > 0 for i in d["items"])
    if kind == "quiz": assert len(d["options"]) == 4 and 0 <= int(d["answer"]) < 4
    if kind == "timeline": assert len(d["events"]) >= 3
    if kind == "bignumber": float(d["value"]); assert d.get("facts")
    if kind == "myth": assert d["myth"] and d["fact"]
    if kind == "chain": assert len(d["steps"]) >= 3
    if kind == "donut": assert len(d["parts"]) >= 2 and sum(float(x["value"]) for x in d["parts"]) > 0
    if kind == "pan": assert len(d["nodes"]) >= 3
    if kind == "zoomdive": assert len(d["levels"]) >= 3
    if kind == "growth": assert len(d["points"]) >= 3 and all(float(q["y"]) >= 0 for q in d["points"]) and max(float(q["y"]) for q in d["points"]) > 0
    if kind == "explode": assert len(d["layers"]) >= 3
    if kind == "versus": assert float(d["a"]["rate_per_day"]) != float(d["b"]["rate_per_day"])
    return d

def render(kind, data, marks, total, outdir):
    """Draw frames -> bg.mp4 (+ tframe.jpg for the thumbnail). Returns the mp4 path."""
    pal = random.choice(PALETTES); cues = Cues(marks, total); fr = BUILD[kind](data, pal, total, cues)
    out = os.path.join(outdir, "bg.mp4"); n = int(math.ceil(total * FPS)) + 6
    p = subprocess.Popen([FF, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", out], stdin=subprocess.PIPE)
    keep = int(n * 0.92); drift = random.choice([0.0, 0.05, 0.07, -0.05])   # slow push-in / pull-out so no frame ever sits still
    for i in range(n):
        im = fr(i / FPS)
        ImageDraw.Draw(im).rectangle((0, 1676, int(W * i / n), 1684), fill=(255, 255, 255))   # retention progress bar
        if drift:
            z = 1 + drift * (i / n) if drift > 0 else 1.05 + drift * (i / n) * -1 * -1
            if drift < 0: z = 1.05 - 0.05 * (i / n)
            nw, nh = int(W * z), int(H * z); big = im.resize((nw, nh), Image.BILINEAR); x0, y0 = (nw - W) // 2, (nh - H) // 2; im = big.crop((x0, y0, x0 + W, y0 + H))
        if i == keep: im.save(os.path.join(outdir, "tframe.jpg"), quality=92)
        p.stdin.write(im.tobytes())
    p.stdin.close(); assert p.wait() == 0, "template encode failed"
    return out


# ---------------------------------------------------------------- subscribe call-to-action overlay (transparent clip, laid on the last seconds of EVERY video)
CTA_SEC = 2.6
def make_cta(outdir):
    h = 380; out = os.path.join(outdir, "cta.mov"); n = int(CTA_SEC * FPS)
    p = subprocess.Popen([FF, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{h}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "png", "-pix_fmt", "rgba", out], stdin=subprocess.PIPE)
    for i in range(n):
        t = i / FPS; im = Image.new("RGBA", (W, h), (0, 0, 0, 0)); d = ImageDraw.Draw(im); pr = back(t / 0.45); pressed = t > 1.1
        yy = 190 + (1 - clamp(pr, 0, 1)) * 260; bw, bh = 520, 130; sc = 0.94 if 1.1 < t < 1.25 else 1.0
        w2, h2 = bw * sc / 2, bh * sc / 2; cx = W / 2 - 40
        d.rounded_rectangle((cx - w2, yy - h2, cx + w2, yy + h2), radius=int(h2), fill=(70, 70, 76, 255) if pressed else (230, 30, 40, 255))
        text(d, (cx, yy), "SUBSCRIBED" if pressed else "SUBSCRIBE", 52, (255, 255, 255))
        bx, by = cx + w2 + 80, yy; sw = math.sin(t * 40) * 14 * clamp(1 - (t - 1.15) / 0.8) if t > 1.15 else 0
        d.polygon([(bx - 34, by + 28), (bx + 34, by + 28), (bx + 24 + sw, by - 18), (bx - 24 + sw, by - 18)], fill=(255, 200, 0, 255) if pressed else (255, 255, 255, 255))
        d.ellipse((bx - 40, by - 62, bx + 40, by + 12), fill=(255, 200, 0, 255) if pressed else (255, 255, 255, 255)); d.ellipse((bx - 10, by + 32, bx + 10, by + 52), fill=(255, 200, 0, 255) if pressed else (255, 255, 255, 255))
        if t > 1.1: text(d, (cx + 40, yy - 110 - (t - 1.1) * 70), "+1", 78, (255, 255, 255), stroke=5, stroke_fill=(0, 0, 0))
        k = clamp((t - 0.55) / 0.55) if t < 1.12 else 1.0; mx_, my_ = cx + 260 - 200 * ease(k), yy + 190 - 120 * ease(k)   # cursor glides onto the button
        if t < 1.7: d.polygon([(mx_, my_), (mx_ + 26, my_ + 70), (mx_ + 44, my_ + 50), (mx_ + 68, my_ + 52)], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255))
        if t > 1.9: text(d, (W / 2, 335), "NEW SHORT EVERY DAY", 40, (255, 255, 255), stroke=4, stroke_fill=(0, 0, 0))
        p.stdin.write(im.tobytes())
    p.stdin.close(); assert p.wait() == 0, "cta encode failed"
    return out
