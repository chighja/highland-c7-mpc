#!/usr/bin/env python3
"""MelloChonk skin generator (MIT, BIG1990): a tape-replay keyboard front panel for the MPC's 1280x628 plugin screen.
Two pages: the Mellotron controls, and the effects rack. Draws the backgrounds, RGBA film strips and switch images, and writes
TUI.json / Q-Links.json (the MPC "Plugin Skins" folder).

    make_mellochonk_skin.py <params.json> <out dir>"""
import json, os, sys, shutil
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1280, 628
FD = "/usr/share/fonts/truetype/google-fonts/"
BOLD, MED, REG = FD + "Poppins-Bold.ttf", FD + "Poppins-Medium.ttf", FD + "Poppins-Regular.ttf"
SERIF = FD + "Lora-Variable.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
S = 4
NF = 48
WHITE = (255, 255, 255)
TEAL = (38, 128, 156)
INK = (58, 60, 64)
PINK = (226, 48, 100)


def font(path, px):
    return ImageFont.truetype(path, max(1, int(px)))


def tracked(d, xy, text, f, fill, tracking=0.0, anchor="m"):
    adv = [f.getlength(c) + tracking * f.size for c in text]
    total = sum(adv) - (tracking * f.size if text else 0)
    x, y = xy
    x0 = x - total / 2 if anchor == "m" else (x - total if anchor == "r" else x)
    for c, a in zip(text, adv):
        d.text((x0, y), c, font=f, fill=fill, anchor="lm")
        x0 += a


def rgba(w, h):
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def shadowed(im, off=(0, 4), blur=6, alpha=110):
    """Return a larger RGBA image: soft drop shadow of im's alpha, with im on top."""
    pad = blur * 3
    out = rgba(im.width + pad * 2, im.height + pad * 2)
    a = im.getchannel("A")
    sh = Image.new("L", out.size, 0)
    sh.paste(a, (pad + off[0], pad + off[1]))
    sh = sh.filter(ImageFilter.GaussianBlur(blur)).point(lambda v: v * alpha // 255)
    black = Image.new("RGBA", out.size, (0, 0, 0, 255)); black.putalpha(sh)
    out.alpha_composite(black)
    out.alpha_composite(im, (pad, pad))
    return out, pad


# ------------------------------------------------------------------------------------------------ backgrounds
def background():
    ys = np.linspace(0, 1, H)[:, None, None]
    stops = [(0.0, (70, 146, 172)), (0.14, (58, 158, 186)), (0.40, (40, 184, 210)), (0.7, (74, 196, 216)), (1.0, (126, 206, 220))]
    img = np.zeros((H, 1, 3))
    for (y0, c0), (y1, c1) in zip(stops[:-1], stops[1:]):
        m = (ys >= y0) & (ys <= y1)
        t = np.clip((ys - y0) / (y1 - y0), 0, 1)
        img = np.where(m, np.array(c0) * (1 - t) + np.array(c1) * t, img)
    img = np.repeat(img, W, axis=1)
    xx, yy = np.meshgrid(np.arange(W), np.arange(H))
    g = np.exp(-(((xx - 700) / 340.0) ** 2 + ((yy - 330) / 200.0) ** 2))[:, :, None]
    img = img + (np.array([235, 250, 255]) - img) * g * 0.30
    v = 1 - 0.10 * (((xx - W / 2) / (W / 2)) ** 2)[:, :, None]
    img = img * v
    return Image.fromarray(np.clip(img, 0, 255).astype("uint8"), "RGB").convert("RGBA")


def dark_plate(w, h, r=12):
    im = rgba(w * S, h * S)
    d = ImageDraw.Draw(im)
    # vertical gradient fill
    g = np.linspace(0, 1, h * S)[:, None]
    col = np.array([92, 94, 98]) * (1 - g) + np.array([68, 70, 74]) * g
    fill = Image.fromarray(np.repeat(col[:, None, :], w * S, axis=1).astype("uint8"), "RGB").convert("RGBA")
    mask = Image.new("L", (w * S, h * S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * S - 1, h * S - 1), radius=r * S, fill=255)
    im.paste(fill, (0, 0), mask)
    d.rounded_rectangle((0, 0, w * S - 1, h * S - 1), radius=r * S, outline=(46, 48, 52, 255), width=2 * S)
    d.rounded_rectangle((3 * S, 3 * S, w * S - 4 * S, h * S - 4 * S), radius=(r - 2) * S, outline=(110, 112, 116, 120), width=S)
    im = im.resize((w, h), Image.LANCZOS)
    return shadowed(im, (0, 5), 7, 120)


def silver_plate(w, h, seed=3):
    rng = np.random.default_rng(seed)
    rows = rng.normal(size=(h, 1)) * 5.0
    streak = np.convolve(rng.normal(size=w + 60), np.ones(31) / 31, mode="same")[30:30 + w][None, :] * 14
    base = 202 + rows + streak + rng.normal(size=(h, w)) * 2.2
    yy = np.linspace(0, 1, h)[:, None]
    xx = np.linspace(0, 1, w)[None, :]
    base = base + 14 * np.exp(-(((xx - 0.45) / 0.5) ** 2 + ((yy - 0.3) / 0.7) ** 2)) - 22 * (xx - 0.5) ** 2 - 10 * yy
    arr = np.stack([base * 0.99, base, base * 0.985], axis=-1)
    fill = Image.fromarray(np.clip(arr, 0, 255).astype("uint8"), "RGB").convert("RGBA")
    mask = Image.new("L", (w * S, h * S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * S - 1, h * S - 1), radius=10 * S, fill=255)
    mask = mask.resize((w, h), Image.LANCZOS)
    im = rgba(w, h); im.paste(fill, (0, 0), mask)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=10, outline=(120, 120, 118, 255), width=2)
    d.rounded_rectangle((2, 2, w - 3, h - 3), radius=9, outline=(246, 246, 244, 150), width=1)
    for sx, sy in ((16, 16), (w - 17, 16), (16, h - 17), (w - 17, h - 17)):       # screws
        d.ellipse((sx - 5, sy - 5, sx + 5, sy + 5), fill=(170, 170, 168, 255), outline=(110, 110, 108, 255))
        d.line((sx - 3, sy + 2, sx + 3, sy - 2), fill=(96, 96, 94, 255), width=2)
    return shadowed(im, (0, 5), 8, 130)


def cream_panel(w, h, seed=7):
    rng = np.random.default_rng(seed)
    base = 238 + rng.normal(size=(h, w)) * 2.0
    blob = np.sin(np.linspace(0, 6, w))[None, :] * np.sin(np.linspace(0, 4, h))[:, None] * 3
    arr = np.stack([base + blob + 2, base + blob - 5, base + blob - 22], axis=-1)
    xx = np.linspace(-1, 1, w)[None, :, None]; yy = np.linspace(-1, 1, h)[:, None, None]
    arr = arr * (1 - 0.05 * (xx ** 2 + yy ** 2))
    fill = Image.fromarray(np.clip(arr, 0, 255).astype("uint8"), "RGB").convert("RGBA")
    mask = Image.new("L", (w * S, h * S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * S - 1, h * S - 1), radius=8 * S, fill=255)
    mask = mask.resize((w, h), Image.LANCZOS)
    im = rgba(w, h); im.paste(fill, (0, 0), mask)
    ImageDraw.Draw(im).rounded_rectangle((0, 0, w - 1, h - 1), radius=8, outline=(190, 180, 156, 255), width=1)
    return shadowed(im, (0, 4), 7, 100)


# ------------------------------------------------------------------------------------------------ control art
_base_cache = {}


def knob_base(size):
    if size in _base_cache:
        return _base_cache[size]
    n = size * S
    ys, xs = np.mgrid[0:n, 0:n]
    c = (n - 1) / 2
    R = n * 0.40
    dx, dy = xs - c, ys - c
    r = np.hypot(dx, dy) / R
    th = np.arctan2(dy, dx)
    conic = 0.5 + 0.5 * np.cos(2 * (th - 0.75))
    lum = 128 + 92 * conic + 9 * np.cos(54 * th) + 22 * (1 - np.clip(r, 0, 1))
    t = np.clip((r - 0.90) / 0.10, 0, 1)
    rim = 54 + 96 * (1 - t) + 36 * conic
    lum = np.where(r > 0.90, rim, lum)
    lum = np.where((r > 0.84) & (r <= 0.90), lum * 0.62, lum)
    lum = np.where(r > 0.985, 38, lum)
    arr = np.stack([lum * 0.985, lum, lum * 1.02], axis=-1)
    rgb = Image.fromarray(np.clip(arr, 0, 255).astype("uint8"), "RGB").convert("RGBA")
    alpha = Image.fromarray(((r <= 1.0) * 255).astype("uint8"), "L")
    rgb.putalpha(alpha)
    sh = Image.new("L", (n, n), 0)
    ImageDraw.Draw(sh).ellipse((c - R * 1.03, c - R * 1.03 + n * 0.045, c + R * 1.03, c + R * 1.03 + n * 0.045), fill=130)
    sh = sh.filter(ImageFilter.GaussianBlur(n * 0.03))
    base = rgba(n, n)
    blk = Image.new("RGBA", (n, n), (0, 0, 0, 255)); blk.putalpha(sh)
    base.alpha_composite(blk)
    base.alpha_composite(rgb)
    _base_cache[size] = base
    return base


def knob_frame(size, v):
    n = size * S
    im = knob_base(size).copy()
    d = ImageDraw.Draw(im)
    c = (n - 1) / 2
    R = n * 0.40
    ang = np.radians(135 + 270 * v)
    u = np.array([np.cos(ang), np.sin(ang)]); p = np.array([-u[1], u[0]])

    def bar(hw, a, b, col):
        pts = [c + u * a * R + p * hw * R, c + u * b * R + p * hw * R, c + u * b * R - p * hw * R, c + u * a * R - p * hw * R]
        d.polygon([tuple(q) for q in pts], fill=col)
    bar(0.215, -0.12, 0.97, (240, 240, 244, 255))
    bar(0.145, -0.10, 0.95, (14, 14, 16, 255))
    d.ellipse((c - R * 0.16, c - R * 0.16, c + R * 0.16, c + R * 0.16), fill=(14, 14, 16, 255))
    return im.resize((size, size), Image.LANCZOS)


def vfader_frame(w, h, v):
    n_w, n_h = w * S, h * S
    im = rgba(n_w, n_h)
    d = ImageDraw.Draw(im)
    cx = n_w / 2
    top, bot = 22 * S, n_h - 22 * S
    d.rounded_rectangle((cx - 6 * S, 4 * S, cx + 6 * S, n_h - 4 * S), radius=6 * S, fill=(14, 14, 16, 255), outline=(40, 42, 46, 255), width=S)
    for i in range(11):
        y = bot - (bot - top) * i / 10.0
        d.line((cx - 13 * S, y, cx - 9 * S, y), fill=(168, 170, 176, 255), width=S)
    y = bot - (bot - top) * v
    cw, ch = 24 * S, 34 * S
    hd = rgba(n_w, n_h)
    ImageDraw.Draw(hd).rounded_rectangle((cx - cw / 2, y - ch / 2 + 3 * S, cx + cw / 2, y + ch / 2 + 3 * S), radius=5 * S, fill=(0, 0, 0, 170))
    hd = hd.filter(ImageFilter.GaussianBlur(3 * S))
    im.alpha_composite(hd)
    d = ImageDraw.Draw(im)
    for k in range(int(ch)):
        t = k / ch
        col = int(246 - 52 * t)
        d.line((cx - cw / 2 + 3 * S, y - ch / 2 + k, cx + cw / 2 - 3 * S, y - ch / 2 + k), fill=(col, col, col + 2, 255))
    d.rounded_rectangle((cx - cw / 2, y - ch / 2, cx + cw / 2, y + ch / 2), radius=5 * S, outline=(120, 122, 128, 255), width=S)
    d.line((cx - cw / 2 + 4 * S, y, cx + cw / 2 - 4 * S, y), fill=(24, 24, 26, 255), width=2 * S)
    return im.resize((w, h), Image.LANCZOS)


def hslider_frame(w, h, v):
    n_w, n_h = w * S, h * S
    im = rgba(n_w, n_h)
    d = ImageDraw.Draw(im)
    cy = n_h / 2
    x0, x1 = 10 * S, n_w - 10 * S
    d.rounded_rectangle((x0, cy - 4 * S, x1, cy + 4 * S), radius=4 * S, fill=(255, 255, 255, 80))
    xv = x0 + (x1 - x0) * v
    d.rounded_rectangle((x0, cy - 4 * S, max(x0 + 8 * S, xv), cy + 4 * S), radius=4 * S, fill=(255, 255, 255, 215))
    hw, hh = 8 * S, 11 * S
    sh = rgba(n_w, n_h)
    ImageDraw.Draw(sh).rounded_rectangle((xv - hw, cy - hh + 2 * S, xv + hw, cy + hh + 2 * S), radius=4 * S, fill=(0, 0, 0, 120))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(2 * S)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((xv - hw, cy - hh, xv + hw, cy + hh), radius=4 * S, fill=(246, 248, 250, 255), outline=(150, 190, 204, 255), width=S)
    d.line((xv, cy - 5 * S, xv, cy + 5 * S), fill=(120, 150, 164, 255), width=S)
    return im.resize((w, h), Image.LANCZOS)


def power_img(size, on):
    n = size * S
    im = rgba(n, n)
    d = ImageDraw.Draw(im)
    c = n / 2
    col = (255, 255, 255, 255) if on else (255, 255, 255, 105)
    r = n * 0.30
    d.arc((c - r, c - r + n * 0.04, c + r, c + r + n * 0.04), 305, 235 + 360, fill=col, width=int(n * 0.09))
    d.line((c, n * 0.14, c, n * 0.50), fill=col, width=int(n * 0.10))
    if on:
        g = rgba(n, n)
        ImageDraw.Draw(g).ellipse((c - n * 0.42, c - n * 0.42, c + n * 0.42, c + n * 0.42), fill=(255, 255, 255, 40))
        im = Image.alpha_composite(g.filter(ImageFilter.GaussianBlur(n * 0.06)), im)
    return im.resize((size, size), Image.LANCZOS)


def lamp_img(size, on):
    n = size * S
    im = rgba(n, n)
    d = ImageDraw.Draw(im)
    c = n / 2
    sh = rgba(n, n)
    ImageDraw.Draw(sh).ellipse((c - n * 0.44, c - n * 0.40, c + n * 0.44, c + n * 0.48), fill=(0, 0, 0, 120))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(n * 0.025)))
    d = ImageDraw.Draw(im)
    for i in range(20):                      # metal bezel
        t = i / 19
        col = int(120 + 110 * (1 - t))
        rr = n * (0.44 - 0.1 * t)
        d.ellipse((c - rr, c - rr, c + rr, c + rr), fill=(col, col, col + 3, 255))
    d.ellipse((c - n * 0.35, c - n * 0.35, c + n * 0.35, c + n * 0.35), fill=(34, 34, 36, 255))
    rin = n * 0.31
    if on:
        gl = rgba(n, n)
        ImageDraw.Draw(gl).ellipse((c - n * 0.5, c - n * 0.5, c + n * 0.5, c + n * 0.5), fill=(255, 60, 50, 90))
        im = Image.alpha_composite(gl.filter(ImageFilter.GaussianBlur(n * 0.07)), im)
        d = ImageDraw.Draw(im)
    for i in range(18):
        t = i / 17
        if on:
            col = (int(255 - 70 * t), int(120 - 100 * t), int(100 - 80 * t), 255)
        else:
            col = (int(150 - 70 * t), int(40 - 20 * t), int(40 - 20 * t), 255)
        rr = rin * (1 - 0.8 * t)
        cx2, cy2 = c - rin * 0.18 * t, c - rin * 0.22 * t
        d.ellipse((cx2 - rr, cy2 - rr, cx2 + rr, cy2 + rr), fill=col)
    d.ellipse((c - rin * 0.52, c - rin * 0.62, c - rin * 0.12, c - rin * 0.30), fill=(255, 255, 255, 170 if on else 90))
    return im.resize((size, size), Image.LANCZOS)


def pills_frame(labels, layout, cell, sel, fs=12, light=True):
    cols, rows = layout
    cw, ch = cell
    w, h = cols * cw, rows * ch
    im = rgba(w * S, h * S)
    d = ImageDraw.Draw(im)
    f = font(MED, fs * S)
    zones = []
    for i, lab in enumerate(labels):
        cx0, cy0 = (i % cols) * cw, (i // cols) * ch
        zones.append((cx0, cy0, cw, ch))
        x0, y0, x1, y1 = (cx0 + 3) * S, (cy0 + 3) * S, (cx0 + cw - 3) * S, (cy0 + ch - 3) * S
        on = i == sel
        if light:
            fill, line, tx = ((52, 160, 190, 255), (30, 120, 150, 255), (255, 255, 255, 255)) if on else ((226, 220, 204, 255), (170, 160, 138, 255), (96, 92, 84, 255))
        else:
            fill, line, tx = ((255, 255, 255, 255), (200, 230, 240, 255), (30, 110, 140, 255)) if on else ((74, 76, 80, 255), (46, 48, 52, 255), (210, 212, 216, 255))
        d.rounded_rectangle((x0, y0, x1, y1), radius=7 * S, fill=fill, outline=line, width=int(1.5 * S))
        d.text(((x0 + x1) / 2, (y0 + y1) / 2), lab, font=f, fill=tx, anchor="mm")
    return im.resize((w, h), Image.LANCZOS), zones


LCD_TEXT = ["NEUTRAL", "RADIO", "PHONE", "TAPE"]


def lcd_frame(sel, w=190, h=56):
    im = rgba(w * S, h * S)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, w * S - 1, h * S - 1), radius=7 * S, fill=(8, 16, 24, 255), outline=(30, 40, 48, 255), width=2 * S)
    d.rounded_rectangle((3 * S, 3 * S, w * S - 4 * S, h * S - 4 * S), radius=5 * S, outline=(60, 74, 84, 255), width=S)
    txt = rgba(w * S, h * S)
    ImageDraw.Draw(txt).text((w * S / 2, h * S * 0.45), LCD_TEXT[sel], font=font(MONO, 24 * S), fill=(78, 214, 244, 255), anchor="mm")
    glow = txt.filter(ImageFilter.GaussianBlur(3 * S))
    im.alpha_composite(glow); im.alpha_composite(txt)
    d = ImageDraw.Draw(im)
    for k in range(4):
        x = w * S * (0.5 + (k - 1.5) * 0.09)
        d.ellipse((x - 3 * S, h * S * 0.84 - 3 * S, x + 3 * S, h * S * 0.84 + 3 * S), fill=(78, 214, 244, 255) if k == sel else (40, 70, 84, 255))
    zones = [(k * w // 4, 0, w // 4, h) for k in range(4)]
    return im.resize((w, h), Image.LANCZOS), zones


MODEL_NAMES = ["Choir", "Cello", "Flute", "Violins"]
MODEL_W, MODEL_H = 330, 128
KNOB_C = (262, 62)
LET_ANG = [158, 182, 206, 230]            # A..D, degrees (clockwise from +x, y down)


def model_frame(sel):
    n_w, n_h = MODEL_W * S, MODEL_H * S
    im = rgba(n_w, n_h)
    d = ImageDraw.Draw(im)
    d.text((8 * S, 40 * S), MODEL_NAMES[sel], font=font(SERIF, 42 * S), fill=(30, 30, 32, 255), anchor="lm")
    tracked(d, (8 * S, 92 * S), "MODEL  –  TAPE", font(MED, 12 * S), (128, 128, 126, 255), 0.18 * 1, "l") if False else None
    f = font(MED, 11 * S)
    x = 8 * S
    for chh in "MODEL  –  TAPE":
        d.text((x, 92 * S), chh, font=f, fill=(132, 132, 130, 255), anchor="lm"); x += f.getlength(chh) + 1.6 * S
    cx, cy = KNOB_C[0] * S, KNOB_C[1] * S
    zones = []
    lf = font(MED, 15 * S)
    for k, a in enumerate(LET_ANG):
        ar = np.radians(a)
        lx, ly = cx + np.cos(ar) * 66 * S, cy + np.sin(ar) * 66 * S
        d.text((lx, ly), "ABCD"[k], font=lf, fill=PINK + (255,) if k == sel else (60, 60, 62, 255), anchor="mm")
        zones.append((int(lx / S) - 20, int(ly / S) - 15, 40, 30))
    # the rotary: metal ring + black pointer body
    for i in range(16):
        t = i / 15
        col = int(96 + 120 * (1 - t))
        rr = 36 * S * (1 - 0.12 * t)
        d.ellipse((cx - rr, cy - rr + 2 * S, cx + rr, cy + rr + 2 * S), fill=(0, 0, 0, 40)) if i == 0 else None
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(col, col, col + 2, 255))
    ang = np.radians(LET_ANG[sel])
    u = np.array([np.cos(ang), np.sin(ang)]); p = np.array([-u[1], u[0]])
    c = np.array([cx, cy])
    body = [c + u * 38 * S + p * 6 * S, c + u * 22 * S + p * 17 * S, c - u * 24 * S + p * 17 * S, c - u * 34 * S + p * 7 * S,
            c - u * 34 * S - p * 7 * S, c - u * 24 * S - p * 17 * S, c + u * 22 * S - p * 17 * S, c + u * 38 * S - p * 6 * S]
    d.polygon([tuple(q) for q in body], fill=(18, 18, 20, 255), outline=(70, 70, 74, 255))
    hl = [c + u * 30 * S + p * 3 * S, c + u * 14 * S + p * 9 * S, c - u * 16 * S + p * 9 * S, c - u * 16 * S + p * 3 * S]
    d.polygon([tuple(q) for q in hl], fill=(46, 46, 50, 255))
    d.ellipse((cx - 6 * S, cy - 6 * S, cx + 6 * S, cy + 6 * S), fill=(84, 84, 88, 255))
    return im.resize((MODEL_W, MODEL_H), Image.LANCZOS), zones


# ------------------------------------------------------------------------------------------------ panel
class Tab:
    def __init__(self, name, page):
        self.name = name
        self.im = background()
        self.d = ImageDraw.Draw(self.im)
        self.ctl = []
        self.q = []
        self.header(page)

    def paste(self, im_pad, x, y):
        im, pad = im_pad
        self.im.alpha_composite(im, (x - pad, y - pad))
        self.d = ImageDraw.Draw(self.im)

    def label(self, x, y, text, color=WHITE, size=11, tracking=0.12, bold=False, anchor="m"):
        tracked(self.d, (x, y), text, font(BOLD if bold else MED, size), color, tracking, anchor)

    def header(self, page):
        d = self.d
        d.text((42, 40), "MelloChonk", font=font(BOLD, 33), fill=WHITE, anchor="lm")
        x0 = 306
        d.rounded_rectangle((x0, 24, x0 + 100, 56), radius=5, fill=WHITE)
        d.text((x0 + 50, 40), page, font=font(BOLD, 13), fill=TEAL, anchor="mm")
        self.label(452, 40, "POLY", WHITE, 11, 0.12, True)
        self.knob("Poly", 508, 40, 42, None)
        self.label(578, 40, "KEY OFF", WHITE, 11, 0.12, True)
        self.hslider("Key Off Level", 700, 40, 126, 26)
        self.power("Key Off", 786, 40)
        self.label(850, 40, "KEY ON", WHITE, 11, 0.12, True)
        self.hslider("Key On Level", 964, 40, 126, 26)
        self.power("Key On", 1050, 40)
        self.label(1096, 40, "LEVEL", WHITE, 11, 0.12, True)
        self.hslider("Level", 1190, 40, 100, 26)
        lg = Image.open(os.path.join(HERE, "big1990_logo.png")).convert("RGBA")
        a = np.array(lg); a[:, :, 0], a[:, :, 1], a[:, :, 2] = 255, 255, 255; a[:, :, 3] = (a[:, :, 3] * 0.55).astype("uint8")
        lg = Image.fromarray(a); lg = lg.resize((int(16 * lg.width / lg.height), 16), Image.LANCZOS)
        self.im.alpha_composite(lg, (W - 42 - lg.width, 604))

    # ---- controls
    def knob(self, param, x, y, size, label, color=WHITE, dy=12):
        self.ctl.append(dict(kind="strip", key="knob%d" % size, param=param, x=x - size // 2, y=y - size // 2, w=size, h=size, orient="Vertical",
                             frame=lambda v, s=size: knob_frame(s, v)))
        if label:
            for j, ln in enumerate(label.split("\n")):
                self.label(x, y + size // 2 + dy + j * 12, ln, color, 11 if "\n" not in label else 10, 0.10)

    def vfader(self, param, x, y, w, h):
        self.ctl.append(dict(kind="strip", key="vf%dx%d" % (w, h), param=param, x=x - w // 2, y=y - h // 2, w=w, h=h, orient="Vertical",
                             frame=lambda v: vfader_frame(w, h, v)))

    def hslider(self, param, x, y, w, h):
        self.ctl.append(dict(kind="strip", key="hs%dx%d" % (w, h), param=param, x=x - w // 2, y=y - h // 2, w=w, h=h, orient="Horizontal",
                             frame=lambda v: hslider_frame(w, h, v)))

    def power(self, param, x, y, size=30):
        self.ctl.append(dict(kind="toggle", key="pw%d" % size, param=param, x=x - size // 2, y=y - size // 2, w=size, h=size,
                             on=lambda: power_img(size, True), off=lambda: power_img(size, False)))

    def lamp(self, param, x, y, size=60):
        self.ctl.append(dict(kind="toggle", key="lamp%d" % size, param=param, x=x - size // 2, y=y - size // 2, w=size, h=size,
                             on=lambda: lamp_img(size, True), off=lambda: lamp_img(size, False)))

    def pills(self, param, x, y, layout, cell, labels, fs=12, light=True):
        w, h = layout[0] * cell[0], layout[1] * cell[1]
        frames = [pills_frame(labels, layout, cell, s, fs, light) for s in range(len(labels))]
        self.ctl.append(dict(kind="switch", key="pl%s" % param, param=param, x=x - w // 2, y=y - h // 2, w=w, h=h,
                             frames=[f[0] for f in frames], zones=frames[0][1]))

    def lcd(self, param, x, y):
        frames = [lcd_frame(s) for s in range(4)]
        self.ctl.append(dict(kind="switch", key="lcd", param=param, x=x - 95, y=y - 28, w=190, h=56, frames=[f[0] for f in frames], zones=frames[0][1]))

    def model(self, param, x, y):
        frames = [model_frame(s) for s in range(4)]
        self.ctl.append(dict(kind="switch", key="model", param=param, x=x, y=y, w=MODEL_W, h=MODEL_H, frames=[f[0] for f in frames], zones=[f[1] for f in frames][0]))


def tab_synth():
    t = Tab("MELLOTRON", "SYNTH")
    # silver tape plate
    t.paste(silver_plate(580, 480), 40, 110)
    t.lamp("Clean", 112, 205, 62)
    t.label(112, 252, "CLEAN", INK, 12, 0.12, True)
    t.label(146, 190, "OFF", (112, 112, 110), 9, 0.08)
    t.label(146, 222, "ON", (112, 112, 110), 9, 0.08)
    t.d.line((139, 196, 139, 216), fill=(112, 112, 110), width=1)
    t.model("Model", 190, 142)
    for i, (p, lb) in enumerate([("Formant", "FORMANT"), ("Age", "AGE"), ("Sample Start", "SAMPLE START"), ("Cutoff", "CUTOFF")]):
        t.knob(p, 106 + i * 136, 410, 100, lb, INK, 16)
    t.label(106, 340, "–  |  +", (96, 96, 94), 10, 0.1)
    # amp envelope
    t.paste(cream_panel(180, 480), 628, 110)
    t.label(718, 136, "AMP ENVELOPE", (122, 116, 100), 11, 0.14, True)
    t.knob("Attack", 718, 250, 100, "ATTACK", INK, 16)
    t.knob("Release", 718, 430, 100, "RELEASE", INK, 16)
    # vibrato
    t.paste(cream_panel(240, 480), 816, 110)
    t.label(936, 136, "VIBRATO", (122, 116, 100), 11, 0.14, True)
    for (x, y, p, lb) in [(878, 250, "Vel > Amp", "VEL > AMP"), (994, 250, "Vib Speed", "VIB SPEED"), (878, 430, "MW Vib", "MW > VIB"), (994, 430, "AT Vib", "AT > VIB")]:
        t.knob(p, x, y, 92, lb, INK, 15)
    # pitch & play
    t.paste(cream_panel(176, 480), 1064, 110)
    t.label(1152, 136, "PITCH  &  PLAY", (122, 116, 100), 11, 0.14, True)
    t.knob("Tune", 1152, 235, 88, "TUNE", INK, 15)
    t.knob("Bend Range", 1152, 372, 66, "BEND", INK, 13)
    t.label(1152, 462, "PLAYBACK", (122, 116, 100), 10, 0.14, True)
    t.pills("Loop", 1152, 505, (2, 1), (80, 36), ["LOOP", "ONE SHOT"], 10, True)
    t.q = ["Formant", "Age", "Sample Start", "Cutoff", "Attack", "Release", "Vel > Amp", "Vib Speed", "MW Vib", "AT Vib", "Clean", "Tune",
           "Key On Level", "Key Off Level", "Poly", "Level"]
    return t


def tab_dual():
    t = Tab("DUAL TAPE", "DUAL TAPE")
    names = ["CHOIR", "CELLO", "FLUTE", "VIOLINS"]
    for x0, title, mp, tp in ((40, "SOUND  A", "Model", "Transpose A"), (860, "SOUND  B", "Sound B", "Transpose B")):
        t.paste(silver_plate(380, 480, seed=5 if x0 == 40 else 9), x0, 110)
        cx = x0 + 190
        t.label(cx, 150, title, INK, 15, 0.16, True)
        t.pills(mp, cx, 255, (2, 2), (150, 60), names, 15, True)
        t.label(cx, 380, "TRANSPOSE", INK, 12, 0.16, True)
        t.pills(tp, cx, 440, (3, 1), (100, 48), ["-12", "0", "+12"], 16, True)
    t.paste(cream_panel(400, 480), 440, 110)
    t.label(640, 150, "BLEND", (122, 116, 100), 15, 0.16, True)
    t.knob("Blend", 640, 262, 150, None)
    t.label(560, 360, "A", INK, 15, 0.0, True)
    t.label(720, 360, "B", INK, 15, 0.0, True)
    t.d.line((470, 408, 810, 408), fill=(190, 180, 156), width=1)
    for x, p, lb in [(520, "Tape Speed", "TAPE SPEED"), (640, "Cutoff", "TONE"), (760, "Level", "VOLUME")]:
        t.knob(p, x, 475, 84, lb, INK, 14)
    t.q = ["Model", "Sound B", "Transpose A", "Transpose B", "Blend", "Tape Speed", "Cutoff", "Level", "Attack", "Release", "Age", "Formant",
           "Poly", "Key On Level", "Key Off Level", "Clean"]
    return t


def fx_panel(t, x0, x1, title, power=None):
    ov = rgba(x1 - x0, 480)
    ImageDraw.Draw(ov).rectangle((0, 0, x1 - x0, 480), fill=(255, 255, 255, 30))
    t.im.alpha_composite(ov, (x0, 110))
    t.d = ImageDraw.Draw(t.im)
    t.d.line((x0, 110, x0, 590), fill=(255, 255, 255, 70), width=1)
    t.d.line((x1, 110, x1, 590), fill=(255, 255, 255, 70), width=1)
    t.d.text((x0 + 18, 136), title, font=font(BOLD, 15), fill=WHITE, anchor="lm")
    if power:
        t.power(power, x1 - 30, 136, 28)


def tab_fx():
    t = Tab("EFFECTS", "EFFECTS")
    PY0, PY1 = 172, 574
    # FLAVOR
    fx_panel(t, 40, 290, "FLAVOR")
    t.paste(dark_plate(218, PY1 - PY0), 56, PY0)
    cx = 165
    t.lcd("Flavour", cx, 212)
    t.knob("Flavour Depth", cx - 52, 318, 64, "DEPTH")
    t.knob("Flavour Flutter", cx + 52, 318, 64, "FLUTTER")
    t.knob("Flavour Distortion", cx - 52, 452, 64, "DIST")
    t.knob("Flavour Noise", cx + 52, 452, 64, "NOISE")
    t.label(cx, 396, "VINYL", WHITE, 9, 0.14, True)
    t.d.line((cx - 40, 405, cx + 40, 405), fill=(255, 255, 255, 120), width=1)
    # COMPRESSOR
    fx_panel(t, 290, 510, "COMPRESSOR", "Comp On")
    t.paste(dark_plate(188, PY1 - PY0), 306, PY0)
    cx = 400
    t.knob("Comp Threshold", cx - 40, 248, 66, "THRESH")
    t.knob("Comp Ratio", cx + 42, 312, 62, "RATIO")
    t.knob("Comp Attack", cx - 40, 396, 66, "ATTACK")
    t.knob("Comp Gain", cx + 42, 466, 62, "MAKEUP")
    # EQ
    fx_panel(t, 510, 710, "EQ", "EQ On")
    t.paste(dark_plate(168, PY1 - PY0), 526, PY0)
    cx = 610
    for k, (p, lb) in enumerate([("EQ Low", "LO"), ("EQ Low Mid", "LO\nMID"), ("EQ High Mid", "HI\nMID"), ("EQ High", "HI")]):
        x = cx + (k - 1.5) * 38
        t.vfader(p, int(x), 350, 30, 300)
        for j, ln in enumerate(lb.split("\n")):
            t.label(int(x), 520 + 22 + j * 12 - (6 if "\n" in lb else 0) + 4, ln, WHITE, 10, 0.08)
    # DELAY
    fx_panel(t, 710, 1000, "DELAY", "Delay On")
    t.paste(dark_plate(258, PY1 - PY0), 726, PY0)
    cx = 855
    t.knob("Delay Time", cx - 58, 242, 62, "TIME")
    t.knob("Delay Feedback", cx + 58, 242, 62, "FDBK")
    t.knob("Delay LP Freq", cx - 84, 362, 54, "LP\nFREQ", dy=12)
    t.knob("Delay Bell Freq", cx, 362, 54, "BELL\nFREQ", dy=12)
    t.knob("Delay Bell Gain", cx + 84, 362, 54, "BELL\nGAIN", dy=12)
    t.label(cx, 322, "RESO", WHITE, 9, 0.14, True)
    t.knob("Delay L:R", cx - 58, 486, 62, "L/R RATIO")
    t.knob("Delay Mix", cx + 58, 486, 62, "MIX")
    # REVERB
    fx_panel(t, 1000, 1240, "SPRING REVERB", "Reverb On")
    t.paste(dark_plate(208, PY1 - PY0), 1016, PY0)
    cx = 1120
    t.knob("Reverb Pre-Delay", cx - 46, 244, 62, "PRE-DEL")
    t.knob("Reverb Time", cx + 46, 244, 62, "TIME")
    t.knob("Reverb Lo Cut", cx - 64, 380, 54, "LO CUT")
    t.knob("Reverb Diffusion", cx, 336, 54, "DIFF")
    t.knob("Reverb Width", cx + 64, 380, 54, "WIDTH")
    t.knob("Reverb Mix", cx, 482, 66, "MIX")
    t.q = ["Flavour Depth", "Flavour Flutter", "Flavour Distortion", "Flavour Noise", "Comp Threshold", "Comp Ratio", "Comp Attack", "Comp Gain",
           "EQ Low", "EQ Low Mid", "EQ High Mid", "EQ High", "Delay Time", "Delay Feedback", "Delay Mix", "Reverb Mix"]
    return t


# ------------------------------------------------------------------------------------------------ TUI / Q-Links
def bnd(x, y, w, h, focus="No", invalid="Show"):
    return {"version": 1, "acceptsHWFocus": focus, "showWhenDataModelInvalid": invalid, "whenVisible": "Always",
            "boundsType": "Absolute", "bounds": "%d %d %d %d" % (x, y, w, h)}


def comp(name, typ, data, b, remap=None, focus="No", invalid="Show"):
    return {"version": 2, "componentData": {"version": 1, "name": name, "type": typ, "data": data},
            "handle remapping": {"version": 1, "map": remap or []}, "bounds": bnd(*b, focus=focus, invalid=invalid)}


def definition(parts):
    clear = {"version": 1, "focussed": {"version": 1, "colour": "00000000", "image": ""}, "unfocussed": {"version": 1, "colour": "00000000", "image": ""}}
    return {"version": 2, "actions": [{"version": 1, "onAction": "Mouse Down", "handler": "Q-Link", "handleName": "Data", "additionalData": ""}],
            "backgroundData": clear, "ignoreMousePresses": False, "disableCoarseDataWheel": False, "componentsData": parts}


def button(name, on, off, bid, n, b):
    return comp(name, "Button", {"version": 2, "onImage": on, "offImage": off, "buttonId": bid, "numButtonsInGroup": n,
                                 "handleName": "Data", "gestureBehaviour": "Instant"}, b)


def strip(frames):
    w, h = frames[0].size
    out = rgba(w, h * len(frames))
    for i, f in enumerate(frames):
        out.paste(f, (0, i * h))
    return out


def build(params_json, out):
    P = json.load(open(params_json))["params"]
    idx = {p["name"]: p["index"] for p in P}
    info = {p["name"]: p for p in P}
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    rgba(4, 4).save(os.path.join(out, "clear.png"))
    saved = {}
    tabs = [tab_synth(), tab_dual(), tab_fx()]
    defs, tabjson = [], []
    for ti, t in enumerate(tabs):
        prev = t.im.copy()
        parts = []
        t.im.convert("RGB").save(os.path.join(out, "tab%d.png" % (ti + 1)), optimize=True)
        for ci, c in enumerate(t.ctl):
            p = c["param"]
            pi = idx[p]
            dname = "c%d_%d" % (ti, ci)
            kind = c["kind"]
            dv = info[p]["default"]
            if kind == "strip":
                nm = "%s.png" % c["key"]
                if nm not in saved:
                    strip([c["frame"](i / (NF - 1)) for i in range(NF)]).save(os.path.join(out, nm), optimize=True); saved[nm] = 1
                inner = [comp("strip", "Knob", {"version": 3, "knobType": "FilmStrip", "filmStrip": nm, "numFrames": NF, "invert": False,
                                                  "dragOrientation": c["orient"], "handleName": "Data"}, (0, 0, c["w"], c["h"]))]
                prev.alpha_composite(c["frame"](dv), (c["x"], c["y"]))
            elif kind == "toggle":
                on, off = "%s_on.png" % c["key"], "%s_off.png" % c["key"]
                if on not in saved:
                    c["on"]().save(os.path.join(out, on), optimize=True); c["off"]().save(os.path.join(out, off), optimize=True); saved[on] = 1
                inner = [button("toggle", on, off, 1, 1, (0, 0, c["w"], c["h"]))]
                prev.alpha_composite(c["on"]() if dv > 0.5 else c["off"](), (c["x"], c["y"]))
            else:
                n = len(c["frames"])
                nm = "%s_%d_%d.png" % (c["key"], ti, ci)
                strip(c["frames"]).save(os.path.join(out, nm), optimize=True)
                inner = [comp("pic", "Image", {"version": 2, "imageType": "FilmStrip", "colour": "0", "image": nm, "numFrames": n, "handleName": "Data"},
                              (0, 0, c["w"], c["h"]))]
                for i, z in enumerate(c["zones"]):
                    inner.append(button("z%d" % i, "clear.png", "clear.png", i, n, z))
                prev.alpha_composite(c["frames"][int(round(dv * (n - 1)))], (c["x"], c["y"]))
            defs.append({"key": dname, "value": definition(inner)})
            parts.append(comp(p, dname, {"version": 1, "handleName": "Data"}, (c["x"], c["y"], c["w"], c["h"]),
                              remap=[{"key": "Data", "value": "Parameter %d" % pi}], focus="Yes", invalid="Hide"))
        prev.convert("RGB").save(os.path.join(out, "..", "preview_tab%d.png" % (ti + 1)))
        bgd = {"version": 1, "focussed": {"version": 1, "colour": "ff080808", "image": "tab%d.png" % (ti + 1)},
               "unfocussed": {"version": 1, "colour": "ff080808", "image": "tab%d.png" % (ti + 1)}}
        tabjson.append({"version": 1, "tabName": t.name, "fnKeyIndex": ti, "fnKeySubIndex": 0,
                        "componentDefinition": {"version": 2, "actions": [], "backgroundData": bgd, "ignoreMousePresses": False,
                                                "disableCoarseDataWheel": False, "componentsData": parts}, "qlinkBoundsData": []})
    repl = []
    for p in P:
        if p["kind"] == "choice":
            repl.append({"key": "Parameter %d" % p["index"], "value": p["choices"]})
        elif p["kind"] == "bool":
            repl.append({"key": "Parameter %d" % p["index"], "value": ["Off", "On"]})
    tui = {"pageData": {"version": 1, "componentDefinitions": {"version": 2, "importFiles": [], "localComponentDefinitions": defs},
                        "replacementStrings": repl, "info": {"version": 1, "type": "CompleteDescription"}, "tabs": tabjson}}
    json.dump(tui, open(os.path.join(out, "TUI.json"), "w"), indent=1)
    qmap = []
    for ti, t in enumerate(tabs, 1):
        q = {"Q-Link %d" % (k + 1): (idx[t.q[k]] if k < len(t.q) else -1) for k in range(16)}
        qmap.append({"Tab": ti, "SubTab": 1, "Bank Direction": "RowTopDown", "Q-Links": q})
    pm = {"Q-Link %d" % (k + 1): k for k in range(16)}
    json.dump({"version": 4, "info": {"version": 1, "type": "CompleteDescription"},
               "Screen Mode Q-Links": {"version": 4, "map": qmap}, "Program Mode Q-Links": pm}, open(os.path.join(out, "Q-Links.json"), "w"), indent=1)
    print("skin:", len(os.listdir(out)), "files,", sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out)) // 1024, "KB")


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2])
