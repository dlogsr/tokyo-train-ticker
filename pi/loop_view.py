"""
LOOP mode renderer for the Pi: JR E235 in-train display for the Yamanote line.

Pillow port of frontend/js/loop.js, 12 px shorter to leave room for the footer.
Scenes are drawn at SS× and scaled down, since Pillow shapes aren't antialiased.
LoopScreen caches the finished frames: a full draw is slow on a Pi Zero, but the
marker blink and the band wipe only recombine frames that are already drawn.
"""
import math
import time
from datetime import datetime, timedelta, timezone

from PIL import Image, ImageDraw, ImageFont

from pensta import Pensta

W, H, HEAD_H, SS, N = 320, 208, 58, 3, 30
YELLOW, INK, WHITE = "#f7b519", "#1c2026", "#ffffff"   # INK: text on bubbles, badges and the band
THEMES = {   # keep in step with frontend/js/loop.js
    "light": dict(head="#2c2f2d", body="#eceef6", text=INK, note="#4a4f58", green="#62b33a",
                  edge="#3f8a22", grey="#8b9098", red="#8e1420", chip="#ffffff"),
    "dark":  dict(head="#1b1e21", body="#0b0d10", text="#dfe3e8", note="#7d848e", green="#4a932b",
                  edge="#2f6619", grey="#454a52", red="#a3182a", chip="#dfe3e8"),
}
THEME_FILE = "/var/lib/tokyo-train-loop-theme"           # remembers the choice across restarts
MAJOR = {"JY01", "JY05", "JY13", "JY17", "JY20", "JY25"}
MAX_MIN = 30                       # beyond this the map shows plain dots
BADGE_CODE = {"JH": "JS"}          # app code → official Shonan-Shinjuku symbol
JST = timezone(timedelta(hours=9))

TICK_S, BODY_TICKS, HOLD_S, WIPE_S = 3.0, 4, 60.0, 1.3

FONT_DIRS = ("/usr/share/fonts/opentype/noto/", "/usr/share/fonts/truetype/noto/")
_fonts = {}


def _font(size, bold):
    key = (round(size * SS), bold)
    if key not in _fonts:
        for name in (("Bold", "Regular") if bold else ("Regular",)):
            for d in FONT_DIRS:
                try:
                    _fonts[key] = ImageFont.truetype(f"{d}NotoSansCJK-{name}.ttc", key[0], index=0)
                    return _fonts[key]
                except OSError:
                    continue
        _fonts[key] = ImageFont.load_default(key[0])
    return _fonts[key]


def _fit(text, max_w, size, bold=True):
    w = _font(size, bold).getlength(text) / SS
    return math.floor(size * max_w / w * 2) / 2 if w > max_w else size


def _spread(name):
    """Two-kanji names are spread out: 神 田"""
    return "　".join(name) if len(name) == 2 else name


class _Canvas:
    """Draws in screen pixels onto an SS× image."""

    def __init__(self, theme):
        self.th = THEMES[theme]
        self.img = Image.new("RGB", (W * SS, H * SS), self.th["body"])
        self.d = ImageDraw.Draw(self.img)

    def text(self, x, y, s, size, fill, bold=False, anchor="l"):
        self.d.text((x * SS, y * SS), str(s), font=_font(size, bold), fill=fill, anchor=anchor + "s")

    def text_rot(self, x, y, s, size, fill, bold, anchor, deg):
        f = _font(size, bold)
        r = int(f.getlength(s) + f.size)
        mask = Image.new("L", (2 * r, 2 * r), 0)
        ImageDraw.Draw(mask).text((r, r), s, font=f, fill=255, anchor=anchor + "s")
        mask = mask.rotate(deg, resample=Image.BICUBIC)
        self.img.paste(fill, (round(x * SS) - r, round(y * SS) - r), mask)

    def rect(self, x, y, w, h, fill=None, outline=None, width=0.0, r=0.0):
        box = [x * SS, y * SS, (x + w) * SS, (y + h) * SS]
        self.d.rounded_rectangle(box, radius=r * SS, fill=fill, outline=outline, width=round(width * SS))

    def circle(self, x, y, r, fill):
        self.d.ellipse([(x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS], fill=fill)

    def poly(self, pts, fill):
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=fill)

    def line(self, pts, fill, width):
        self.d.line([(x * SS, y * SS) for x, y in pts], fill=fill, width=round(width * SS), joint="curve")

    def finish(self):
        return self.img.reduce(SS)


def _jy_badge(c, x, y, code, size):
    h, b = size * 1.12, size * 0.1
    c.rect(x - b / 2, y - b / 2, size + b, h + b, fill=c.th["chip"], outline=c.th["green"], width=b, r=size * 0.16)
    c.text(x + size / 2, y + h * 0.43, "JY", size * 0.36, INK, True, "m")
    c.text(x + size / 2, y + h * 0.87, code[2:], size * 0.47, INK, True, "m")


# ── Header ───────────────────────────────────────────────────────────────────

LABELS = {
    "kana":  {"next": "つぎは", "arriving": "まもなく", "stopped": "ただいま"},
    "kanji": {"next": "次は", "arriving": "まもなく", "stopped": "ただいま"},
    "en":    {"next": "Next", "arriving": "Arriving at", "stopped": "Now stopping at"},
}


def _header(c, snap, tick):
    t, st = snap["tracked"], snap["stations"]
    nxt = st[t["next_idx"]]
    seq = ("kanji", "en") if t["phase"] == "stopped" else ("kana", "kanji", "en")
    lang = seq[tick % len(seq)]
    bound = [st[i] for i in t["bound_for"]]
    c.rect(0, 0, W, HEAD_H, fill=c.th["head"])

    if lang == "en":
        c.text(5, 25, "Bound for", 7.5, "#aeb1b0")
        for i, b in enumerate(bound):
            line = b["name_en"] + (" &" if i < len(bound) - 1 else "")
            c.text(5, 37 + i * 12, line, _fit(line, 78, 10.5, False), WHITE)
    else:
        line = "・".join(b["name_ja"] for b in bound)
        c.text(82, 37, line, _fit(line, 78, 15, False), WHITE, anchor="r")
        c.text(82, 50, "方面", 9, WHITE, anchor="r")
    c.rect(86, 4, 11, HEAD_H - 8, fill=c.th["green"])

    c.text(102, 13, LABELS[lang][t["phase"]], 10.5, WHITE)
    if nxt["abbr"]:
        c.text(115, 24, nxt["abbr"], 8.5, WHITE, True, "m")
    _jy_badge(c, 103.5, 27, nxt["code"], 23)

    name = {"en": nxt["name_en"], "kana": nxt["name_kana"], "kanji": _spread(nxt["name_ja"])}[lang]
    c.text(224, 50, name, _fit(name, 182, 30 if lang == "en" else 32), WHITE, True, "m")

    c.text(262, 13, datetime.now(JST).strftime("%H:%M"), 11, "#e6e7e9", anchor="r")
    late = t["delay_min"] > 0
    info = ("DEMO " if snap["demo"] else "") + t["train_number"] + (f" +{t['delay_min']}m" if late else "")
    c.text(316, 11, info, 7.5, "#ffb347" if late else "#a5a8a7", anchor="r")
    # Moon / sun: tapping the header switches the theme
    c.circle(312, 18, 3.2, "#a5a8a7")
    if c.th is THEMES["light"]:
        c.circle(313.6, 17, 2.9, c.th["head"])


def _marker(c, x, y, ang, h, stopped):
    """Points along +x before rotation. Moving: chevron. Stopped: pentagon with a dot."""
    def place(pts, k=1.0):
        ca, sa = math.cos(ang), math.sin(ang)
        return [(x + (a * ca - b * sa) * h * k, y + (a * sa + b * ca) * h * k) for a, b in pts]
    if stopped:
        shape = [(-1, -1), (.6, -1), (1.3, 0), (.6, 1), (-1, 1)]
        c.poly(place(shape, 1 + 1.3 / h), WHITE)
        c.poly(place(shape), c.th["red"])
        c.circle(x, y, h * 0.32, WHITE)
    else:
        c.poly(place([(-.7, -1), (.1, -1), (.7, 0), (.1, 1), (-.7, 1), (-.1, 0)]), c.th["red"])


def _note(c, en, x, anchor, wrap=False):
    parts = (("Transfer and waiting times are not included.", "Times may differ by train.") if en
             else ("のりかえ、待合せ時間は含まれません。", "電車により多少時間が異なります。"))
    lines = parts if wrap else ((" " if en else "").join(parts),)
    for i, s in enumerate(lines):
        y = H - 2.5 - 6 * (len(lines) - 1 - i)
        c.text(x, y, s, _fit(s, 100 if wrap else 172, 5.5, False), c.th["note"], anchor=anchor)


# ── Loop map ─────────────────────────────────────────────────────────────────

XL, XR, T, B, TRACK = 24, 296, 114, 141, 11
CY, R, DX = (T + B) / 2, (B - T) / 2, (XR - XL) / 14


def _slot_xy(s):
    """Slot 0..14: bottom row right→left (Tokyo…Shinjuku); 15..29: top row
    left→right (Shin-Okubo…Kanda). The ends are semicircles."""
    s %= N
    if s <= 14:
        return XR - s * DX, B
    if s < 15:
        a = math.pi / 2 + (s - 14) * math.pi
        return XL + R * math.cos(a), CY + R * math.sin(a)
    if s <= 29:
        return XL + (s - 15) * DX, T
    a = -math.pi / 2 + (s - 29) * math.pi
    return XR + R * math.cos(a), CY + R * math.sin(a)


def _vertical_label(c, x, edge, name, up, bold):
    """Kanji stacked vertically; long names take two columns, read right to left."""
    chars = name.replace("ー", "｜")
    cols = [chars[:2], chars[2:]] if len(chars) > 5 else [chars]
    size = 6.5 if len(cols) > 1 else 9
    step = size + 0.4
    for ci, col in enumerate(cols):
        cx = x + (0 if len(cols) == 1 else 4 if ci == 0 else -3.5)
        for k, ch in enumerate(col):
            y = edge - (len(col) - k - 1) * step if up else edge + (k + 1) * step - 1
            c.text(cx, y, ch, size, c.th["text"], bold, "m")


def _map(c, snap, en):
    t, st = snap["tracked"], snap["stations"]
    stopped = t["phase"] == "stopped"
    eta = {e["idx"]: e["min"] for e in t["etas"]}
    slot_dir = -1 if t["direction"] == "inner" else 1
    h = TRACK / 2
    c.rect(XL - R - h, T - h, XR - XL + 2 * (R + h), B - T + TRACK, fill=c.th["green"], r=R + h)
    c.rect(XL - R + h, T + h, XR - XL + 2 * (R - h), B - T - TRACK, fill=c.th["body"], r=R - h)

    # White notches at both ends point the way the train runs
    for x, up in ((XL - R, slot_dir), (XR + R, -slot_dir)):
        d = -1.5 if up > 0 else 1.5
        c.line([(x - h, CY - d), (x, CY + d), (x + h, CY - d)], WHITE, 1.2)

    for i, station in enumerate(st):
        slot = (N - i) % N
        top, (x, y), bold = slot >= 15, _slot_xy(slot), station["code"] in MAJOR
        edge = T - 9.5 if top else B + 9.5
        if en:
            size = _fit(station["name_en"], 48, 8, bold)
            c.text_rot(x + (1 if top else 3), edge + (0 if top else 4), station["name_en"], size, c.th["text"], bold,
                       "l" if top else "r", 60)
        else:
            _vertical_label(c, x, edge, station["name_ja"], top, bold)
        if i == t["next_idx"] and stopped:
            continue                                      # the marker sits here
        if eta.get(i, MAX_MIN + 1) <= MAX_MIN:
            c.circle(x, y, 6.4, YELLOW if i == t["next_idx"] else c.th["chip"])
            c.text(x, y + 3, eta[i], 8.5, INK, True, "m")
        else:
            c.circle(x, y, 2.4, c.th["chip"])
    _note(c, en, 6, "l")

    ts = (N - t["next_idx"]) % N - (0 if stopped else 0.5 * slot_dir)
    (ax, ay), (bx, by) = _slot_xy(ts + 0.02 * slot_dir), _slot_xy(ts - 0.02 * slot_dir)
    return (*_slot_xy(ts), math.atan2(ay - by, ax - bx), 7 if stopped else h, stopped)


# ── Follow strip ─────────────────────────────────────────────────────────────

def _sy(y):
    """Web scene y (62..220) → this shorter body."""
    return HEAD_H + (y - 62) * (H - HEAD_H) / 158


# The band lies between two quadratic curves; u runs 0 (far) → 1 (train end)
OUTER = ((88, _sy(62)), (190, _sy(85)), (238, _sy(220)))
INNER = ((4, _sy(62)), (140, _sy(75)), (186, _sy(220)))
ROWS = ((.80, 10, 18), (.655, 9, 16.5), (.515, 8, 14.5), (.38, 7, 12.5), (.255, 6, 11))


def _quad(p, u):
    return tuple((1 - u) ** 2 * p[0][k] + 2 * u * (1 - u) * p[1][k] + u * u * p[2][k] for k in (0, 1))


def _mid(u):
    a, b = _quad(OUTER, u), _quad(INNER, u)
    return (a[0] + b[0]) / 2, (a[1] + b[1]) / 2


def _outer_x(y):
    lo, hi = 0.0, 1.0
    for _ in range(16):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if _quad(OUTER, m)[1] < y else (lo, m)
    return _quad(OUTER, lo)[0]


def _strip(c, snap, en, lines, line_ja, band):
    t, st = snap["tracked"], snap["stations"]
    stopped, nxt = t["phase"] == "stopped", st[t["next_idx"]]
    flip = t["direction"] == "outer"
    fx = (lambda x: W - x) if flip else (lambda x: x)
    near = "r" if flip else "l"                           # text grows away from the band
    us = [k / 40 for k in range(41)]
    inner = [(fx(x), y) for x, y in (_quad(INNER, u) for u in us)]
    c.poly([(fx(x), y) for x, y in (_quad(OUTER, u) for u in us)] + inner[::-1], c.th[band])
    c.line(inner, c.th["edge"], 1.6)

    for k, (e, (u, r, f)) in enumerate(zip(t["etas"], ROWS)):
        station, (cx, cy) = st[e["idx"]], _mid(u)
        x = fx(cx)
        if not (k == 0 and stopped):
            c.circle(x, cy, r, YELLOW if k == 0 else c.th["chip"])
            c.text(x, cy + r * 0.45, e["min"], r * 1.25, INK, True, "m")
            if k == len(ROWS) - 1:
                c.text(x + 8.5, cy + 2.5, "(min)" if en else "(分)", 7, INK)
        bs, lx = f * 0.85, _outer_x(cy) + 5
        _jy_badge(c, W - lx - bs if flip else lx, cy - bs * 0.56, station["code"], bs)
        nx = lx + bs + 3
        room = W - nx - 3
        name = station["name_en"] if en else _spread(station["name_ja"])
        parts = name.split(" ")
        if en and len(parts) == 2 and _fit(name, room, f) < f * 0.7:      # Takanawa / Gateway
            fs = _fit(parts[0], room, f * 0.6)
            for j, p in enumerate(parts):
                c.text(fx(nx), cy - 1 + j * fs, p, fs, c.th["text"], True, near)
        else:
            fs = _fit(name, room, f)
            c.text(fx(nx), cy + fs * 0.37, name, fs, c.th["text"], True, near)

    # Transfers sit inside the curve: left for the inner loop, right when mirrored
    by_code = {l["code"]: l for l in lines}
    tr = [by_code[code] for code in nxt["transfers"] if code in by_code]
    bx, y0, step = 208 if flip else 5, 131, 9.8

    def symbol(l, x, y):
        code = BADGE_CODE.get(l["code"], l["code"])
        c.rect(x - .7, y - 7.7, 10.4, 10.4, fill=c.th["chip"], outline=l["color"], width=1.4,
               r=5.2 if l["shape"] == "circle" else 1.5)
        c.text(x + 4.5, y - 0.6, code, 5 if len(code) > 1 else 6.5, INK, True, "m")

    if tr:
        t1, t2 = ("Transfer at", f"{nxt['name_en']} Station") if en else (f"{nxt['name_ja']}駅", "乗換えのご案内")
        c.text(bx, 109, t1, 7.5, c.th["text"], not en)
        c.text(bx, 119, t2, _fit(t2, 88, 8), c.th["text"], en)
        named = tr[:6] if len(tr) > 7 else tr
        for k, l in enumerate(named):
            y = y0 + k * step
            nm = l["name"] + ("" if l["name"].endswith(" Line") else " Line") if en else line_ja.get(l["code"], l["name"])
            symbol(l, bx, y)
            c.text(bx + 13, y, nm, _fit(nm, 92, 8, False), c.th["text"])
        for k, l in enumerate(tr[len(named):]):
            symbol(l, bx + k * 12.5, y0 + len(named) * step)
    _note(c, en, W - 5 if flip else 5, "r" if flip else "l", wrap=True)

    mu = ROWS[0][0] if stopped else 0.94
    (mx, my), (ax, ay) = _mid(mu), _mid(mu - 0.02)
    return fx(mx), my, math.atan2(ay - my, fx(ax) - fx(mx)), 11 if stopped else 9, stopped


def draw_scene(snap, view, tick, en, lines, line_ja, theme="light", band="green"):
    """Returns (frame with the train marker, frame without it)."""
    c = _Canvas(theme)
    marker = _map(c, snap, en) if view == "map" else _strip(c, snap, en, lines, line_ja, band)
    _header(c, snap, tick)
    without = c.finish()
    _marker(c, *marker)
    return c.finish(), without


class LoopScreen:
    """Display cycle: the header language steps every 3 s, and the body rotates
    map → strip → map (English) → strip (English) every 12 s. A tap holds a view."""

    def __init__(self, line_ja):
        self.line_ja = line_ja
        self.key = self.frames = self.grey = self.shown = None
        self.pensta = Pensta()
        self.held, self.hold_until, self.wipe_at = None, 0.0, 0.0
        try:
            self.theme = open(THEME_FILE).read().strip()
        except OSError:
            self.theme = "light"
        if self.theme not in THEMES:
            self.theme = "light"
        self.enter()

    def enter(self):
        self.since, self.shown = time.monotonic(), None

    def _tick(self):
        return int((time.monotonic() - self.since) / TICK_S)

    def view(self):
        if self.held and time.monotonic() < self.hold_until:
            return self.held
        return "strip" if self._tick() // BODY_TICKS % 2 else "map"

    def tap(self, y):
        """Header: light/dark. Anywhere else: map/strip."""
        if y >= HEAD_H:
            self.toggle()
            return
        self.theme = "dark" if self.theme == "light" else "light"
        try:
            with open(THEME_FILE, "w") as f:
                f.write(self.theme)
        except OSError as e:
            print(f"Could not save loop theme: {e}")

    def toggle(self):
        self.held = "strip" if self.view() == "map" else "map"
        self.hold_until = time.monotonic() + HOLD_S

    def frame(self, snap, lines):
        if not snap or not snap.get("tracked"):
            c = _Canvas(self.theme)
            c.text(W / 2, H / 2, "Loading…" if not snap else "No Yamanote train data", 11, c.th["note"], anchor="m")
            return c.finish()
        tick, view = self._tick(), self.view()
        strip_entered = view == "strip" and self.shown != "strip"
        en = tick // BODY_TICKS % 4 >= 2
        key = (id(snap), view, tick, en, self.theme, len(lines), datetime.now(JST).minute)
        if key != self.key:
            self.frames = draw_scene(snap, view, tick, en, lines, self.line_ja, self.theme)
            self.grey = None
            if view == "strip" and self.shown != "strip":
                self.grey = draw_scene(snap, view, tick, en, lines, self.line_ja, self.theme, band="grey")[0]
                self.wipe_at = time.monotonic()
            self.key, self.shown = key, view

        # A cold scene draw can take several frame intervals on the Pi Zero.
        # Start a new gesture when its first frame can actually be shown.
        now = time.monotonic()
        self.pensta.update(snap, now, restart=strip_entered)
        blink_off = snap["tracked"]["phase"] != "stopped" and now % 1.0 > 0.6
        img = self.frames[1 if blink_off else 0]
        if self.grey:
            done = (now - self.wipe_at) / WIPE_S
            if done < 1:
                y = round(H - done * (H - HEAD_H))       # green fills upwards from the train
                img = self.grey.copy()
                if y < H:
                    img.paste(self.frames[0].crop((0, y, W, H)), (0, y))
            else:
                self.grey = None
        return self.pensta.overlay(img, self.theme, now) if view == "strip" else img
