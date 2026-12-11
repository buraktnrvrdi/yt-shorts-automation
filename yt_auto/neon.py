"""Neon çöp adam animasyonu (Skia ile) — "Ne olurdu?" tarzı anlatım videoları için.

Claude her sahne için küçük bir görsel tarifi (figure + elements + camera) üretir; bu modül onu kare kare çizer.
Sahne tarifi geçersiz/eksikse güvenli varsayılanlara düşer, yani render hiçbir zaman tarif yüzünden çökmez."""
from __future__ import annotations

import math
import random
import subprocess
from pathlib import Path

import skia

from . import config
from .voice import Narration

W, H = config.WIDTH, config.HEIGHT
FPS = config.FPS

COLORS = {
    "cyan": (61, 242, 255), "yellow": (255, 211, 77), "red": (255, 77, 109), "green": (92, 255, 160),
    "white": (240, 244, 255), "orange": (255, 150, 60), "purple": (170, 120, 255), "blue": (80, 140, 255),
}
FIG_COLOR = COLORS["cyan"]
ACCENT = COLORS["yellow"]

# Ekran yerleşimi: altyazı y≈1190-1290'da; görseller bunun üstünde kalır.
REGION_TOP = (60, 150, 1020, 480)
REGION_FULL = (60, 520, 1020, 1130)
REGION_LEFT = (40, 520, 540, 1130)
REGION_RIGHT = (540, 520, 1040, 1130)
FIG_BASE_Y = 1135


def clamp(v, a, b):
    return max(a, min(b, v))


def ease_out(t):
    t = clamp(t, 0, 1)
    return 1 - (1 - t) ** 3


def ease_back(t):
    t = clamp(t, 0, 1)
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def lerp(a, b, t):
    return a + (b - a) * t


def fmt_num(v: float) -> str:
    return f"{int(round(v)):,}".replace(",", ".")


def _typeface():
    for name in (config.SUBTITLE_FONT, "Arial", "DejaVu Sans"):
        try:
            tf = skia.Typeface.MakeFromName(name, skia.FontStyle.Bold())
            if tf:
                return tf
        except Exception:  # noqa: BLE001
            continue
    return skia.Typeface.MakeDefault()


TYPEFACE = _typeface()


# ----------------------------------------------------------------------------------------------
# Çizim yardımcıları
# ----------------------------------------------------------------------------------------------
class Painter:
    def __init__(self, canvas: skia.Canvas):
        self.c = canvas

    @staticmethod
    def _paint(color, alpha=255, width=0.0, stroke=True, blur=0.0):
        p = skia.Paint(AntiAlias=True)
        p.setColor(skia.Color(color[0], color[1], color[2], int(clamp(alpha, 0, 255))))
        if stroke:
            p.setStyle(skia.Paint.kStroke_Style)
            p.setStrokeWidth(width)
            p.setStrokeCap(skia.Paint.kRound_Cap)
            p.setStrokeJoin(skia.Paint.kRound_Join)
        else:
            p.setStyle(skia.Paint.kFill_Style)
        if blur > 0:
            p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
        return p

    def neon_path(self, path, color, width, alpha=1.0):
        a = 255 * alpha
        self.c.drawPath(path, self._paint(color, a * 0.55, width * 2.6, True, blur=width * 1.2))
        self.c.drawPath(path, self._paint(color, a, width, True))
        core = tuple(min(255, int(v + (255 - v) * 0.6)) for v in color)
        self.c.drawPath(path, self._paint(core, a * 0.9, max(width * 0.34, 1.5), True))

    def neon_line(self, pts, color, width, alpha=1.0):
        path = skia.Path()
        path.moveTo(*pts[0])
        for q in pts[1:]:
            path.lineTo(*q)
        self.neon_path(path, color, width, alpha)

    def neon_circle(self, cx, cy, r, color, width, alpha=1.0):
        path = skia.Path()
        path.addCircle(cx, cy, max(r, 0.5))
        self.neon_path(path, color, width, alpha)

    def fill_circle(self, cx, cy, r, color, alpha=1.0, glow=0.0):
        if glow:
            self.c.drawCircle(cx, cy, r * 1.15, self._paint(color, 255 * alpha * 0.5, stroke=False, blur=glow))
        self.c.drawCircle(cx, cy, max(r, 0.5), self._paint(color, 255 * alpha, stroke=False))

    def fill_rect(self, x0, y0, x1, y1, color, alpha=1.0, radius=0, glow=0.0):
        rect = skia.Rect.MakeLTRB(x0, y0, x1, y1)
        if glow:
            self.c.drawRoundRect(rect, radius, radius, self._paint(color, 255 * alpha * 0.55, stroke=False, blur=glow))
        self.c.drawRoundRect(rect, radius, radius, self._paint(color, 255 * alpha, stroke=False))

    def text(self, s, cx, cy, size, color=(255, 255, 255), alpha=1.0, glow=True, max_w=940):
        font = skia.Font(TYPEFACE, size)
        w = font.measureText(s)
        if w > max_w:
            size = size * max_w / w
            font = skia.Font(TYPEFACE, size)
            w = font.measureText(s)
        blob = skia.TextBlob.MakeFromString(s, font)
        x, y = cx - w / 2, cy + size * 0.35
        if glow:
            self.c.drawTextBlob(blob, x, y, self._paint(color, 255 * alpha * 0.7, stroke=False, blur=size * 0.12))
        self.c.drawTextBlob(blob, x, y, self._paint(color, 255 * alpha, stroke=False))
        return size


# ----------------------------------------------------------------------------------------------
# Çöp adam
# ----------------------------------------------------------------------------------------------
# Açılar "aşağı"dan ölçülür; artı = dışarı/yukarı. (omuz, dirsek) ve (kalça, diz)
POSES = {
    "stand":     dict(a=(14, 6),   b=(14, 6),   l=(7, 0),  r=(7, 0),  lean=0.0,  mouth="smile"),
    "point":     dict(a=(14, 6),   b=(112, 4),  l=(7, 0),  r=(7, 0),  lean=0.02, mouth="smile"),
    "shrug":     dict(a=(42, 100), b=(42, 100), l=(7, 0),  r=(7, 0),  lean=0.0,  mouth="flat"),
    "surprised": dict(a=(150, 12), b=(150, 12), l=(10, 0), r=(10, 0), lean=0.0,  mouth="open"),
    "think":     dict(a=(14, 6),   b=(35, 142), l=(7, 0),  r=(7, 0),  lean=0.0,  mouth="flat"),
    "hold":      dict(a=(50, 95),  b=(50, 95),  l=(7, 0),  r=(7, 0),  lean=0.0,  mouth="smile"),
    "celebrate": dict(a=(160, 8),  b=(160, 8),  l=(14, 0), r=(14, 0), lean=0.0,  mouth="smile"),
    "sad":       dict(a=(8, 2),    b=(8, 2),    l=(5, 0),  r=(5, 0),  lean=0.03, mouth="sad"),
    "wave":      dict(a=(14, 6),   b=(150, 20), l=(7, 0),  r=(7, 0),  lean=0.0,  mouth="smile"),
    "walk":      dict(a=(20, 10),  b=(20, 10),  l=(7, 0),  r=(7, 0),  lean=0.0,  mouth="smile"),
}


def _pose_vec(p):
    return [p["a"][0], p["a"][1], p["b"][0], p["b"][1], p["l"][0], p["l"][1], p["r"][0], p["r"][1], p["lean"]]


def _limb(painter, origin, lengths, angles, mirror, color, width):
    x, y = origin
    pts = [(x, y)]
    a = 0.0
    sign = -1 if mirror else 1
    for length, da in zip(lengths, angles):
        a += da
        x += length * math.sin(math.radians(a)) * sign
        y += length * math.cos(math.radians(a))
        pts.append((x, y))
    painter.neon_line(pts, color, width)
    return pts


def draw_figure(p: Painter, cx, base_y, height, pose_name, lt, look=0.0):
    pose = POSES.get(pose_name, POSES["stand"])
    k = ease_back(lt / 0.35) if lt < 0.35 else 1.0
    vec = [lerp(s, e, clamp(k, 0, 1.2)) for s, e in zip(_pose_vec(POSES["stand"]), _pose_vec(pose))]
    aLs, aLe, aRs, aRe, lh, lk, rh, rk, lean = vec

    # canlılık: nefes alma + hafif sallanma
    idle = math.sin(lt * 2 * math.pi / 1.7)
    aLs += idle * 3
    aRs -= idle * 3
    bob = 0.0
    if pose_name in ("surprised", "celebrate"):
        bob = -abs(math.sin(lt * 2 * math.pi * 1.2)) * height * 0.04
    if pose_name == "wave":
        aRe += math.sin(lt * 2 * math.pi * 2.2) * 28
    if pose_name == "walk":
        sw = math.sin(lt * 2 * math.pi * 1.4)
        lh, rh = 7 + 26 * sw, 7 - 26 * sw
        lk, rk = max(0, -sw) * 28, max(0, sw) * 28
        aLs, aRs = 20 - 28 * sw, 20 + 28 * sw
        bob = -abs(sw) * height * 0.015

    h = height
    width = max(14.0, h * 0.036)
    leg_len, torso_len, head_r = h * 0.23, h * 0.30, h * 0.075
    arm_len = h * 0.165

    hip = (cx + lean * h, base_y - 2 * leg_len + bob)
    neck = (hip[0] + math.sin(idle * 0.02) * 2, hip[1] - torso_len)
    head = (neck[0] + lean * h * 0.4, neck[1] - head_r - h * 0.025)
    shoulder = (neck[0], neck[1] + h * 0.03)

    p.neon_line([hip, neck], FIG_COLOR, width)
    _limb(p, hip, (leg_len, leg_len), (lh, -lk), True, FIG_COLOR, width)
    _limb(p, hip, (leg_len, leg_len), (rh, -rk), False, FIG_COLOR, width)
    _limb(p, shoulder, (arm_len, arm_len), (aLs, aLe), True, FIG_COLOR, width)
    _limb(p, shoulder, (arm_len, arm_len), (aRs, aRe), False, FIG_COLOR, width)
    p.neon_circle(head[0], head[1], head_r, FIG_COLOR, width)

    # yüz: iki göz + ağız
    ex = head_r * 0.38
    ey = head[1] - head_r * 0.12
    shift = look * head_r * 0.25
    for sx in (-1, 1):
        p.fill_circle(head[0] + sx * ex + shift, ey, max(2.6, head_r * 0.085), (240, 252, 255))
    my = head[1] + head_r * 0.42
    mouth = pose["mouth"]
    mw = head_r * 0.42
    path = skia.Path()
    if mouth == "smile":
        path.moveTo(head[0] - mw + shift, my - 2)
        path.quadTo(head[0] + shift, my + head_r * 0.30, head[0] + mw + shift, my - 2)
        p.neon_path(path, (240, 252, 255), max(3.0, width * 0.2), 0.95)
    elif mouth == "sad":
        path.moveTo(head[0] - mw + shift, my + 6)
        path.quadTo(head[0] + shift, my - head_r * 0.22, head[0] + mw + shift, my + 6)
        p.neon_path(path, (240, 252, 255), max(3.0, width * 0.2), 0.95)
    elif mouth == "open":
        p.neon_circle(head[0] + shift, my + 3, head_r * 0.17, (240, 252, 255), max(3.0, width * 0.2), 0.95)
    else:
        p.neon_line([(head[0] - mw * 0.8 + shift, my), (head[0] + mw * 0.8 + shift, my)], (240, 252, 255), max(3.0, width * 0.2), 0.95)


# ----------------------------------------------------------------------------------------------
# Öğeler
# ----------------------------------------------------------------------------------------------
def _col(el, default=ACCENT):
    return COLORS.get(str(el.get("color", "")).lower(), default)


def _rect_center(rect):
    return (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2


def el_text(p, el, rect, lt, dur):
    cx, cy = _rect_center(rect)
    s = str(el.get("text", ""))[:40]
    pop = ease_back(lt / 0.4)
    size = min(150 if el.get("style") != "small" else 90, (rect[3] - rect[1]) * 0.85)
    p.text(s, cx, cy, size * clamp(pop, 0, 1.15), _col(el, (255, 255, 255)), alpha=clamp(lt / 0.2, 0, 1), max_w=rect[2] - rect[0] - 20)
    sub = str(el.get("sub", ""))[:40]
    if sub:
        p.text(sub, cx, cy + size * 0.62, 46, (210, 220, 240), alpha=clamp((lt - 0.2) / 0.3, 0, 1), glow=False)


def el_counter(p, el, rect, lt, dur):
    cx, cy = _rect_center(rect)
    a, b = float(el.get("from", 0) or 0), float(el.get("to", 100) or 100)
    anim = min(2.2, max(0.8, dur * 0.8))
    v = lerp(a, b, ease_out(lt / anim))
    pop = clamp(ease_back(lt / 0.35), 0, 1.1)
    size = min(170, (rect[3] - rect[1]) * 0.6)
    p.text(fmt_num(v), cx, cy - size * 0.1, size * pop, _col(el), alpha=clamp(lt / 0.15, 0, 1), max_w=rect[2] - rect[0] - 20)
    label = str(el.get("label", ""))[:36].upper()
    if label:
        p.text(label, cx, cy + size * 0.62, 50, (210, 220, 240), alpha=clamp((lt - 0.2) / 0.3, 0, 1), glow=False)


PLANETS = {
    "earth": ((50, 120, 255), "earth"), "moon": ((200, 205, 220), "moon"), "sun": ((255, 190, 60), "sun"),
    "mars": ((235, 110, 70), "plain"), "jupiter": ((225, 170, 120), "bands"), "generic": ((150, 160, 255), "plain"),
}


def el_planet(p, el, rect, lt, dur):
    cx, cy = _rect_center(rect)
    base, kind = PLANETS.get(str(el.get("name", "generic")).lower(), PLANETS["generic"])
    size = {"s": 0.18, "m": 0.3, "l": 0.44}.get(str(el.get("size", "m")), 0.3)
    r = min(rect[2] - rect[0], rect[3] - rect[1]) * size * clamp(ease_back(lt / 0.5), 0, 1.1)
    c = p.c
    # parlak dış hat + dolgu
    p.fill_circle(cx, cy, r, tuple(int(v * 0.35) for v in base), glow=r * 0.35)
    shader = skia.GradientShader.MakeRadial((cx - r * 0.35, cy - r * 0.35), r * 1.5,
                                            [skia.Color(*[min(255, int(v * 1.15)) for v in base]), skia.Color(*[int(v * 0.35) for v in base])], None)
    pa = skia.Paint(AntiAlias=True, Shader=shader)
    c.drawCircle(cx, cy, r, pa)
    p.neon_circle(cx, cy, r, base, max(5.0, r * 0.045))
    if kind == "moon":
        for dx, dy, rr in ((-0.35, -0.2, 0.18), (0.25, 0.1, 0.22), (-0.1, 0.45, 0.13), (0.4, -0.4, 0.1)):
            c.drawCircle(cx + dx * r, cy + dy * r, rr * r, Painter._paint((120, 125, 145), 150, stroke=False))
    elif kind == "earth":
        for dx, dy, rr in ((-0.25, -0.15, 0.3), (0.3, 0.25, 0.22), (0.15, -0.5, 0.15)):
            c.drawCircle(cx + dx * r, cy + dy * r, rr * r, Painter._paint((70, 200, 120), 190, stroke=False))
    elif kind == "bands":
        for i in range(-2, 3):
            c.drawRect(skia.Rect.MakeLTRB(cx - r * 0.9, cy + i * r * 0.3 - 8, cx + r * 0.9, cy + i * r * 0.3 + 8), Painter._paint((160, 100, 70), 120, stroke=False))
    elif kind == "sun":
        for i in range(12):
            ang = i * math.pi / 6 + lt * 0.5
            p.neon_line([(cx + math.cos(ang) * r * 1.25, cy + math.sin(ang) * r * 1.25), (cx + math.cos(ang) * r * 1.6, cy + math.sin(ang) * r * 1.6)], base, 7)
    label = str(el.get("label", ""))[:24]
    if label:
        p.text(label, cx, cy + r + 48, 46, (220, 228, 245), alpha=clamp((lt - 0.3) / 0.3, 0, 1), glow=False)


def el_beam(p, el, rect, lt, dur):
    cx = (rect[0] + rect[2]) / 2
    prog = ease_out(lt / min(2.0, max(0.8, dur * 0.85)))
    y1 = rect[3]
    y0 = lerp(rect[3], rect[1], prog)
    col = _col(el)
    p.neon_line([(cx, y1), (cx, y0)], col, 9)
    p.fill_circle(cx, y0, 15, (255, 250, 225), glow=26)
    label = str(el.get("label", ""))[:28]
    if label:
        p.text(label, cx + 6, clamp(y0 - 52, rect[1] - 10, rect[3]), 48, (255, 255, 255), alpha=clamp(lt / 0.3, 0, 1), max_w=480)


def el_bars(p, el, rect, lt, dur):
    items = [i for i in (el.get("items") or []) if isinstance(i, dict)][:4]
    if not items:
        return
    vals = [max(float(i.get("value", 0) or 0), 0.0) for i in items]
    vmax = max(vals) or 1.0
    n = len(items)
    x0, y0, x1, y1 = rect
    gap = 36
    bw = (x1 - x0 - gap * (n + 1)) / n
    palette = [COLORS["cyan"], COLORS["yellow"], COLORS["red"], COLORS["green"]]
    for i, (it, v) in enumerate(zip(items, vals)):
        prog = ease_out((lt - i * 0.12) / 0.8)
        top = y1 - 70 - (y1 - y0 - 160) * (v / vmax) * prog
        bx = x0 + gap + i * (bw + gap)
        col = palette[i % 4]
        p.fill_rect(bx, top, bx + bw, y1 - 70, col, 0.9, radius=14, glow=22)
        p.text(str(it.get("label", ""))[:12], bx + bw / 2, y1 - 30, 40, (225, 232, 248), glow=False, max_w=bw + gap - 4)
        if prog > 0.2:
            txt = fmt_num(v * prog) if v >= 10 else f"{v * prog:.1f}"
            p.text(txt, bx + bw / 2, top - 38, 46, (255, 255, 255), glow=False, max_w=bw + gap - 4)


def el_crowd(p, el, rect, lt, dur):
    count = int(clamp(float(el.get("count", 60) or 60), 4, 160))
    x0, y0, x1, y1 = rect
    aspect = (x1 - x0) / max(y1 - y0, 1)
    cols = max(2, int(math.sqrt(count * aspect * 1.2)))
    rows = math.ceil(count / cols)
    cell = min((x1 - x0) / cols, (y1 - y0) / rows)
    show = int(count * ease_out(lt / min(1.8, max(0.7, dur * 0.7))))
    col = _col(el, COLORS["cyan"])
    ox = (x0 + x1) / 2 - cols * cell / 2
    oy = (y0 + y1) / 2 - rows * cell / 2
    for i in range(show):
        r_, c_ = divmod(i, cols)
        x = ox + c_ * cell + cell / 2
        y = oy + r_ * cell + cell / 2
        hr = cell * 0.16
        w = max(2.5, cell * 0.075)
        p.neon_circle(x, y - cell * 0.22, hr, col, w)
        p.neon_line([(x, y - cell * 0.22 + hr), (x, y + cell * 0.18)], col, w)
        p.neon_line([(x - cell * 0.17, y - cell * 0.02), (x, y - cell * 0.1), (x + cell * 0.17, y - cell * 0.02)], col, w)
    label = str(el.get("label", ""))[:30]
    if label:
        p.text(label, (x0 + x1) / 2, y1 + 40, 46, (225, 232, 248), glow=False)


def el_stack(p, el, rect, lt, dur):
    layers = int(clamp(float(el.get("layers", 20) or 20), 2, 60))
    x0, y0, x1, y1 = rect
    cx = (x0 + x1) / 2
    show = max(1, int(layers * ease_out(lt / min(1.8, max(0.7, dur * 0.7)))))
    avail = (y1 - y0) - 40
    th = min(26.0, avail / layers)
    width = min(x1 - x0, 420)
    col = _col(el, COLORS["white"])
    for i in range(show):
        y = y1 - 20 - (i + 1) * th
        p.fill_rect(cx - width / 2, y, cx + width / 2, y + th * 0.82, col, 0.85, radius=4, glow=10)
    label = str(el.get("label", ""))[:30]
    if label:
        p.text(label, cx, y1 + 38, 46, (225, 232, 248), glow=False)


def el_arrow(p, el, rect, lt, dur):
    cx, cy = _rect_center(rect)
    d = str(el.get("direction", "up"))
    ang = {"up": -90, "down": 90, "left": 180, "right": 0}.get(d, -90)
    L = min(rect[2] - rect[0], rect[3] - rect[1]) * 0.42 * ease_out(lt / 0.5)
    a = math.radians(ang)
    tip = (cx + math.cos(a) * L, cy + math.sin(a) * L)
    tail = (cx - math.cos(a) * L, cy - math.sin(a) * L)
    col = _col(el, COLORS["green"] if d == "up" else COLORS["red"])
    p.neon_line([tail, tip], col, 20)
    for s in (-1, 1):
        b = a + math.pi + s * math.radians(32)
        p.neon_line([tip, (tip[0] + math.cos(b) * L * 0.42, tip[1] + math.sin(b) * L * 0.42)], col, 20)


def el_question(p, el, rect, lt, dur):
    cx, cy = _rect_center(rect)
    pulse = 1 + 0.05 * math.sin(lt * 5)
    size = min(480, (rect[3] - rect[1]) * 0.95)
    p.text("?", cx, cy, size * clamp(ease_back(lt / 0.45), 0, 1.1) * pulse, _col(el, COLORS["yellow"]))


def el_graph(p, el, rect, lt, dur):
    x0, y0, x1, y1 = rect
    trend = str(el.get("trend", "up"))
    xs = [i / 24 for i in range(25)]
    ys = {
        "up": [x ** 1.6 for x in xs],
        "down": [1 - x ** 1.2 for x in xs],
        "crash": [0.75 + 0.1 * math.sin(x * 14) if x < 0.62 else max(0.02, 0.75 - (x - 0.62) * 2.2) for x in xs],
        "wave": [0.5 + 0.35 * math.sin(x * 9) for x in xs],
    }.get(trend, [x for x in xs])
    prog = ease_out(lt / min(2.0, max(0.9, dur * 0.8)))
    n = max(2, int(len(xs) * prog))
    p.neon_line([(x0 + 30, y0), (x0 + 30, y1 - 30), (x1 - 20, y1 - 30)], (110, 120, 150), 6, 0.9)
    pts = [(lerp(x0 + 50, x1 - 40, xs[i]), lerp(y1 - 50, y0 + 30, ys[i])) for i in range(n)]
    col = _col(el, COLORS["green"] if trend == "up" else COLORS["red"])
    p.neon_line(pts, col, 12)
    p.fill_circle(pts[-1][0], pts[-1][1], 14, (255, 255, 255), glow=22)
    label = str(el.get("label", ""))[:30]
    if label:
        p.text(label, (x0 + x1) / 2, y0 - 6, 46, (225, 232, 248), glow=False)


def el_coin(p, el, rect, lt, dur):
    cx, cy = _rect_center(rect)
    r = min(rect[2] - rect[0], rect[3] - rect[1]) * 0.28 * clamp(ease_back(lt / 0.45), 0, 1.1)
    squeeze = abs(math.cos(lt * 3.2))
    rx = max(r * squeeze, r * 0.12)
    path = skia.Path()
    path.addOval(skia.Rect.MakeLTRB(cx - rx, cy - r, cx + rx, cy + r))
    gold = COLORS["yellow"]
    p.c.drawPath(path, Painter._paint(gold, 70, stroke=False))
    p.neon_path(path, gold, 10)
    if squeeze > 0.45:
        p.text(str(el.get("symbol", "₺"))[:3], cx, cy, r * 1.1, gold, alpha=squeeze)


ELEMENTS = {
    "text": el_text, "counter": el_counter, "planet": el_planet, "beam": el_beam, "bars": el_bars,
    "crowd": el_crowd, "stack": el_stack, "arrow": el_arrow, "question": el_question, "graph": el_graph, "coin": el_coin,
}


# ----------------------------------------------------------------------------------------------
# Sahne / kare
# ----------------------------------------------------------------------------------------------
def make_background() -> skia.Image:
    surf = skia.Surface(W, H)
    c = surf.getCanvas()
    grad = skia.GradientShader.MakeLinear([(0, 0), (0, H)], [skia.Color(4, 6, 16), skia.Color(10, 16, 38), skia.Color(5, 8, 20)], [0, 0.55, 1])
    c.drawPaint(skia.Paint(Shader=grad))
    glow = skia.GradientShader.MakeRadial((W / 2, H * 0.42), H * 0.55, [skia.Color(30, 55, 105, 120), skia.Color(0, 0, 0, 0)], None)
    c.drawPaint(skia.Paint(Shader=glow))
    # ufuk ızgarası
    pa = Painter._paint((70, 100, 170), 38, 2, True)
    horizon = H * 0.78
    for i in range(-9, 10):
        c.drawLine(W / 2 + i * 40, horizon, W / 2 + i * 190, H, pa)
    for j in range(1, 9):
        y = horizon + (j / 8) ** 2 * (H - horizon)
        c.drawLine(0, y, W, y, pa)
    return surf.makeImageSnapshot()


def _is_top(el: dict) -> bool:
    return el.get("pos") == "top" or (el.get("type") in ("text", "counter") and el.get("pos") != "center")


def _sanitize_scene(sc: dict) -> dict:
    fig = sc.get("figure") if isinstance(sc.get("figure"), dict) else {}
    els = [e for e in (sc.get("elements") or []) if isinstance(e, dict) and e.get("type") in ELEMENTS][:3]
    side = str(fig.get("side", "center" if not els else "left"))
    if side not in ("left", "right", "center", "hidden"):
        side = "center"
    pose = fig.get("pose", "stand")
    if pose not in POSES:
        pose = "stand"
    if side == "hidden" and not els:
        side = "center"
    if side == "center" and any(not _is_top(e) for e in els):
        side = "left"  # ana bölgede öğe varken figür yana çekilir
    return {"figure": {"pose": pose, "side": side}, "elements": els, "camera": sc.get("camera", "push_in")}


def _regions(side: str):
    if side in ("left", "center"):
        return REGION_TOP, (REGION_RIGHT if side == "left" else REGION_FULL)
    if side == "right":
        return REGION_TOP, REGION_LEFT
    return REGION_TOP, REGION_FULL  # hidden


def draw_scene(canvas, bg, sc, lt, dur, idx):
    p = Painter(canvas)
    sc = _sanitize_scene(sc)
    side = sc["figure"]["side"]
    top_rect, main_rect = _regions(side)

    # kamera
    cam = sc["camera"]
    prog = clamp(lt / max(dur, 0.1), 0, 1)
    scale = {"push_in": lerp(1.0, 1.07, prog), "pull_out": lerp(1.07, 1.0, prog), "drift": 1.03}.get(cam, 1.0)
    punch = 1 + 0.035 * max(0.0, 1 - lt / 0.18)  # kesmede hafif "vurma"
    scale *= punch
    canvas.save()
    canvas.translate(W / 2, H * 0.45)
    canvas.scale(scale, scale)
    if cam == "drift":
        canvas.translate((prog - 0.5) * 40 * (1 if idx % 2 == 0 else -1), 0)
    canvas.translate(-W / 2, -H * 0.45)

    canvas.drawImage(bg, 0, 0)

    # yıldız / parçacıklar
    rnd = random.Random(idx * 7919)
    for _ in range(26):
        x = rnd.uniform(0, W)
        y0 = rnd.uniform(0, H * 0.8)
        spd = rnd.uniform(8, 26)
        y = (y0 - lt * spd) % (H * 0.8)
        p.fill_circle(x, y, rnd.uniform(1.4, 3.2), (150, 180, 255), alpha=rnd.uniform(0.25, 0.6))

    # figür
    if side != "hidden":
        if side == "center":
            fx, fh = W / 2, 780
        else:
            fx, fh = (300 if side == "left" else 780), 600
        look = 0.0 if side == "center" else (1.0 if side == "left" else -1.0)
        draw_figure(p, fx, FIG_BASE_Y, fh, sc["figure"]["pose"], lt, look)

    # öğeler: text/counter üstte, diğerleri ana bölgede (birden fazlaysa dikey bölünür)
    top_els = [e for e in sc["elements"] if _is_top(e)][:2]
    main_els = [e for e in sc["elements"] if not _is_top(e)][:3]
    placed = []
    for i, e in enumerate(top_els):
        h = (top_rect[3] - top_rect[1]) / len(top_els)
        placed.append((e, (top_rect[0], top_rect[1] + i * h, top_rect[2], top_rect[1] + (i + 1) * h)))
    for i, e in enumerate(main_els):
        h = (main_rect[3] - main_rect[1]) / len(main_els)
        placed.append((e, (main_rect[0], main_rect[1] + i * h, main_rect[2], main_rect[1] + (i + 1) * h)))
    for i, (el, rect) in enumerate(placed):
        t_el = lt - i * 0.18
        if t_el < 0:
            continue
        try:
            ELEMENTS[el["type"]](p, el, rect, t_el, dur)
        except Exception as e:  # noqa: BLE001
            print(f"[neon] öğe çizilemedi ({el.get('type')}): {e}")
    canvas.restore()

    # kesme flaşı
    if lt < 0.12:
        flash = skia.Paint(Color=skia.Color(255, 255, 255, int(70 * (1 - lt / 0.12))))
        canvas.drawPaint(flash)


def render_neon(narr: Narration, visuals: list[dict], out_path: Path) -> Path:
    """Sessiz neon videoyu üretir; sahne süreleri konuşmadan gelir."""
    total = narr.scenes[-1][1]
    n_frames = int(math.ceil(total * FPS))
    bg = make_background()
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
            canvas.clear(skia.ColorBLACK)
            draw_scene(canvas, bg, vis, t - start, end - start, scene_i)
            arr = surface.makeImageSnapshot().toarray(colorType=skia.kBGRA_8888_ColorType)
            ff.stdin.write(arr.tobytes())
    finally:
        ff.stdin.close()
        ff.wait()
    if ff.returncode != 0:
        raise RuntimeError("ffmpeg neon video kodlaması başarısız")
    return out_path
