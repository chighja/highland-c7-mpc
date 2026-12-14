#!/usr/bin/env python3
"""Highland C7 skin generator (MIT, BIG1990): a tonewheel-organ front panel for the MPC's 1280x628 plugin screen.
Wood cheeks, louvered wood top, black control panel, drawbars with 8-1 scales, rocker switches, a Vibrato/Chorus dial.
Four pages: Drawbars, Tone, Rotary, Effects. Writes backgrounds, film strips, TUI.json and Q-Links.json.

    make_highlandc7_skin.py <params.json> <out dir>"""
import sys, os, inspect, math
sys.path.insert(0, "/home/claude/work/mello/skin")
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import make_mellochonk_skin as mc
from make_mellochonk_skin import font, tracked, rgba, shadowed, S, NF, W, H, BOLD, MED, REG, FD

HERE = os.path.dirname(os.path.abspath(__file__))
DJV = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
CREAM = (236, 226, 204)
DIM = (170, 164, 150)
ORANGE = (255, 150, 40)
WOOD_Y = 70           # louvred top height
CHEEK = 50


# ------------------------------------------------------------------ wood and panel
def wood_tex(w, h, vertical=True, seed=1, base=(150, 98, 52)):
    rng = np.random.default_rng(seed)
    L = h if vertical else w
    Wd = w if vertical else h
    xs = np.arange(Wd)[None, :]
    ys = np.arange(L)[:, None]
    n1 = rng.normal(size=(1, Wd)); n1 = np.convolve(n1[0], np.ones(3) / 3, "same")[None, :]
    n2 = rng.normal(size=(1, Wd)); n2 = np.convolve(n2[0], np.ones(9) / 9, "same")[None, :]
    warp = 6 * np.sin(ys / 83.0 + xs / 41.0) + 3 * np.sin(ys / 29.0 - xs / 17.0)
    g = np.sin((xs + warp) * 0.55 + 2.5 * n2) * 0.5 + 0.5
    g = 0.55 * g + 0.45 * np.clip(0.5 + 1.6 * n1, 0, 1)
    fine = rng.normal(size=(L, Wd)) * 0.05
    lum = 0.62 + 0.55 * g + fine
    arr = np.stack([base[0] * lum, base[1] * lum, base[2] * lum], -1)
    arr = np.clip(arr, 0, 255).astype("uint8")
    if not vertical:
        arr = arr.transpose(1, 0, 2)
    return Image.fromarray(arr, "RGB")


def panel_img():
    rng = np.random.default_rng(5)
    ys = np.linspace(0, 1, H)[:, None, None]
    base = 20 + 10 * (1 - ys)
    arr = np.repeat(base, W, 1) * np.ones((1, 1, 3))
    arr = arr + rng.normal(size=(H, W, 1)) * 2.0
    return Image.fromarray(np.clip(arr * np.array([1.0, 1.0, 1.05]), 0, 255).astype("uint8"), "RGB").convert("RGBA")


def louver(im):
    """louvered wood top: three bevelled slats."""
    wt = wood_tex(W, WOOD_Y, vertical=False, seed=11)
    wt = Image.fromarray(np.clip(np.array(wt).astype(float) * 0.92, 0, 255).astype("uint8"))
    im.paste(wt.convert("RGBA"), (0, 0))
    d = ImageDraw.Draw(im)
    for k in range(1, 3):
        y = k * WOOD_Y // 3
        d.line((0, y - 1, W, y - 1), fill=(30, 18, 8, 255), width=2)
        d.line((0, y + 1, W, y + 1), fill=(190, 140, 90, 120), width=1)
    d.line((0, WOOD_Y, W, WOOD_Y), fill=(10, 8, 6, 255), width=3)
    # soft vertical shadow under the top
    sh = Image.new("RGBA", (W, 14), (0, 0, 0, 0))
    a = np.zeros((14, W, 4), "uint8"); a[..., 3] = np.linspace(120, 0, 14)[:, None]
    im.alpha_composite(Image.fromarray(a, "RGBA"), (0, WOOD_Y + 1))


def cheeks(im):
    for x0, seed in ((0, 21), (W - CHEEK, 22)):
        t = wood_tex(CHEEK, H, True, seed).convert("RGBA")
        im.paste(t, (x0, 0))
    d = ImageDraw.Draw(im)
    d.line((CHEEK, WOOD_Y, CHEEK, H), fill=(8, 6, 4, 255), width=3)
    d.line((W - CHEEK - 1, WOOD_Y, W - CHEEK - 1, H), fill=(8, 6, 4, 255), width=3)
    for x in (CHEEK + 2, W - CHEEK - 3):
        d.line((x, WOOD_Y, x, H), fill=(60, 60, 64, 160), width=1)


def background(title_page):
    im = panel_img()
    cheeks(im)
    louver(im)
    d = ImageDraw.Draw(im)
    # engraved title on the louvres
    f = font(BOLD, 34)
    d.text((CHEEK + 28, 37), "HIGHLAND C7", font=f, fill=(46, 26, 10, 255), anchor="lm")
    d.text((CHEEK + 27, 36), "HIGHLAND C7", font=f, fill=(238, 214, 168, 255), anchor="lm")
    f2 = font(MED, 14)
    tracked(d, (W - CHEEK - 28, 37), title_page, f2, (238, 214, 168, 255), 0.25, "r")
    tracked(d, (W // 2 + 40, 37), "TONEWHEEL ORGAN", font(MED, 12), (210, 178, 130, 255), 0.45, "m")
    lg = Image.open(os.path.join(HERE, "big1990_logo.png")).convert("RGBA")
    a = np.array(lg); a[:, :, :3] = 235; a[:, :, 3] = (a[:, :, 3] * 0.5).astype("uint8")
    lg = Image.fromarray(a); lg = lg.resize((int(15 * lg.width / lg.height), 15), Image.LANCZOS)
    im.alpha_composite(lg, (W - CHEEK - 24 - lg.width, 598))
    return im


# ------------------------------------------------------------------ controls
_cache = {}


def knob_frame(size, v, led=False):
    n = size * S
    ys, xs = np.mgrid[0:n, 0:n]
    c = (n - 1) / 2
    R = n * 0.40
    dx, dy = xs - c, ys - c
    r = np.hypot(dx, dy) / R
    th = np.arctan2(dy, dx)
    key = ("kb", size)
    if key not in _cache:
        light = 0.5 + 0.5 * np.cos(th + 2.3)
        lum = 22 + 26 * light * (1 - np.clip(r, 0, 1)) + 10 * (1 - np.clip(r, 0, 1))
        lum = lum + np.where((r > 0.80) & (r < 0.90), 8 * np.cos(80 * th) , 0)   # knurl
        lum = np.where(r > 0.93, 50 + 70 * light, lum)                           # rim highlight
        lum = np.where(r > 0.985, 12, lum)
        arr = np.stack([lum, lum, lum * 1.04], -1)
        rgb = Image.fromarray(np.clip(arr, 0, 255).astype("uint8"), "RGB").convert("RGBA")
        rgb.putalpha(Image.fromarray(((r <= 1.0) * 255).astype("uint8"), "L"))
        base = rgba(n, n)
        sh = Image.new("L", (n, n), 0)
        ImageDraw.Draw(sh).ellipse((c - R * 1.05, c - R * 1.05 + n * 0.05, c + R * 1.05, c + R * 1.05 + n * 0.05), fill=170)
        sh = sh.filter(ImageFilter.GaussianBlur(n * 0.035))
        blk = Image.new("RGBA", (n, n), (0, 0, 0, 255)); blk.putalpha(sh)
        base.alpha_composite(blk); base.alpha_composite(rgb)
        _cache[key] = base
    im = _cache[key].copy()
    d = ImageDraw.Draw(im)
    ang = math.radians(135 + 270 * v)
    u = np.array([math.cos(ang), math.sin(ang)]); p = np.array([-u[1], u[0]])
    hw, a0, b0 = 0.07, 0.30, 0.90
    pts = [c + u * a0 * R + p * hw * R, c + u * b0 * R + p * hw * R, c + u * b0 * R - p * hw * R, c + u * a0 * R - p * hw * R]
    d.polygon([tuple(q) for q in pts], fill=(244, 244, 246, 255))
    return im.resize((size, size), Image.LANCZOS)


def led_img(size, on):
    n = size * S
    im = rgba(n, n); d = ImageDraw.Draw(im); c = n / 2
    d.ellipse((c - n * 0.46, c - n * 0.46, c + n * 0.46, c + n * 0.46), fill=(10, 10, 10, 255), outline=(90, 90, 94, 255), width=S)
    if on:
        gl = rgba(n, n)
        ImageDraw.Draw(gl).ellipse((c - n * 0.7, c - n * 0.7, c + n * 0.7, c + n * 0.7), fill=(255, 140, 30, 110))
        im = Image.alpha_composite(gl.filter(ImageFilter.GaussianBlur(n * 0.12)), im); d = ImageDraw.Draw(im)
    col = ((255, 190, 90) if on else (88, 48, 20))
    d.ellipse((c - n * 0.34, c - n * 0.34, c + n * 0.34, c + n * 0.34), fill=col + (255,))
    d.ellipse((c - n * 0.2, c - n * 0.26, c - n * 0.02, c - n * 0.1), fill=(255, 255, 255, 190 if on else 70))
    return im.resize((size, size), Image.LANCZOS)


def rocker_img(w, h, on):
    n_w, n_h = w * S, h * S
    im = rgba(n_w, n_h); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, n_w - 1, n_h - 1), radius=5 * S, fill=(8, 8, 8, 255))                 # bezel
    ix = 4 * S
    d.rounded_rectangle((ix, ix, n_w - ix - 1, n_h - ix - 1), radius=3 * S, fill=(120, 120, 124, 255))
    body = rgba(n_w, n_h); bd = ImageDraw.Draw(body)
    # two halves: the pressed half is dark and low, the raised half is bright
    mid = n_h // 2
    top_up = on
    for half in (0, 1):
        y0, y1 = (ix + S, mid) if half == 0 else (mid, n_h - ix - S)
        raised = (half == 0) == top_up
        steps = 20
        for i in range(steps):
            t = i / (steps - 1)
            yy0 = y0 + (y1 - y0) * i / steps; yy1 = y0 + (y1 - y0) * (i + 1) / steps
            if half == 0: sh = (0.78 + 0.22 * t) if raised else (0.50 + 0.20 * t)
            else: sh = (1.0 - 0.22 * t) if raised else (0.62 - 0.14 * t)
            v = int(238 * sh)
            bd.rectangle((ix + 2 * S, yy0, n_w - ix - 2 * S, yy1), fill=(v, v, int(v * 0.97), 255))
    im.alpha_composite(body)
    d = ImageDraw.Draw(im)
    d.line((ix + 2 * S, mid, n_w - ix - 2 * S, mid), fill=(30, 30, 30, 255), width=2 * S)
    return im.resize((w, h), Image.LANCZOS)


def fader_frame(w, h, v, cap):                # drawbar / slider: slot + cap
    n_w, n_h = w * S, h * S
    im = rgba(n_w, n_h); d = ImageDraw.Draw(im)
    cw, ch = (26, 40) if cap in ("brown", "white", "black") else (30, 22)
    cx = n_w / 2
    d.rounded_rectangle((cx - 3 * S, 2 * S, cx + 3 * S, n_h - 2 * S), radius=3 * S, fill=(4, 4, 4, 255), outline=(74, 74, 78, 255), width=S)
    top = ch / 2 + 1
    cy = (top + (1 - v) * (h - ch - 2)) * S
    sh = rgba(n_w, n_h)
    ImageDraw.Draw(sh).rounded_rectangle((cx - cw * S / 2 + 2 * S, cy - ch * S / 2 + 4 * S, cx + cw * S / 2 + 3 * S, cy + ch * S / 2 + 5 * S), radius=4 * S, fill=(0, 0, 0, 170))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(2.5 * S)))
    d = ImageDraw.Draw(im)
    col = {"brown": (104, 62, 34), "white": (240, 238, 230), "black": (28, 28, 30), "knobwhite": (240, 240, 244)}[cap]
    x0, y0, x1, y1 = cx - cw * S / 2, cy - ch * S / 2, cx + cw * S / 2, cy + ch * S / 2
    steps = 16
    for i in range(steps):
        t = i / (steps - 1)
        f = 1.12 - 0.34 * abs(t - 0.40) * 2
        c3 = tuple(int(max(0, min(255, k * f))) for k in col)
        d.rectangle((x0 + 3 * S * (0.6 if i in (0, steps - 1) else 0), y0 + (y1 - y0) * i / steps, x1 - 3 * S * (0.6 if i in (0, steps - 1) else 0), y0 + (y1 - y0) * (i + 1) / steps), fill=c3 + (255,))
    d.rounded_rectangle((x0, y0, x1, y1), radius=4 * S, outline=(0, 0, 0, 200), width=S)
    if cap in ("brown", "white", "black"):
        lc = (255, 255, 255, 150) if cap != "white" else (0, 0, 0, 90)
        d.line((x0 + 3 * S, cy, x1 - 3 * S, cy), fill=lc, width=S)             # grip line
    return im.resize((w, h), Image.LANCZOS)



DB_STEP, DB_CAPH, DB_W = 40, 28, 44
DB_H = 8 * DB_STEP + DB_CAPH


def drawbar_frame(t, cap, foot):
    """Pulled-out drawbar: t=0 is pushed in (cap at the panel edge), t=1 is pulled right out. The numbered rod appears above the cap."""
    n_w, n_h = DB_W * S, DB_H * S
    im = rgba(n_w, n_h); d = ImageDraw.Draw(im)
    cx = n_w / 2
    top = t * 8 * DB_STEP * S
    rw = 9 * S
    if top > 0.5:
        for k in range(1, 10):
            y1 = top - (k - 1) * DB_STEP * S
            y0 = top - k * DB_STEP * S
            if y1 <= 0: break
            d.rectangle((cx - rw, max(0, y0), cx + rw, y1), fill=(222, 224, 226, 255))
            d.line((cx - rw, y0, cx + rw, y0), fill=(20, 20, 22, 255), width=S) if y0 > 0 else None
            d.line((cx - rw, max(0, y0), cx - rw, y1), fill=(120, 122, 126, 255), width=S)
            d.line((cx + rw, max(0, y0), cx + rw, y1), fill=(60, 62, 66, 255), width=S)
            if k <= 8:
                d.text((cx, (y0 + y1) / 2), str(k), font=font(BOLD, 15 * S), fill=(24, 24, 26, 255), anchor="mm")
    cw, ch = 31 * S, DB_CAPH * S
    x0, x1, y0, y1 = cx - cw / 2, cx + cw / 2, top, top + ch
    sh = rgba(n_w, n_h)
    ImageDraw.Draw(sh).rounded_rectangle((x0 + 2 * S, y0 + 5 * S, x1 + 3 * S, y1 + 6 * S), radius=3 * S, fill=(0, 0, 0, 190))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3 * S)))
    d = ImageDraw.Draw(im)
    col, txt = {"brown": ((92, 50, 40), (240, 230, 220)), "white": ((232, 224, 200), (40, 30, 20)), "black": ((34, 32, 34), (235, 235, 235))}[cap]
    steps = 14
    for i in range(steps):
        f = 1.18 - 0.5 * (i / (steps - 1))
        c3 = tuple(int(max(0, min(255, k * f))) for k in col)
        d.rectangle((x0, y0 + (y1 - y0) * i / steps, x1, y0 + (y1 - y0) * (i + 1) / steps + 1), fill=c3 + (255,))
    d.rectangle((x0, y0, x1, y1), outline=(0, 0, 0, 220), width=S)
    d.line((x0 + S, y0 + S, x1 - S, y0 + S), fill=(255, 255, 255, 90), width=S)
    d.text((cx, (y0 + y1) / 2 + S), foot, font=font(DJV, 12 * S), fill=txt + (255,), anchor="mm")
    out = im.resize((DB_W, DB_H), Image.LANCZOS)
    # emerge from under the panel edge: darken the first few pixels
    a = np.array(out).astype(float); g = np.clip(np.arange(DB_H)[:, None] / 7.0, 0.35, 1.0)
    a[:, :, :3] *= g[:, :, None]
    return Image.fromarray(a.astype("uint8"), "RGBA")


DIAL_W, DIAL_H = 210, 176
DIAL_C = (105, 104)
DIAL_LAB = ["V1", "C1", "V2", "C2", "V3", "C3"]
DIAL_ANG = [-150, -120, -90, -60, -30, 0]      # degrees from "up" going clockwise -> mapped below


def dial_pos(i, r):
    a = math.radians(-125 + i * 50)             # sweep -125..125 deg from straight up
    return DIAL_C[0] + r * math.sin(a), DIAL_C[1] - r * math.cos(a)


def dial_frame(sel):
    n_w, n_h = DIAL_W * S, DIAL_H * S
    im = rgba(n_w, n_h); d = ImageDraw.Draw(im)
    cx, cy = DIAL_C[0] * S, (DIAL_C[1] + 6) * S
    for i, lab in enumerate(DIAL_LAB):
        x, y = dial_pos(i, 80)
        on = i == sel
        d.text((x * S, y * S), lab, font=font(BOLD, 15 * S), fill=(255, 255, 255, 255) if on else (170, 170, 166, 255), anchor="mm")
        x2, y2 = dial_pos(i, 62)
        d.ellipse((x2 * S - 2 * S, y2 * S - 2 * S, x2 * S + 2 * S, y2 * S + 2 * S), fill=(ORANGE + (255,)) if on else (90, 90, 90, 255))
    # knob
    R = 46 * S
    sh = rgba(n_w, n_h)
    ImageDraw.Draw(sh).ellipse((cx - R, cy - R + 5 * S, cx + R, cy + R + 5 * S), fill=(0, 0, 0, 200))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4 * S)))
    d = ImageDraw.Draw(im)
    for i in range(24):
        t = i / 23; rr = R * (1 - 0.35 * t); v = int(20 + 38 * (1 - t))
        d.ellipse((cx - rr - R * 0.05 * t, cy - rr - R * 0.06 * t, cx + rr - R * 0.05 * t, cy + rr - R * 0.06 * t), fill=(v, v, v + 3, 255))
    d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=(140, 140, 146, 255), width=2 * S)
    a = math.radians(-125 + sel * 50)
    ux, uy = math.sin(a), -math.cos(a)
    d.line((cx + ux * 10 * S, cy + uy * 10 * S, cx + ux * 41 * S, cy + uy * 41 * S), fill=(245, 245, 248, 255), width=int(4 * S))
    d.ellipse((cx - 5 * S, cy - 5 * S, cx + 5 * S, cy + 5 * S), fill=(12, 12, 12, 255))
    zones = []
    for i in range(6):
        x, y = dial_pos(i, 74)
        zones.append((int(x) - 20, int(y) - 18, 40, 36))
    return im.resize((DIAL_W, DIAL_H), Image.LANCZOS), zones


def speed_frame(sel, w=200, h=84):
    """Slow / Stop / Fast selector in a semicircular recess."""
    n_w, n_h = w * S, h * S
    im = rgba(n_w, n_h); d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, n_w - 1, n_h - 1), radius=10 * S, fill=(8, 8, 8, 255), outline=(70, 70, 74, 255), width=S)
    labs = ["SLOW", "STOP", "FAST"]
    for i, lab in enumerate(labs):
        x = (i + 0.5) * n_w / 3
        on = i == sel
        d.rounded_rectangle((i * n_w / 3 + 5 * S, 5 * S, (i + 1) * n_w / 3 - 5 * S, n_h - 5 * S), radius=7 * S,
                            fill=(238, 232, 218, 255) if on else (40, 40, 42, 255), outline=(0, 0, 0, 255), width=S)
        d.text((x, n_h / 2), lab, font=font(BOLD, 13 * S), fill=(30, 20, 10, 255) if on else (190, 188, 180, 255), anchor="mm")
    zones = [(i * w // 3, 0, w // 3, h) for i in range(3)]
    return im.resize((w, h), Image.LANCZOS), zones


def pill_frame(labels, layout, cell, sel, fs=12):
    cols, rows = layout; cw, ch = cell
    w, h = cols * cw, rows * ch
    im = rgba(w * S, h * S); d = ImageDraw.Draw(im); f = font(MED, fs * S); zones = []
    for i, lab in enumerate(labels):
        cx0, cy0 = (i % cols) * cw, (i // cols) * ch
        zones.append((cx0, cy0, cw, ch))
        on = i == sel
        d.rounded_rectangle(((cx0 + 3) * S, (cy0 + 3) * S, (cx0 + cw - 3) * S, (cy0 + ch - 3) * S), radius=6 * S,
                            fill=(238, 232, 218, 255) if on else (36, 36, 38, 255), outline=(96, 96, 100, 255) if not on else (255, 255, 255, 255), width=int(1.5 * S))
        d.text(((cx0 + cw / 2) * S, (cy0 + ch / 2) * S), lab, font=f, fill=(30, 20, 10, 255) if on else (205, 202, 192, 255), anchor="mm")
    return im.resize((w, h), Image.LANCZOS), zones


# ------------------------------------------------------------------ tab machinery
class Tab(mc.Tab):
    def __init__(self, name, page):
        self.name = name
        self.im = background(page)
        self.d = ImageDraw.Draw(self.im)
        self.ctl = []; self.q = []

    def txt(self, x, y, text, color=CREAM, size=11, tracking=0.12, bold=True, anchor="m", f=None):
        tracked(self.d, (x, y), text, font(f or (BOLD if bold else MED), size), color, tracking, anchor)

    def ticks(self, x, y, r, n=11):
        for i in range(n):
            a = math.radians(135 + 270 * i / (n - 1))
            self.d.line((x + math.cos(a) * r, y + math.sin(a) * r, x + math.cos(a) * (r + 5), y + math.sin(a) * (r + 5)), fill=(200, 196, 184), width=2 if i in (0, n - 1) else 1)

    def pknob(self, param, x, y, size, label, led=None, lo="0", hi="10"):
        self.ctl.append(dict(kind="strip", key="hk%d" % size, param=param, x=x - size // 2, y=y - size // 2, w=size, h=size, orient="Vertical",
                             frame=lambda v, s=size: knob_frame(s, v)))
        self.ticks(x, y, size * 0.5 + 2)
        self.txt(x, y + size // 2 + 20, label, CREAM, 11, 0.12)
        if led:
            self.led(led, x + size // 2 + 6, y - size // 2 + 2)

    def led(self, param, x, y, size=18):
        self.ctl.append(dict(kind="toggle", key="led%d" % size, param=param, x=x - size // 2, y=y - size // 2, w=size, h=size,
                             on=lambda: led_img(size, True), off=lambda: led_img(size, False)))

    def rocker(self, param, x, y, label, top, bot, w=40, h=68):
        self.ctl.append(dict(kind="toggle", key="rk%dx%d" % (w, h), param=param, x=x - w // 2, y=y - h // 2, w=w, h=h,
                             on=lambda: rocker_img(w, h, True), off=lambda: rocker_img(w, h, False)))
        self.txt(x, y - h // 2 - 22, label, CREAM, 11, 0.10)
        self.txt(x, y - h // 2 - 8, top, DIM, 10, 0.08, False)
        self.txt(x, y + h // 2 + 10, bot, DIM, 10, 0.08, False)

    def drawbar(self, param, x, y, cap, foot):
        # panel lip the rods emerge from
        self.d.rounded_rectangle((x - 24, y - 12, x + 24, y + 2), radius=3, fill=(8, 8, 8), outline=(70, 70, 74))
        self.ctl.append(dict(kind="strip", key="db_%s_%s" % (cap, DBP.index(param)), param=param, x=x - DB_W // 2, y=y, w=DB_W, h=DB_H, orient="Vertical",
                             invert=True, frame=lambda v, c=cap, f=foot: drawbar_frame(v, c, f)))

    def slider(self, param, x, y, label, w=34, h=260, cap="knobwhite"):
        self.ctl.append(dict(kind="strip", key="sl_%dx%d" % (w, h), param=param, x=x - w // 2, y=y, w=w, h=h, orient="Vertical",
                             frame=lambda v: fader_frame(w, h, v, "knobwhite")))
        for k in range(11):
            yy = y + 12 + (1 - k / 10) * (h - 24)
            self.d.line((x - 18, yy, x - 13, yy), fill=(200, 196, 184), width=1)
        for i, ln in enumerate(label.split("\n")):
            self.txt(x, y + h + 18 + i * 13, ln, CREAM, 11, 0.10)

    def dial(self, param, x, y):
        frames = [dial_frame(s) for s in range(6)]
        self.ctl.append(dict(kind="switch", key="vdial", param=param, x=x - DIAL_W // 2, y=y - DIAL_H // 2, w=DIAL_W, h=DIAL_H,
                             frames=[f[0] for f in frames], zones=frames[0][1]))

    def speed(self, param, x, y, w=200, h=84):
        frames = [speed_frame(s, w, h) for s in range(3)]
        self.ctl.append(dict(kind="switch", key="spd", param=param, x=x - w // 2, y=y - h // 2, w=w, h=h, frames=[f[0] for f in frames], zones=frames[0][1]))

    def pillsw(self, param, x, y, layout, cell, labels, fs=12):
        w, h = layout[0] * cell[0], layout[1] * cell[1]
        frames = [pill_frame(labels, layout, cell, s, fs) for s in range(len(labels))]
        self.ctl.append(dict(kind="switch", key="pl%s" % param.replace(" ", ""), param=param, x=x - w // 2, y=y - h // 2, w=w, h=h,
                             frames=[f[0] for f in frames], zones=frames[0][1]))

    def head(self, x0, x1, y, text):
        self.d.line((x0, y, x1, y), fill=(120, 116, 106), width=1)
        f = font(BOLD, 12); tw = tracked_w(text, f, 0.3)
        xm = (x0 + x1) / 2
        self.d.rectangle((xm - tw / 2 - 10, y - 8, xm + tw / 2 + 10, y + 8), fill=(18, 18, 20))
        self.txt(xm, y, text, CREAM, 12, 0.3)


def tracked_w(text, f, tr):
    return sum(f.getlength(c) + tr * f.size for c in text)


FOOT = ["16'", "5⅓'", "8'", "4'", "2⅔'", "2'", "1⅗'", "1⅓'", "1'"]
CAPS = ["brown", "brown", "white", "white", "black", "white", "black", "black", "white"]
DBP = ["16'", "5 1/3'", "8'", "4'", "2 2/3'", "2'", "1 3/5'", "1 1/3'", "1'"]


def tab_draw():
    t = Tab("DRAWBARS", "DRAWBARS")
    t.head(CHEEK + 24, 668, 100, "DRAWBARS")
    for i in range(9):
        t.drawbar(DBP[i], 110 + i * 66, 135, CAPS[i], FOOT[i])
    t.head(700, W - CHEEK - 24, 100, "VIBRATO · PERCUSSION")
    xs = [742 + i * 90 for i in range(5)]
    t.rocker("Vibrato", xs[0], 190, "VIBRATO", "ON", "OFF")
    t.rocker("Percussion", xs[1], 190, "PERC", "ON", "OFF")
    t.rocker("Perc Harm", xs[2], 190, "HARMONIC", "3RD", "2ND")
    t.rocker("Perc Decay", xs[3], 190, "DECAY", "SLOW", "FAST")
    t.rocker("Perc Level", xs[4], 190, "PERC VOL", "NORMAL", "SOFT")
    t.dial("Vib Type", 800, 372)
    t.txt(800, 478, "VIBRATO / CHORUS", CREAM, 11, 0.14)
    t.pknob("Vib Rate", 940, 380, 56, "RATE")
    t.pknob("Volume", 1060, 372, 76, "VOLUME")
    t.pknob("Key Click", 1160, 372, 56, "KEY CLICK")
    t.pknob("Amp Drive", 1000, 520, 56, "AMP DRIVE", led="Drive On")
    t.pknob("Tune", 1120, 520, 56, "TUNE")
    t.q = DBP + ["Volume", "Vib Type", "Vibrato", "Percussion", "Key Click", "Amp Drive", "Perc Decay"]
    return t


def tab_tone():
    t = Tab("TONE", "TONE")
    t.head(CHEEK + 24, 640, 100, "TONEWHEEL SET")
    t.pillsw("Wheel Set", 345, 190, (5, 2), (112, 50), ["Classic", "Clean", "Mellow", "Bright", "Dark", "Gritty", "Worn", "Fat", "Hollow", "Wide"], 13)
    t.pknob("Key Click", 150, 370, 70, "KEY CLICK")
    t.pknob("Leakage", 290, 370, 70, "LEAKAGE")
    t.pknob("Wheel Drift", 430, 370, 70, "WHEEL DRIFT")
    t.pknob("Tune", 570, 370, 70, "TUNE")
    t.head(690, W - CHEEK - 24, 100, "TONE · OUTPUT")
    t.pknob("Bass", 780, 230, 76, "BASS")
    t.pknob("Mid", 940, 230, 76, "MID")
    t.pknob("Treble", 1100, 230, 76, "TREBLE")
    t.pknob("Amp Drive", 780, 430, 76, "AMP DRIVE", led="Drive On")
    t.pknob("Volume", 940, 430, 76, "VOLUME")
    t.pknob("Vib Rate", 1100, 430, 76, "VIB RATE")
    t.rocker("Vibrato", 220, 540, "VIBRATO", "ON", "OFF")
    t.pknob("Voicing", 430, 530, 70, "VOICING")
    t.pknob("Clarity", 640, 530, 70, "CLARITY")
    t.q = ["Wheel Set", "Key Click", "Leakage", "Clarity", "Tune", "Bass", "Mid", "Treble", "Amp Drive", "Volume", "Vib Rate", "Vib Type", "Vibrato", "Percussion", "Voicing", "Perc Decay"]
    return t


def tab_rot():
    t = Tab("ROTARY", "ROTARY")
    t.head(CHEEK + 24, W - CHEEK - 24, 100, "ROTARY SPEAKER")
    t.rocker("Rotary", 160, 200, "ROTARY", "ON", "OFF")
    t.txt(160, 330, "SPEED", CREAM, 11, 0.14)
    t.speed("Rotary Speed", 160, 380, 186, 84)
    names = [("Slow Rate", "SLOW\nRATE"), ("Fast Rate", "FAST\nRATE"), ("Ramp", "RAMP\nTIME"), ("Horn Depth", "HORN\nDEPTH"), ("Drum Depth", "DRUM\nDEPTH"),
             ("Spread", "SPREAD"), ("Horn Balance", "HORN /\nDRUM"), ("Rotary Mix", "MIX")]
    for i, (p, lab) in enumerate(names):
        t.slider(p, 330 + i * 120, 150, lab, 34, 340)
    t.q = [n for n, _ in names] + ["Rotary", "Rotary Speed", "Volume", "Amp Drive", "Bass", "Treble", "Vib Rate", "Vibrato"]
    return t


def tab_fx():
    t = Tab("EFFECTS", "EFFECTS")
    t.head(CHEEK + 24, 620, 100, "DELAY")
    t.rocker("Delay On", 140, 230, "DELAY", "ON", "OFF")
    t.pknob("Delay Time", 270, 230, 80, "TIME")
    t.pknob("Delay Feedback", 410, 230, 80, "FEEDBACK")
    t.pknob("Delay Mix", 550, 230, 80, "MIX")
    t.head(660, W - CHEEK - 24, 100, "REVERB")
    t.rocker("Reverb On", 700, 230, "REVERB", "ON", "OFF")
    t.pillsw("Reverb Type", 960, 230, (4, 1), (96, 50), ["Room", "Hall", "Plate", "Shimmer"], 13)
    t.pknob("Reverb Size", 760, 430, 80, "SIZE")
    t.pknob("Reverb Decay", 920, 430, 80, "DECAY")
    t.pknob("Reverb Mix", 1080, 430, 80, "MIX")
    t.head(CHEEK + 24, 620, 330, "OUTPUT")
    t.pknob("Volume", 200, 470, 80, "VOLUME")
    t.pknob("Amp Drive", 380, 470, 80, "AMP DRIVE", led="Drive On")
    t.q = ["Delay On", "Delay Time", "Delay Feedback", "Delay Mix", "Reverb On", "Reverb Type", "Reverb Size", "Reverb Decay", "Reverb Mix", "Volume", "Amp Drive", "Rotary", "Rotary Speed", "Bass", "Treble", "Vibrato"]
    return t


# ------------------------------------------------------------------ build (re-uses the generic writer from the MelloChonk skin)
src = inspect.getsource(mc.build).replace('"invert": False', '"invert": c.get("invert", False)').replace("[tab_synth(), tab_dual(), tab_fx()]", "[tab_draw(), tab_tone(), tab_rot(), tab_fx()]")
ns = dict(vars(mc)); ns.update(tab_draw=tab_draw, tab_tone=tab_tone, tab_rot=tab_rot, tab_fx=tab_fx)
exec(src, ns)
build = ns["build"]

if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
