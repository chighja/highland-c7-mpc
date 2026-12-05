import sys; sys.path.insert(0, "/home/claude/work/art3")
from lib import *
# Highland C7: a tonewheel-organ panel. Dark mahogany brushed panel, walnut end cheeks, cream legends, brass section
# rules, cream bakelite knobs with a dark pointer, drawbar-style slider caps numbered 0-8, amber lamps.
NAME = "HighlandC7"
STYLE = dict(background="ff172f21", accent="ffd6a854", text="fff2ead2", muted="ffb4a688")
NAME_RGB, VAL_RGB = (242, 234, 210), (180, 166, 136)
BRASS, CREAM, RUST, SAGE = (214, 168, 84), (232, 220, 186), (190, 86, 60), (126, 156, 112)
ROWCOL = [BRASS, CREAM, RUST, SAGE]
LED = (255, 150, 40)
IVORY_HI, IVORY_LO, DARK = (236, 224, 192), (160, 146, 114), (36, 22, 14)
def knob(bipolar=False):
    def static(n):
        c = n / 2; im = Image.new("RGBA", (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
        for k in range(11):
            a = math.radians(-135 + 270 * k / 10); r0, r1 = 58 * S, (64 if k in (0, 5, 10) else 62) * S
            d.line((c + r0 * math.sin(a), c - r0 * math.cos(a), c + r1 * math.sin(a), c - r1 * math.cos(a)), fill=(226, 214, 184, 255), width=int(1.4 * S))
        d.ellipse((c - 44 * S, c - 44 * S, c + 44 * S, c + 44 * S), fill=(30, 20, 14, 255), outline=(120, 92, 48, 255), width=int(1.4 * S))
        for k in range(48):
            a = math.radians(k * 7.5); r0, r1 = 40 * S, 43.4 * S
            d.line((c + r0 * math.sin(a), c - r0 * math.cos(a), c + r1 * math.sin(a), c - r1 * math.cos(a)), fill=(70, 50, 30, 255), width=int(1.1 * S))
        cap = Image.new("RGBA", (n, n), (0, 0, 0, 0)); cd = ImageDraw.Draw(cap)
        for i in range(36, 0, -1):
            t = 1 - i / 36; col = lerp(IVORY_LO, IVORY_HI, t)
            cd.ellipse((c - i * S, c - i * S - (36 - i) * 0.25 * S, c + i * S, c + i * S - (36 - i) * 0.25 * S), fill=tuple(int(q) for q in col) + (255,))
        cd.ellipse((c - 36 * S, c - 36 * S, c + 36 * S, c + 36 * S), outline=(110, 96, 70, 255), width=int(1.0 * S))
        im.alpha_composite(cap)
        sp = Image.new("RGBA", (n, n), (0, 0, 0, 0)); ImageDraw.Draw(sp).ellipse((c - 22 * S, c - 31 * S, c + 6 * S, c - 15 * S), fill=(255, 255, 255, 60))
        im.alpha_composite(sp.filter(ImageFilter.GaussianBlur(5 * S)))
        return im
    def dyn(im, n, v):
        c = n / 2; a = -135 + 270 * v; d = ImageDraw.Draw(im); R = 52 * S
        lo, hi = (min(0, a), max(0, a)) if bipolar else (-135, a)
        if hi - lo > 0.3: d.line(arc_pts(c, R, lo, hi, 80), fill=BRASS + (255,), width=int(3.2 * S), joint="curve")
        ar = math.radians(a); p0, p1 = 10 * S, 33 * S
        d.line((c + p0 * math.sin(ar), c - p0 * math.cos(ar), c + p1 * math.sin(ar), c - p1 * math.cos(ar)), fill=DARK + (255,), width=int(3.6 * S))
    return knob_frames(static, dyn)
def fader():
    """A drawbar: a numbered 0-8 scale beside a slot, with a cream pull-knob. The scale tops out at 8."""
    w, h = FADER_W, FADER_H; out = Image.new("RGBA", (w, h * FRAMES), (0, 0, 0, 0)); top, bot = 20, h - 20
    f = font(EXO, 10.5 * S)
    for fr in range(FRAMES):
        v = fr / (FRAMES - 1); cy = (bot - (bot - top) * v) * S
        im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0)); d = ImageDraw.Draw(im); cx = w * S / 2
        d.rounded_rectangle((cx - 3.5 * S, top * S, cx + 3.5 * S, bot * S), radius=2 * S, fill=(8, 5, 3, 255), outline=(120, 92, 48, 255), width=int(0.9 * S))
        d.rounded_rectangle((cx - 1.3 * S, cy, cx + 1.3 * S, bot * S), radius=1 * S, fill=BRASS + (255,))
        for i in range(9):
            yy = (bot - (bot - top) * i / 8) * S
            long = i in (0, 4, 8)
            d.line((cx + 12 * S, yy, cx + (21 if long else 18) * S, yy), fill=(226, 214, 184, 255), width=int(1.2 * S))
            d.text((cx + 32 * S, yy), str(i), font=f, fill=(196, 182, 150, 255), anchor="mm")
        cw, ch = 14 * S, 9 * S
        cap = Image.new("RGBA", im.size, (0, 0, 0, 0)); cdr = ImageDraw.Draw(cap)
        for yy in range(int(cy - ch), int(cy + ch)):
            t = (yy - (cy - ch)) / (2 * ch); col = lerp(IVORY_HI, IVORY_LO, t)
            cdr.line((cx - cw, yy, cx + cw, yy), fill=tuple(int(q) for q in col) + (255,))
        m = Image.new("L", im.size, 0); ImageDraw.Draw(m).rounded_rectangle((cx - cw, cy - ch, cx + cw, cy + ch), radius=4 * S, fill=255)
        cap.putalpha(Image.composite(cap.split()[3], Image.new("L", im.size, 0), m)); im.alpha_composite(cap); d = ImageDraw.Draw(im)
        d.rounded_rectangle((cx - cw, cy - ch, cx + cw, cy + ch), radius=4 * S, outline=(86, 64, 34, 255), width=int(1.1 * S))
        for k in (-1, 0, 1): d.line((cx - cw + 5 * S, cy + k * 3.2 * S, cx + cw - 5 * S, cy + k * 3.2 * S), fill=(120, 100, 66, 255), width=int(1.0 * S))
        out.alpha_composite(im.resize((w, h), Image.LANCZOS), (0, fr * h))
    return out
def button(state):
    w, h = BTN_W, BTN_H; on = state == "on"
    im = rrect_grad(60, 34, (112, 76, 40), (66, 42, 22), 5, outline=(170, 128, 66), ow=1.2, hl=34)
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0)); out.alpha_composite(im, ((w - 60) // 2, 11))
    d = ImageDraw.Draw(out); cx = w / 2; cy = 28
    if on:
        led = Image.new("RGBA", (24, 24), (0, 0, 0, 0)); ImageDraw.Draw(led).ellipse((6, 6, 18, 18), fill=LED + (255,))
        out.alpha_composite(led.filter(ImageFilter.GaussianBlur(4)), (int(cx) - 12, int(cy) - 12))
        d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=(255, 196, 96, 255), outline=(255, 230, 170, 255), width=1)
    else:
        d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=(70, 38, 14, 255), outline=(30, 16, 8, 255), width=1)
    return out
def seg(state, label):
    on = state == "on"
    im = rrect_grad(SEG_W, SEG_H, *(((176, 124, 52), (124, 84, 30)) if on else ((92, 62, 34), (62, 40, 22))), 5, outline=(BRASS if on else (150, 112, 62)), ow=1.3, hl=30 if on else 18)
    d = ImageDraw.Draw(im); f = font(EXO, 15); d.text((SEG_W / 2, SEG_H / 2 + 0.5), label, font=f, fill=(255, 240, 200) if on else (214, 196, 160), anchor="mm"); return im
def bg(titles, used, kinds):
    if titles[0] == "DRAWBARS": return bg_drawbars(titles)
    b = brushed(W, H, (23, 47, 33), var=2.6, seed=17)
    shade = Image.new("RGBA", (W, H)); sd = ImageDraw.Draw(shade)
    for yy in range(H): sd.line((0, yy, W, yy), fill=(0, 0, 0, int(50 * yy / H)))
    b.alpha_composite(shade)
    d = ImageDraw.Draw(b)
    for r in range(4):
        px, py, pw, ph = panel_rect(r)
        if not used[r]: continue
        card = Image.new("RGBA", (pw, ph - 6), (5, 16, 10, 140)); m = Image.new("L", card.size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, pw - 1, ph - 7), radius=7, fill=255)
        card.putalpha(Image.composite(card.split()[3], Image.new("L", card.size, 0), m)); b.alpha_composite(card, (px, py + 6)); d = ImageDraw.Draw(b)
        d.rounded_rectangle((px, py + 6, px + pw - 1, py + ph - 1), radius=7, outline=(150, 116, 64, 255), width=1)
        col = ROWCOL[r % 4]
        t = text_img(titles[r], EXO, 12, (242, 234, 210), 0.22); ty = py + 24
        d.rectangle((px + 14, ty - 5, px + 36, ty + 5), fill=col + (255,))
        paste(b, t, px + 44, ty - t.height // 2)
        d.line((px + 52 + t.width, ty, px + pw - 14, ty), fill=col + (255,), width=2)
    wl = wood(44, H, 5, (60, 34, 16), (150, 92, 46)); wr = wood(44, H, 23, (60, 34, 16), (150, 92, 46), flip=True)
    b.alpha_composite(wl, (0, 0)); b.alpha_composite(wr, (W - 44, 0))
    d = ImageDraw.Draw(b)
    d.line((44, 0, 44, H), fill=(8, 5, 3, 255), width=2); d.line((W - 45, 0, W - 45, H), fill=(8, 5, 3, 255), width=2)
    d.line((46, 0, 46, H), fill=(130, 100, 56, 255), width=1); d.line((W - 47, 0, W - 47, H), fill=(130, 100, 56, 255), width=1)
    small_logo(b, used, (238, 228, 200), 24, (20, 40, 28))
    side_badge(b, "HIGHLAND C7", EXO, (242, 234, 210), (150, 116, 64), (24, 15, 9), BRASS, 13, 0.3)
    return b

# ---------------------------------------------------------------------------------------------------------------
# The drawbar page: nine pulled-out drawbars in a row, as on the organ the panel is modelled on.
DB_X = [640 + (i - 4) * 118 for i in range(9)]            # drawbar centres
DB_KIND = ["brown", "brown", "white", "white", "black", "white", "black", "black", "white"]
DB_LABEL = ["16'", "5 1/3'", "8'", "4'", "2 2/3'", "2'", "1 3/5'", "1 1/3'", "1'"]
DB_TOP, STRIP_W, STRIP_H, STEP = 90, 64, 296, 30
CAPS = {"brown": ((112, 66, 40), (58, 32, 18), (255, 220, 190), (236, 222, 196)),
        "white": ((250, 247, 238), (176, 170, 154), (255, 255, 255), (40, 30, 22)),
        "black": ((58, 56, 56), (18, 16, 16), (150, 148, 146), (240, 232, 210))}
def drawbar_strip(kind):
    lite, dark, spec, ink = CAPS[kind]
    out = Image.new("RGBA", (STRIP_W, STRIP_H * 9), (0, 0, 0, 0)); f = font(EXO, 12 * S)
    for i in range(9):
        im = Image.new("RGBA", (STRIP_W * S, STRIP_H * S), (0, 0, 0, 0)); d = ImageDraw.Draw(im); cx = STRIP_W * S / 2
        top = (6 + i * STEP) * S
        # the rod: dark, with a lit left edge and numbered 1..i between the panel and the knob
        rw = 11 * S
        for x in range(int(cx - rw), int(cx + rw)):
            t = (x - (cx - rw)) / (2 * rw); c = lerp((70, 62, 54), (14, 11, 9), min(1, t * 1.4))
            d.line((x, 0, x, top + 20 * S), fill=tuple(int(q) for q in c) + (255,))
        d.line((cx - rw, 0, cx - rw, top + 20 * S), fill=(150, 136, 110, 255), width=int(1.0 * S))
        d.line((cx + rw, 0, cx + rw, top + 20 * S), fill=(8, 6, 4, 255), width=int(1.0 * S))
        for k in range(1, i + 1):
            yy = (6 + k * STEP - 15) * S
            d.text((cx, yy), str(k), font=f, fill=(238, 228, 200, 255), anchor="mm")
            d.line((cx - rw + 2 * S, yy + 11 * S, cx - rw + 6 * S, yy + 11 * S), fill=(150, 136, 110, 255), width=int(1.0 * S))
        # the knob: a rounded cylinder lit from the left
        cw, ch = 21 * S, 23 * S; y0 = top; y1 = top + 2 * ch
        shadow = Image.new("RGBA", im.size, (0, 0, 0, 0)); ImageDraw.Draw(shadow).rounded_rectangle((cx - cw + 3 * S, y0 + 4 * S, cx + cw + 3 * S, y1 + 4 * S), radius=7 * S, fill=(0, 0, 0, 120))
        im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(3 * S)))
        cap = Image.new("RGBA", im.size, (0, 0, 0, 0)); cd = ImageDraw.Draw(cap)
        for x in range(int(cx - cw), int(cx + cw)):
            t = (x - (cx - cw)) / (2 * cw); c = lerp(lite, dark, abs(t - 0.32) * 1.5)
            cd.line((x, y0, x, y1), fill=tuple(int(q) for q in c) + (255,))
        m = Image.new("L", im.size, 0); ImageDraw.Draw(m).rounded_rectangle((cx - cw, y0, cx + cw, y1), radius=7 * S, fill=255)
        cap.putalpha(Image.composite(cap.split()[3], Image.new("L", im.size, 0), m)); im.alpha_composite(cap); d = ImageDraw.Draw(im)
        d.rounded_rectangle((cx - cw, y0, cx + cw, y1), radius=7 * S, outline=tuple(int(q * 0.5) for q in dark) + (255,), width=int(1.2 * S))
        for k in range(3): d.line((cx - cw + 6 * S, y0 + (9 + k * 7) * S, cx + cw - 6 * S, y0 + (9 + k * 7) * S), fill=tuple(int(q * 0.8) for q in dark) + (150,), width=int(1.0 * S))
        d.line((cx - cw + 5 * S, y0 + 4 * S, cx - cw + 5 * S, y1 - 4 * S), fill=spec + (110,), width=int(2.2 * S))
        out.alpha_composite(im.resize((STRIP_W, STRIP_H), Image.LANCZOS), (0, i * STRIP_H))
    return out
def write_strips(sk):
    for k in CAPS: drawbar_strip(k).save(f"{sk}/drawbar_{k}.png")
def bg_drawbars(titles):
    b = brushed(W, H, (23, 47, 33), var=2.6, seed=17)
    shade = Image.new("RGBA", (W, H)); sd = ImageDraw.Draw(shade)
    for yy in range(H): sd.line((0, yy, W, yy), fill=(0, 0, 0, int(50 * yy / H)))
    b.alpha_composite(shade); d = ImageDraw.Draw(b)
    def card(x, y, w, h):
        c = Image.new("RGBA", (w, h), (5, 16, 10, 150)); m = Image.new("L", c.size, 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=7, fill=255)
        c.putalpha(Image.composite(c.split()[3], Image.new("L", c.size, 0), m)); b.alpha_composite(c, (x, y))
        ImageDraw.Draw(b).rounded_rectangle((x, y, x + w - 1, y + h - 1), radius=7, outline=(150, 116, 64, 255), width=1)
    def title(txt, x, y, col, x2):
        t = text_img(txt, EXO, 12, (242, 234, 210), 0.22); dd = ImageDraw.Draw(b)
        dd.rectangle((x, y - 5, x + 22, y + 5), fill=col + (255,)); paste(b, t, x + 30, y - t.height // 2); dd.line((x + 38 + t.width, y, x2, y), fill=col + (255,), width=2)
    card(56, 12, 1168, 372); title(titles[0], 70, 30, BRASS, 1000)
    card(56, 388, 480, 236); title(titles[1], 70, 404, CREAM, 522)
    card(560, 388, 664, 236); title(titles[2], 574, 404, RUST, 1210)
    d = ImageDraw.Draw(b)
    # the drawbar bank: a dark plate with a label strip and a lip the bars slide out of
    d.rounded_rectangle((DB_X[0] - 70, 44, DB_X[8] + 70, 380), radius=6, fill=(9, 22, 15, 255), outline=(120, 90, 48, 255), width=1)
    d.rectangle((DB_X[0] - 69, 45, DB_X[8] + 69, DB_TOP), fill=(19, 39, 28, 255))
    d.line((DB_X[0] - 69, DB_TOP, DB_X[8] + 69, DB_TOP), fill=(176, 142, 82, 255), width=2)
    d.line((DB_X[0] - 69, DB_TOP + 2, DB_X[8] + 69, DB_TOP + 2), fill=(0, 0, 0, 255), width=2)
    plates = {"brown": ((104, 60, 36), (236, 222, 196)), "white": ((244, 240, 228), (40, 30, 22)), "black": ((30, 28, 28), (240, 232, 210))}
    for i, x in enumerate(DB_X):
        d.rounded_rectangle((x - 13, DB_TOP + 4, x + 13, 376), radius=4, fill=(6, 4, 3, 255), outline=(52, 40, 26, 255), width=1)   # the slot
        pf, tc = plates[DB_KIND[i]]
        d.rounded_rectangle((x - 42, 52, x + 42, 82), radius=5, fill=pf + (255,), outline=(0, 0, 0, 255), width=1)
        t = text_img(DB_LABEL[i], EXO, 15, tc, 0.04); paste(b, t, x - t.width // 2, 67 - t.height // 2)
    wl = wood(44, H, 5, (60, 34, 16), (150, 92, 46)); wr = wood(44, H, 23, (60, 34, 16), (150, 92, 46), flip=True)
    b.alpha_composite(wl, (0, 0)); b.alpha_composite(wr, (W - 44, 0)); d = ImageDraw.Draw(b)
    d.line((44, 0, 44, H), fill=(8, 5, 3, 255), width=2); d.line((W - 45, 0, W - 45, H), fill=(8, 5, 3, 255), width=2)
    d.line((46, 0, 46, H), fill=(130, 100, 56, 255), width=1); d.line((W - 47, 0, W - 47, H), fill=(130, 100, 56, 255), width=1)
    small_logo(b, [False, True, False, False], (238, 228, 200), 22, (20, 40, 28))
    side_badge(b, "HIGHLAND C7", EXO, (242, 234, 210), (150, 116, 64), (24, 15, 9), BRASS, 13, 0.3)
    return b
