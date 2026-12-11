"""Penguen maskotlu, düz renkli çizgi film tarzı anlatım videoları (Skia ile kodla çizilir).

Claude her sahne için küçük bir görsel tarifi üretir:
  {"headline": "UYKU BORCU", "pose": "think", "expr": "surprised", "side": "left",
   "prop": {"type": "moon", "label": "8 SAAT"}, "stat": {"value": "%40", "label": "daha dikkatsiz"}}
Eksik/geçersiz alanlar varsayılana düşer; render hiçbir zaman tarif yüzünden çökmez."""
from __future__ import annotations

import math
import subprocess
from pathlib import Path

import skia

from . import config
from .voice import Narration

W, H = config.WIDTH, config.HEIGHT
FPS = config.FPS

INK = (22, 22, 30)
NAVY = (44, 62, 100)
BELLY = (255, 247, 230)
ORANGE = (255, 153, 31)
YELLOW = (255, 214, 64)
WHITE = (255, 255, 255)
PINK = (255, 150, 170)
RED = (235, 77, 75)
GREEN = (72, 190, 120)
BLUE = (80, 150, 235)
GRAY = (190, 196, 210)
BROWN = (150, 100, 60)

# (üst renk, alt/zemin renk) — sahneler arasında dönüşümlü
PALETTES = [
    ((196, 232, 247), (246, 232, 200)),   # gök mavisi / krem
    ((205, 240, 220), (250, 240, 210)),   # nane / krem
    ((250, 218, 205), (247, 233, 214)),   # şeftali / krem
    ((222, 214, 247), (246, 236, 220)),   # lavanta / krem
]

FIG_BASE_Y = 1330


def clamp(v, a, b):
    return max(a, min(b, v))


def lerp(a, b, t):
    return a + (b - a) * t


def ease_out(t):
    t = clamp(t, 0, 1)
    return 1 - (1 - t) ** 3


def ease_back(t):
    t = clamp(t, 0, 1)
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def _typeface():
    for name in ("Arial Black", "Impact", config.SUBTITLE_FONT, "Arial", "DejaVu Sans"):
        try:
            tf = skia.Typeface.MakeFromName(name, skia.FontStyle.Bold())
            if tf:
                return tf
        except Exception:  # noqa: BLE001
            continue
    return skia.Typeface.MakeDefault()


TYPEFACE = _typeface()


def _paint(color, stroke=False, width=0.0, alpha=255):
    p = skia.Paint(AntiAlias=True)
    p.setColor(skia.Color(color[0], color[1], color[2], int(clamp(alpha, 0, 255))))
    if stroke:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(width)
        p.setStrokeCap(skia.Paint.kRound_Cap)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


class Pen:
    """Düz dolgu + kalın siyah kontur çizimi."""

    def __init__(self, canvas: skia.Canvas, lw: float = 9.0):
        self.c = canvas
        self.lw = lw

    def oval(self, cx, cy, rx, ry, fill, outline=True):
        r = skia.Rect.MakeLTRB(cx - rx, cy - ry, cx + rx, cy + ry)
        self.c.drawOval(r, _paint(fill))
        if outline:
            self.c.drawOval(r, _paint(INK, True, self.lw))

    def rrect(self, x0, y0, x1, y1, rad, fill, outline=True):
        r = skia.Rect.MakeLTRB(x0, y0, x1, y1)
        self.c.drawRoundRect(r, rad, rad, _paint(fill))
        if outline:
            self.c.drawRoundRect(r, rad, rad, _paint(INK, True, self.lw))

    def poly(self, pts, fill, outline=True, close=True):
        path = skia.Path()
        path.moveTo(*pts[0])
        for q in pts[1:]:
            path.lineTo(*q)
        if close:
            path.close()
        if fill is not None:
            self.c.drawPath(path, _paint(fill))
        if outline:
            self.c.drawPath(path, _paint(INK, True, self.lw))

    def line(self, pts, width=None, color=INK):
        path = skia.Path()
        path.moveTo(*pts[0])
        for q in pts[1:]:
            path.lineTo(*q)
        self.c.drawPath(path, _paint(color, True, width or self.lw))

    def curve(self, p0, pc, p1, width=None, color=INK):
        path = skia.Path()
        path.moveTo(*p0)
        path.quadTo(*pc, *p1)
        self.c.drawPath(path, _paint(color, True, width or self.lw))

    def text(self, s, cx, cy, size, color=INK, max_w=960, outline=None):
        font = skia.Font(TYPEFACE, size)
        w = font.measureText(s)
        if w > max_w:
            size *= max_w / w
            font = skia.Font(TYPEFACE, size)
            w = font.measureText(s)
        blob = skia.TextBlob.MakeFromString(s, font)
        x, y = cx - w / 2, cy + size * 0.35
        if outline:
            self.c.drawTextBlob(blob, x, y, _paint(outline, True, size * 0.16))
        self.c.drawTextBlob(blob, x, y, _paint(color))
        return size, w


# ----------------------------------------------------------------------------------------------
# Penguen
# ----------------------------------------------------------------------------------------------
# flipper açıları: 0 = aşağı sarkık, + = dışarı/yukarı. (sol, sağ)
POSES = {
    "stand":     (8, 8),
    "point":     (8, 100),
    "hold":      (62, 62),
    "surprised": (140, 140),
    "think":     (8, 152),
    "shrug":     (58, 58),
    "celebrate": (150, 150),
    "sad":       (0, 0),
    "wave":      (8, 150),
    "present":   (8, 80),
}

# (sol kaş açısı, sağ kaş açısı, kaş yukarı kayması, göz büyüklüğü, ağız, allık)
EXPRS = {
    "neutral":   (0, 0, 0.0, 1.0, "closed", False),
    "happy":     (-8, 8, 0.2, 1.0, "smile", True),
    "surprised": (-10, 10, 0.9, 1.35, "open", False),
    "angry":     (24, -24, -0.2, 0.95, "closed", False),
    "sad":       (-22, 22, 0.1, 1.0, "frown", False),
    "think":     (-8, 18, 0.3, 1.0, "closed", False),
    "smug":      (-12, 12, 0.0, 0.8, "smile", False),
    "tired":     (-10, 10, -0.3, 0.55, "closed", False),
}


def draw_penguin(p: Pen, cx, base_y, h, pose, expr, lt, look=0.0, flip=False):
    c = p.c
    la, ra = POSES.get(pose, POSES["stand"])
    k = clamp(ease_back(lt / 0.35), 0, 1.15) if lt < 0.35 else 1.0
    la, ra = la * k, ra * k
    # canlılık: nefes + sallanma, kutlamada zıplama
    breath = 1 + 0.015 * math.sin(lt * 2 * math.pi / 1.8)
    sway = 1.5 * math.sin(lt * 2 * math.pi / 2.6)
    bob = 0.0
    if pose in ("celebrate", "surprised"):
        bob = -abs(math.sin(lt * 2 * math.pi * 1.1)) * h * 0.035
    if pose == "wave":
        ra += math.sin(lt * 2 * math.pi * 2.2) * 22

    c.save()
    c.translate(cx, base_y + bob)
    c.rotate(sway)
    c.scale(-1 if flip else 1, 1)

    p.lw = max(7.0, h * 0.0125)
    body_ry, body_rx = h * 0.42 * breath, h * 0.33
    by = -h * 0.02 - body_ry          # gövde merkezi (ayak hizasına göre)
    # ayaklar
    for sx in (-1, 1):
        p.oval(sx * body_rx * 0.45, -h * 0.015, h * 0.085, h * 0.035, ORANGE)
    # flipperlar (gövdenin arkasında başlar, önde biter)
    fl_len, fl_w = h * 0.26, h * 0.075
    shoulder_y = by - body_ry * 0.1
    for side, ang in ((-1, la), (1, ra)):
        c.save()
        c.translate(side * body_rx * 0.92, shoulder_y)
        c.rotate(ang if side == -1 else -ang)
        r = skia.Rect.MakeLTRB(-fl_w, -fl_w * 0.4, fl_w, fl_len)
        c.drawRoundRect(r, fl_w, fl_w, _paint(NAVY))
        c.drawRoundRect(r, fl_w, fl_w, _paint(INK, True, p.lw))
        c.restore()
    # gövde + göbek
    p.oval(0, by, body_rx, body_ry, NAVY)
    p.oval(0, by + body_ry * 0.28, body_rx * 0.72, body_ry * 0.68, BELLY, outline=False)
    # yüz maskesi (kalp biçimi)
    face_y = by - body_ry * 0.42
    for sx in (-1, 1):
        c.drawOval(skia.Rect.MakeLTRB(sx * h * 0.085 - h * 0.115, face_y - h * 0.095, sx * h * 0.085 + h * 0.115, face_y + h * 0.115), _paint(BELLY))
    # gözler
    brow_l, brow_r, brow_up, eye_s, mouth, blush = EXPRS.get(expr, EXPRS["neutral"])
    blink = 1.0
    ph = (lt + 0.7) % 3.4
    if ph < 0.12:
        blink = 0.12
    er = h * 0.034 * eye_s
    for sx, ba in ((-1, brow_l), (1, brow_r)):
        ex, ey = sx * h * 0.085, face_y - h * 0.005
        c.drawOval(skia.Rect.MakeLTRB(ex - er, ey - er * blink, ex + er, ey + er * blink), _paint(WHITE))
        c.drawOval(skia.Rect.MakeLTRB(ex - er, ey - er * blink, ex + er, ey + er * blink), _paint(INK, True, p.lw * 0.6))
        pr = er * 0.5
        c.drawOval(skia.Rect.MakeLTRB(ex + look * er * 0.4 - pr, ey - pr * blink, ex + look * er * 0.4 + pr, ey + pr * blink), _paint(INK))
        # kaş
        by0 = ey - er * 1.9 - brow_up * er * 1.2
        bl = er * 1.5
        a = math.radians(ba)
        p.line([(ex - bl * math.cos(a), by0 - bl * math.sin(a)), (ex + bl * math.cos(a), by0 + bl * math.sin(a))], p.lw * 0.9)
        if blush:
            c.drawOval(skia.Rect.MakeLTRB(ex + sx * er * 1.0 - er * 0.9, ey + er * 1.4, ex + sx * er * 1.0 + er * 0.9, ey + er * 2.3), _paint(PINK, alpha=170))
    # gaga
    my = face_y + h * 0.055
    bw = h * 0.05
    if mouth == "open":
        p.poly([(-bw, my), (bw, my), (0, my + h * 0.1)], ORANGE)
        p.oval(0, my + h * 0.05, bw * 0.55, h * 0.035, (120, 40, 40), outline=False)
    else:
        p.poly([(-bw, my), (bw, my), (0, my + h * 0.06)], ORANGE)
        if mouth == "smile":
            p.curve((-bw * 1.4, my + h * 0.02), (0, my + h * 0.115), (bw * 1.4, my + h * 0.02), p.lw * 0.7)
        elif mouth == "frown":
            p.curve((-bw * 1.1, my + h * 0.1), (0, my + h * 0.065), (bw * 1.1, my + h * 0.1), p.lw * 0.7)
    c.restore()


# ----------------------------------------------------------------------------------------------
# Objeler (props)
# ----------------------------------------------------------------------------------------------
def prop_phone(p, s, t):
    p.rrect(-90 * s, -160 * s, 90 * s, 160 * s, 28 * s, (40, 46, 66))
    p.rrect(-74 * s, -138 * s, 74 * s, 130 * s, 12 * s, (120, 190, 255), outline=False)
    for i in range(3):
        p.rrect(-56 * s, (-110 + i * 62) * s, (56 - i * 16) * s, (-80 + i * 62) * s, 10 * s, WHITE, outline=False)
    p.oval(0, 146 * s, 8 * s, 8 * s, GRAY, outline=False)


def prop_laptop(p, s, t):
    p.rrect(-150 * s, -110 * s, 150 * s, 60 * s, 14 * s, (60, 66, 90))
    p.rrect(-130 * s, -92 * s, 130 * s, 42 * s, 6 * s, (200, 230, 255), outline=False)
    p.poly([(-190 * s, 60 * s), (190 * s, 60 * s), (160 * s, 100 * s), (-160 * s, 100 * s)], GRAY)
    p.line([(-70 * s, -50 * s), (-10 * s, -20 * s), (30 * s, -60 * s), (90 * s, -10 * s)], 7 * s, BLUE)


def prop_coin(p, s, t):
    sq = abs(math.cos(t * 2.4))
    rx = max(120 * s * sq, 16 * s)
    p.oval(0, 0, rx, 120 * s, YELLOW)
    if sq > 0.4:
        p.oval(0, 0, rx * 0.72, 120 * s * 0.72, (255, 232, 130), outline=False)
        p.text("₺", 0, 0, 150 * s, INK, max_w=rx * 1.4)


def prop_brain(p, s, t):
    pulse = 1 + 0.03 * math.sin(t * 5)
    s *= pulse
    for dx, dy, r in ((-60, -20, 80), (60, -20, 80), (-30, -60, 70), (35, -62, 70), (-70, 35, 62), (70, 35, 62), (0, 50, 70)):
        p.oval(dx * s, dy * s, r * s, r * s, PINK, outline=False)
    p.oval(0, 0, 135 * s, 105 * s, PINK, outline=True)
    p.curve((0, -95 * s), (-24 * s, -30 * s), (0, 10 * s), 7 * s)
    p.curve((-70 * s, -20 * s), (-40 * s, 0), (-60 * s, 40 * s), 6 * s)
    p.curve((70 * s, -20 * s), (40 * s, 0), (60 * s, 40 * s), 6 * s)


def prop_bulb(p, s, t):
    p.oval(0, -30 * s, 85 * s, 90 * s, YELLOW)
    p.rrect(-40 * s, 50 * s, 40 * s, 110 * s, 10 * s, GRAY)
    p.line([(-40 * s, 80 * s), (40 * s, 80 * s)], 6 * s)
    for i in range(7):
        a = math.radians(-160 + i * 22)
        p.line([(math.cos(a) * 110 * s, -30 * s + math.sin(a) * 118 * s), (math.cos(a) * 148 * s, -30 * s + math.sin(a) * 156 * s)], 8 * s)


def prop_clock(p, s, t):
    p.oval(0, 0, 120 * s, 120 * s, WHITE)
    for i in range(12):
        a = math.radians(i * 30)
        p.line([(math.sin(a) * 96 * s, -math.cos(a) * 96 * s), (math.sin(a) * 108 * s, -math.cos(a) * 108 * s)], 6 * s)
    a = t * 1.5
    p.line([(0, 0), (math.sin(a) * 78 * s, -math.cos(a) * 78 * s)], 9 * s)
    p.line([(0, 0), (math.sin(a / 12) * 52 * s, -math.cos(a / 12) * 52 * s)], 11 * s)
    p.oval(0, 0, 9 * s, 9 * s, INK, outline=False)


def prop_heart(p, s, t):
    k = 1 + 0.06 * math.sin(t * 6)
    s *= k
    path = skia.Path()
    path.moveTo(0, 95 * s)
    path.cubicTo(-150 * s, -10 * s, -90 * s, -120 * s, 0, -45 * s)
    path.cubicTo(90 * s, -120 * s, 150 * s, -10 * s, 0, 95 * s)
    p.c.drawPath(path, _paint(RED))
    p.c.drawPath(path, _paint(INK, True, p.lw))


def prop_moon(p, s, t):
    path = skia.Path()
    path.addCircle(0, 0, 105 * s)
    cut = skia.Path()
    cut.addCircle(55 * s, -22 * s, 90 * s)
    res = skia.Op(path, cut, skia.PathOp.kDifference_PathOp)
    p.c.drawPath(res, _paint(YELLOW))
    p.c.drawPath(res, _paint(INK, True, p.lw))
    for i, (dx, dy, sz) in enumerate(((78, -78, 60), (110, -112, 46), (138, -142, 34))):
        off = math.sin(t * 2 + i) * 6
        p.text("Z", dx * s, (dy + off) * s, sz * s * 1.5, INK, max_w=200)


def prop_book(p, s, t):
    p.poly([(-150 * s, -90 * s), (0, -70 * s), (0, 100 * s), (-150 * s, 80 * s)], (230, 90, 90))
    p.poly([(150 * s, -90 * s), (0, -70 * s), (0, 100 * s), (150 * s, 80 * s)], (250, 120, 110))
    for i in range(3):
        p.line([(-120 * s, (-45 + i * 28) * s), (-25 * s, (-32 + i * 28) * s)], 6 * s, WHITE)


def prop_coffee(p, s, t):
    p.poly([(-85 * s, -60 * s), (85 * s, -60 * s), (65 * s, 90 * s), (-65 * s, 90 * s)], WHITE)
    p.curve((85 * s, -30 * s), (160 * s, -20 * s), (70 * s, 50 * s), p.lw)
    p.rrect(-85 * s, -60 * s, 85 * s, -35 * s, 8 * s, BROWN)
    for i, dx in enumerate((-35, 0, 35)):
        y = -95 - 20 * ((t * 1.2 + i * 0.33) % 1)
        p.curve((dx * s, y * s), ((dx + 14) * s, (y - 20) * s), (dx * s, (y - 40) * s), 6 * s)


def prop_bell(p, s, t):
    ang = 14 * math.sin(t * 9)
    p.c.save()
    p.c.translate(0, -90 * s)
    p.c.rotate(ang)
    p.c.translate(0, 90 * s)
    path = skia.Path()
    path.moveTo(-100 * s, 70 * s)
    path.cubicTo(-90 * s, -20 * s, -70 * s, -90 * s, 0, -90 * s)
    path.cubicTo(70 * s, -90 * s, 90 * s, -20 * s, 100 * s, 70 * s)
    path.close()
    p.c.drawPath(path, _paint(YELLOW))
    p.c.drawPath(path, _paint(INK, True, p.lw))
    p.oval(0, 95 * s, 22 * s, 22 * s, ORANGE)
    p.c.restore()
    p.oval(70 * s, -85 * s, 34 * s, 34 * s, RED)


def prop_battery(p, s, t):
    p.rrect(-140 * s, -70 * s, 130 * s, 70 * s, 22 * s, WHITE)
    p.rrect(130 * s, -26 * s, 156 * s, 26 * s, 6 * s, INK, outline=False)
    lvl = 0.18 + 0.05 * math.sin(t * 6)
    p.rrect(-122 * s, -52 * s, (-122 + 236 * lvl) * s, 52 * s, 10 * s, RED, outline=False)


def prop_chat(p, s, t):
    p.rrect(-150 * s, -100 * s, 70 * s, 20 * s, 34 * s, WHITE)
    p.poly([(-100 * s, 20 * s), (-80 * s, 60 * s), (-60 * s, 20 * s)], WHITE, outline=False)
    p.rrect(-40 * s, 10 * s, 150 * s, 100 * s, 34 * s, (190, 225, 255))
    for i in range(3):
        p.oval((-110 + i * 40) * s, -40 * s, 10 * s, 10 * s, INK, outline=False)


def prop_magnifier(p, s, t):
    p.oval(-20 * s, -20 * s, 85 * s, 85 * s, (225, 245, 255))
    p.line([(40 * s, 40 * s), (120 * s, 120 * s)], 24 * s)


def prop_check(p, s, t):
    p.oval(0, 0, 115 * s, 115 * s, GREEN)
    p.line([(-55 * s, 5 * s), (-15 * s, 45 * s), (60 * s, -40 * s)], 24 * s, WHITE)


def prop_cross(p, s, t):
    p.oval(0, 0, 115 * s, 115 * s, RED)
    p.line([(-45 * s, -45 * s), (45 * s, 45 * s)], 24 * s, WHITE)
    p.line([(45 * s, -45 * s), (-45 * s, 45 * s)], 24 * s, WHITE)


def prop_calendar(p, s, t):
    p.rrect(-120 * s, -110 * s, 120 * s, 110 * s, 18 * s, WHITE)
    p.rrect(-120 * s, -110 * s, 120 * s, -50 * s, 18 * s, RED)
    for i in range(3):
        for j in range(3):
            p.oval((-65 + i * 65) * s, (-5 + j * 48) * s, 14 * s, 14 * s, GRAY, outline=False)
    p.oval(65 * s, 43 * s, 22 * s, 22 * s, RED, outline=False)


PROPS = {
    "phone": prop_phone, "laptop": prop_laptop, "coin": prop_coin, "brain": prop_brain, "bulb": prop_bulb,
    "clock": prop_clock, "heart": prop_heart, "moon": prop_moon, "book": prop_book, "coffee": prop_coffee,
    "bell": prop_bell, "battery": prop_battery, "chat": prop_chat, "magnifier": prop_magnifier,
    "check": prop_check, "cross": prop_cross, "calendar": prop_calendar,
}


# ----------------------------------------------------------------------------------------------
# Metin blokları
# ----------------------------------------------------------------------------------------------
def _split_lines(text: str) -> list[str]:
    text = text.strip().upper().replace("İ", "İ")
    if "\n" in text:
        return [x.strip() for x in text.split("\n") if x.strip()][:2]
    words = text.split()
    if len(words) <= 1 or len(text) <= 12:
        return [text]
    best, bd = 1, 10**9
    for i in range(1, len(words)):
        d = abs(len(" ".join(words[:i])) - len(" ".join(words[i:])))
        if d < bd:
            best, bd = i, d
    return [" ".join(words[:best]), " ".join(words[best:])]


def draw_headline(p: Pen, text: str, lt: float):
    lines = _split_lines(text)
    pop = clamp(ease_back(lt / 0.35), 0, 1.08)
    if pop <= 0.01:
        return
    n = len(lines)
    size = min(128, 1700 / max(len(max(lines, key=len)), 1))
    size = clamp(size, 70, 128)
    y0 = 190
    p.c.save()
    p.c.translate(W / 2, y0 + (n * size * 1.05) / 2)
    p.c.scale(pop, pop)
    p.c.translate(-W / 2, -(y0 + (n * size * 1.05) / 2))
    for i, ln in enumerate(lines):
        cy = y0 + size * 0.55 + i * size * 1.08
        font = skia.Font(TYPEFACE, size)
        w = min(font.measureText(ln), 960)
        if i == n - 1:  # son satır sarı vurgu
            p.c.save()
            p.c.rotate(-1.2, W / 2, cy)
            p.rrect(W / 2 - w / 2 - 26, cy - size * 0.55, W / 2 + w / 2 + 26, cy + size * 0.55, 20, YELLOW, outline=False)
            p.c.restore()
        p.text(ln, W / 2, cy, size, INK, max_w=960)
    p.c.restore()


def draw_stat(p: Pen, stat: dict, cx, cy, lt: float):
    value = str(stat.get("value", ""))[:12]
    label = str(stat.get("label", ""))[:28]
    pop = clamp(ease_back((lt - 0.1) / 0.4), 0, 1.1)
    if pop <= 0.01 or not value:
        return
    p.c.save()
    p.c.translate(cx, cy)
    p.c.rotate(-3)
    p.c.scale(pop, pop)
    w, hh = 430, 300
    p.rrect(-w / 2, -hh / 2, w / 2, hh / 2, 36, WHITE)
    size, _ = p.text(value, 0, -34, 140, INK, max_w=w - 50)
    p.line([(-w * 0.3, 34), (w * 0.3, 34)], 14, YELLOW)
    if label:
        p.text(label, 0, 92, 44, (70, 78, 100), max_w=w - 50)
    p.c.restore()


# ----------------------------------------------------------------------------------------------
# Sahne / kare
# ----------------------------------------------------------------------------------------------
def _sanitize(sc: dict) -> dict:
    sc = sc if isinstance(sc, dict) else {}
    pose = sc.get("pose") if sc.get("pose") in POSES else "stand"
    expr = sc.get("expr") if sc.get("expr") in EXPRS else "neutral"
    prop = sc.get("prop") if isinstance(sc.get("prop"), dict) and sc["prop"].get("type") in PROPS else None
    stat = sc.get("stat") if isinstance(sc.get("stat"), dict) and sc["stat"].get("value") else None
    side = sc.get("side") if sc.get("side") in ("left", "right", "center") else "center"
    if (prop or stat) and side == "center":
        side = "left"
    if not (prop or stat):
        side = "center"
    headline = str(sc.get("headline") or "").strip()[:40]
    return dict(pose=pose, expr=expr, prop=prop, stat=stat, side=side, headline=headline,
                static_headline=bool(sc.get("static_headline")), camera=sc.get("camera", "push_in"))


def draw_scene(canvas, sc, lt, dur, idx):
    sc = _sanitize(sc)
    top, floor = PALETTES[idx % len(PALETTES)]
    # kamera
    cam = sc["camera"]
    prog = clamp(lt / max(dur, 0.1), 0, 1)
    scale = {"push_in": lerp(1.0, 1.06, prog), "pull_out": lerp(1.06, 1.0, prog), "drift": 1.03}.get(cam, 1.0)
    scale *= 1 + 0.03 * max(0.0, 1 - lt / 0.16)
    canvas.save()
    canvas.translate(W / 2, H * 0.45)
    canvas.scale(scale, scale)
    canvas.translate(-W / 2, -H * 0.45)

    g = skia.GradientShader.MakeLinear([(0, -100), (0, FIG_BASE_Y)], [skia.Color(*top), skia.Color(*[min(255, v + 18) for v in top])])
    canvas.drawRect(skia.Rect.MakeLTRB(-200, -200, W + 200, FIG_BASE_Y), skia.Paint(Shader=g))
    canvas.drawRect(skia.Rect.MakeLTRB(-200, FIG_BASE_Y - 40, W + 200, H + 200), _paint(floor))
    canvas.drawRect(skia.Rect.MakeLTRB(-200, FIG_BASE_Y - 44, W + 200, FIG_BASE_Y - 36), _paint(tuple(int(v * 0.9) for v in floor)))

    p = Pen(canvas)
    side = sc["side"]
    fx = {"left": 340, "right": 740, "center": W / 2}[side]
    fh = 860 if side == "center" else 820
    # gölge
    canvas.drawOval(skia.Rect.MakeLTRB(fx - fh * 0.3, FIG_BASE_Y - 22, fx + fh * 0.3, FIG_BASE_Y + 26), _paint((0, 0, 0), alpha=40))

    look = 0.0 if side == "center" else (1.0 if side == "left" else -1.0)
    draw_penguin(p, fx, FIG_BASE_Y, fh, sc["pose"], sc["expr"], lt, look, flip=(side == "right"))
    # nesne / istatistik karşı tarafta
    ox = {"left": 760, "right": 320, "center": W / 2}[side]
    if sc["prop"]:
        pr = sc["prop"]
        s = 1.35
        pop = clamp(ease_back((lt - 0.1) / 0.45), 0, 1.1)
        bobp = math.sin(lt * 2.2) * 10
        canvas.save()
        canvas.translate(ox, 880 + bobp)
        canvas.scale(pop, pop)
        p.lw = 9
        PROPS[pr["type"]](p, s, lt)
        canvas.restore()
        label = str(pr.get("label") or "")[:20]
        if label and pop > 0.5:
            lab = label.upper()
            size = 54
            tw = skia.Font(TYPEFACE, size).measureText(lab)
            if tw > 560:
                size *= 560 / tw
                tw = 560
            cx = clamp(ox, 40 + tw / 2 + 28, W - 40 - tw / 2 - 28)   # ekran dışına taşmasın
            p.lw = 6
            p.rrect(cx - tw / 2 - 28, 1105, cx + tw / 2 + 28, 1105 + size + 34, 30, (255, 255, 255))
            p.text(lab, cx, 1105 + (size + 34) / 2 - size * 0.35 + size * 0.35, size, INK, max_w=600)
    if sc["stat"]:
        draw_stat(p, sc["stat"], ox, 900, lt)

    if sc["headline"]:
        draw_headline(p, sc["headline"], lt + (5.0 if sc.get("static_headline") else 0.0))
    canvas.restore()


def render_mascot(narr: Narration, visuals: list[dict], out_path: Path) -> Path:
    """Sessiz videoyu üretir; sahne süreleri konuşmadan gelir."""
    total = narr.scenes[-1][1]
    n_frames = int(math.ceil(total * FPS))
    # başlık, yenisi gelene kadar ekranda kalır (yeniden pop animasyonu yapmaz)
    carry, vis_list = "", []
    for i in range(len(narr.scenes)):
        v = dict(visuals[i]) if i < len(visuals) and isinstance(visuals[i], dict) else {}
        if str(v.get("headline") or "").strip():
            carry = v["headline"]
        elif carry:
            v["headline"], v["static_headline"] = carry, True
        vis_list.append(v)
    visuals = vis_list
    surface = skia.Surface(W, H)
    canvas = surface.getCanvas()
    ff = subprocess.Popen(
        ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(out_path)],
        stdin=subprocess.PIPE,
    )
    scene_i = 0
    try:
        for f in range(n_frames):
            t = f / FPS
            while scene_i + 1 < len(narr.scenes) and t >= narr.scenes[scene_i][1]:
                scene_i += 1
            start, end = narr.scenes[scene_i]
            vis = visuals[scene_i] if scene_i < len(visuals) else {}
            canvas.clear(skia.ColorWHITE)
            try:
                draw_scene(canvas, vis, t - start, end - start, scene_i)
            except Exception as e:  # noqa: BLE001
                print(f"[mascot] sahne {scene_i} çizilemedi: {e}")
            arr = surface.makeImageSnapshot().toarray(colorType=skia.kBGRA_8888_ColorType)
            ff.stdin.write(arr.tobytes())
    finally:
        ff.stdin.close()
        ff.wait()
    if ff.returncode != 0:
        raise RuntimeError("ffmpeg maskot video kodlaması başarısız")
    return out_path
