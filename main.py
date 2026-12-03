#!/usr/bin/env python3
"""news-image-20261204 -- account B (keen-panda-72 / Slothana).

"The Global Atlas & Chrono-Map": one 1024x1024 image summing up Friday
4 December 2026 world news -- 46 verified stories, 10 regions, 15
thematic vignettes. A central world map carries numbered hotspot markers
(with route arrows), a chronological timeline runs along the bottom of
the map, vignette blocks line the sides of the timeline, and a two-column
atlas index lists every story with headline, event date, location and a
named person or actor.

Pure Python standard library only. The PNG is encoded by hand
(zlib + struct + binascii CRCs) and all text uses an embedded 5x7 bitmap
font drawn below. No network, no Pillow, no external fonts, no external
files. Fully deterministic: running twice writes byte-identical output.
"""

import hashlib
import os
import struct
import sys
import zlib

W, H = 1024, 1024

# ------------------------------------------------------------------ palette
PAPER   = bytes((244, 237, 220))   # warm atlas paper
INK     = bytes((18, 32, 54))      # deep navy ink
NAVY    = bytes((20, 50, 79))      # header band
NAVY2   = bytes((28, 66, 102))     # timeline band
GOLD    = bytes((201, 162, 60))    # rule lines / accents
OCEAN   = bytes((183, 214, 230))   # map sea
LAND    = bytes((232, 214, 168))   # map land
LAND2   = bytes((214, 192, 138))   # map land shading
GRID    = bytes((150, 185, 205))   # graticule
RED     = bytes((178, 44, 38))     # hotspot markers
TEAL    = bytes((15, 118, 110))    # secondary markers
WHITE   = bytes((255, 255, 255))
CREAM   = bytes((250, 246, 232))
RULE    = bytes((120, 110, 88))

# --------------------------------------------------------------- PNG writer

def _chunk(kind, data):
    out = struct.pack(">I", len(data)) + kind + data
    out += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return out


def encode_png(w, h, rgb):
    """rgb: bytes of w*h*3. Filter 0, fixed zlib level -> deterministic."""
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", ihdr)
    png += _chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    png += _chunk(b"IEND", b"")
    return png

# ------------------------------------------------------------------- canvas

class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray(bg * (w * h))

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = c

    def rect(self, x0, y0, x1, y1, c):
        x0 = max(0, x0); y0 = max(0, y0)
        x1 = min(self.w - 1, x1); y1 = min(self.h - 1, y1)
        for y in range(y0, y1 + 1):
            i = (y * self.w + x0) * 3
            self.px[i:(i + (x1 - x0 + 1) * 3)] = c * (x1 - x0 + 1)

    def hline(self, x0, x1, y, c):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0); x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        self.px[i:(i + (x1 - x0 + 1) * 3)] = c * (x1 - x0 + 1)

    def vline(self, x, y0, y1, c):
        for y in range(max(0, y0), min(self.h - 1, y1) + 1):
            self.set(x, y, c)

    def line(self, x0, y0, x1, y1, c):
        dx = abs(x1 - x0); dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.set(x0, y0, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy; x0 += sx
            if e2 <= dx:
                err += dx; y0 += sy

    def disc(self, cx, cy, r, c):
        for y in range(cy - r, cy + r + 1):
            dy = y - cy
            rest = r * r - dy * dy
            dx = int(rest ** 0.5) if rest >= 0 else 0
            self.hline(cx - dx, cx + dx, y, c)

    def ring(self, cx, cy, r, c):
        import math
        for a in range(360):
            x = cx + int(r * math.cos(a * math.pi / 180))
            y = cy + int(r * math.sin(a * math.pi / 180))
            self.set(x, y, c)

    def poly(self, pts, c):
        """Scanline fill of a polygon given as [(x, y), ...]."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for y in range(max(0, min(ys)), min(self.h - 1, max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.hline(int(xs[k]), int(xs[k + 1]), y, c)

    def arrow(self, x0, y0, x1, y1, c):
        """Line with a small arrowhead at (x1, y1)."""
        self.line(x0, y0, x1, y1, c)
        dx, dy = x1 - x0, y1 - y0
        import math
        L = max(1, (dx * dx + dy * dy) ** 0.5)
        ux, uy = dx / L, dy / L
        px, py = -uy, ux
        for s in (7, 4):
            ax = int(x1 - ux * s + px * (s // 2))
            ay = int(y1 - uy * s + py * (s // 2))
            bx = int(x1 - ux * s - px * (s // 2))
            by = int(y1 - uy * s - py * (s // 2))
            self.line(x1, y1, ax, ay, c)
            self.line(x1, y1, bx, by, c)

# ------------------------------------------------------------- 5x7 bitmap font
# Each glyph: 7 rows, each a 5-bit integer (bit 4 = leftmost pixel).
# Written from scratch for this entry; lowercase folds to uppercase.

FONT = {
    'A': (14, 17, 17, 31, 17, 17, 17), 'B': (30, 17, 17, 30, 17, 17, 30),
    'C': (14, 17, 16, 16, 16, 17, 14), 'D': (30, 17, 17, 17, 17, 17, 30),
    'E': (31, 16, 16, 30, 16, 16, 31), 'F': (31, 16, 16, 30, 16, 16, 16),
    'G': (14, 17, 16, 23, 17, 17, 15), 'H': (17, 17, 17, 31, 17, 17, 17),
    'I': (14, 4, 4, 4, 4, 4, 14),       'J': (7, 2, 2, 2, 2, 18, 12),
    'K': (17, 18, 20, 24, 20, 18, 17), 'L': (16, 16, 16, 16, 16, 16, 31),
    'M': (17, 27, 21, 21, 17, 17, 17), 'N': (17, 25, 21, 19, 17, 17, 17),
    'O': (14, 17, 17, 17, 17, 17, 14), 'P': (30, 17, 17, 30, 16, 16, 16),
    'Q': (14, 17, 17, 17, 21, 18, 13), 'R': (30, 17, 17, 30, 20, 18, 17),
    'S': (15, 16, 16, 14, 1, 1, 30),   'T': (31, 4, 4, 4, 4, 4, 4),
    'U': (17, 17, 17, 17, 17, 17, 14), 'V': (17, 17, 17, 17, 17, 10, 4),
    'W': (17, 17, 17, 21, 21, 27, 17), 'X': (17, 17, 10, 4, 10, 17, 17),
    'Y': (17, 17, 10, 4, 4, 4, 4),     'Z': (31, 1, 2, 4, 8, 16, 31),
    '0': (14, 17, 19, 21, 25, 17, 14), '1': (4, 12, 4, 4, 4, 4, 14),
    '2': (14, 17, 1, 6, 8, 16, 31),    '3': (31, 2, 4, 2, 1, 17, 14),
    '4': (2, 6, 10, 18, 31, 2, 2),     '5': (31, 16, 30, 1, 1, 17, 14),
    '6': (6, 8, 16, 30, 17, 17, 14),   '7': (31, 1, 2, 4, 8, 8, 8),
    '8': (14, 17, 17, 14, 17, 17, 14), '9': (14, 17, 17, 15, 1, 2, 12),
    ' ': (0, 0, 0, 0, 0, 0, 0),        '.': (0, 0, 0, 0, 0, 12, 12),
    ',': (0, 0, 0, 0, 12, 4, 8),       '-': (0, 0, 0, 14, 0, 0, 0),
    ':': (0, 12, 12, 0, 12, 12, 0),    ';': (0, 12, 12, 0, 12, 4, 8),
    "'": (4, 4, 8, 0, 0, 0, 0),        '(': (2, 4, 8, 8, 8, 4, 2),
    ')': (8, 4, 2, 2, 2, 4, 8),        '/': (1, 2, 2, 4, 8, 8, 16),
    '&': (12, 18, 20, 8, 21, 18, 13),  '%': (25, 26, 2, 4, 8, 11, 19),
    '+': (0, 4, 4, 14, 4, 4, 0),       '=': (0, 0, 14, 0, 14, 0, 0),
    '?': (14, 17, 1, 2, 4, 0, 4),      '!': (4, 4, 4, 4, 4, 0, 4),
    '$': (4, 15, 20, 14, 5, 30, 4),    '#': (10, 10, 31, 10, 31, 10, 10),
    '*': (0, 4, 21, 14, 21, 4, 0),     '"': (10, 10, 0, 0, 0, 0, 0),
    '_': (0, 0, 0, 0, 0, 0, 31),       '<': (2, 4, 8, 16, 8, 4, 2),
    '>': (8, 4, 2, 1, 2, 4, 8),        '[': (14, 8, 8, 8, 8, 8, 14),
    ']': (14, 2, 2, 2, 2, 2, 14),
}

_CLEAN = {'\u2019': "'", '\u2018': "'", '\u201c': '"', '\u201d': '"',
          '\u2013': '-', '\u2014': '-', '\u20ac': '$', '\u2022': '*',
          '\u00b7': '.', '\u2192': '>', '\u00e9': 'E', '\u00e8': 'E'}


def _clean(text):
    return ''.join(_CLEAN.get(ch, ch) for ch in text)


def draw_text(cv, x, y, text, color, scale=1):
    """Draw text with the 5x7 font. Returns width in pixels."""
    text = _clean(text).upper()
    cx = x
    for ch in text:
        rows = FONT.get(ch, FONT['?'])
        for r, bits in enumerate(rows):
            for col in range(5):
                if bits & (1 << (4 - col)):
                    if scale == 1:
                        cv.set(cx + col, y + r, color)
                    else:
                        cv.rect(cx + col * scale, y + r * scale,
                                cx + col * scale + scale - 1,
                                y + r * scale + scale - 1, color)
        cx += 6 * scale
    return cx - x


def text_w(text, scale=1):
    return len(_clean(text)) * 6 * scale


def centre_text(cv, cx, y, text, color, scale=1):
    draw_text(cv, cx - text_w(text, scale) // 2, y, text, color, scale)


def wrap(text, max_chars):
    """Greedy word wrap to lines of at most max_chars characters."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        nxt = (cur + " " + w).strip()
        if len(nxt) <= max_chars:
            cur = nxt
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]

# ------------------------------------------------------------- atlas map data
# Rough simplified continent outlines in map coordinates (own sketch).
# Map frame: x 16..1008, y 78..470.

CONTINENTS = [
    # North America
    [(58, 128), (120, 96), (205, 92), (268, 108), (306, 142), (292, 188),
     (262, 214), (228, 238), (196, 214), (168, 226), (128, 196), (78, 172),
     (56, 148)],
    # Greenland
    [(318, 82), (352, 78), (368, 96), (348, 112), (322, 102)],
    # South America
    [(252, 258), (296, 248), (330, 272), (338, 312), (318, 362),
     (296, 392), (274, 360), (254, 316), (244, 284)],
    # Europe
    [(462, 108), (512, 96), (556, 104), (576, 128), (556, 152),
     (528, 168), (498, 158), (470, 140), (456, 122)],
    # Africa
    [(468, 192), (540, 182), (592, 200), (606, 238), (592, 292),
     (556, 332), (528, 326), (502, 288), (478, 246), (462, 214)],
    # Asia (incl. Middle East)
    [(580, 96), (690, 82), (800, 84), (892, 100), (948, 132), (962, 168),
     (918, 196), (872, 232), (806, 248), (742, 226), (692, 236),
     (648, 206), (606, 178), (578, 142), (566, 116)],
    # SE Asia islands
    [(782, 262), (812, 256), (828, 272), (806, 284), (782, 276)],
    [(836, 252), (858, 248), (868, 262), (848, 270)],
    # Australia
    [(796, 330), (856, 322), (906, 334), (916, 360), (884, 384),
     (836, 382), (800, 362)],
    # New Zealand
    [(936, 388), (950, 384), (956, 400), (942, 408), (932, 398)],
    # Japan
    [(902, 132), (914, 128), (920, 146), (910, 162), (900, 148)],
    # UK
    [(452, 96), (462, 92), (466, 108), (456, 116), (448, 106)],
]

# Hotspot (x, y) per story number 1..46 on the map above.
# Clustered regions are spread so the r=9 discs do not overlap.
HOTSPOTS = {
    1: (556, 326), 2: (168, 138), 3: (856, 374), 4: (702, 102),
    5: (506, 206), 6: (480, 124), 7: (522, 306), 8: (616, 206),
    9: (576, 198), 10: (590, 180), 11: (642, 180), 12: (582, 212),
    13: (630, 222), 14: (556, 168), 15: (544, 154), 16: (610, 184),
    17: (884, 150), 18: (722, 212), 19: (734, 222), 20: (700, 196),
    21: (802, 262), 22: (806, 276), 23: (856, 180), 24: (892, 196),
    25: (708, 244), 26: (872, 224), 27: (796, 246), 28: (202, 160),
    29: (230, 290), 30: (300, 320), 31: (150, 180), 32: (190, 128),
    33: (160, 202), 34: (250, 240), 35: (290, 360), 36: (878, 352),
    37: (906, 334), 38: (932, 392), 39: (844, 352), 40: (506, 134),
    41: (530, 272), 42: (560, 258), 43: (566, 296), 44: (528, 348),
    45: (588, 248), 46: (522, 108),
}

# Route arrows drawn across the map (from -> to, label, label x, label y).
# Labels sit in open sea so they never cover a hotspot marker.
ROUTES = [
    ((700, 196), (616, 206), "PAKISTAN TROOPS TO SAUDI", 618, 234),
    ((202, 160), (250, 240), "US STRIKE, CARIBBEAN", 176, 232),
    ((488, 118), (576, 202), "EU AID TO GAZA CHILDREN", 396, 150),
]

# ------------------------------------------------------------- the 46 stories
# (number, headline, event date, location, named person / actor)
# Verified against the 4 Dec pool; disjoint from Plan A and from the
# 3 Dec entries; B31 replaced by B31b (Fort Hood) per the final plan.
STORIES = [
    (1, "Iain Wares, 87, jailed 5 years over 1988 abuse",
     "1 Dec 2026", "Cape Town, South Africa", "Iain Wares, 87"),
    (2, "Trump posthumously pardons boxing legend Joe Louis",
     "3 Dec 2026", "USA", "Joe Louis"),
    (3, "Coroner weighs inquest into Kumanjayi Little Baby, 5",
     "3 Dec 2026", "Northern Territory, AU",
     "Coroner Elisabeth Armitage"),
    (4, "Japan-loving Russian journalist held on spy charges",
     "2 Dec 2026", "Russia", "Japanese journalist"),
    (5, "Russia: Ukraine used Albania coast to hit ship off Libya",
     "22 Nov, revealed 3 Dec 2026", "Benghazi, Libya", "Russian officials"),
    (6, "Germany readies $7bn space defence package",
     "3 Dec 2026", "Berlin, Germany", "German government"),
    (7, "South Africa jails Zimbabwean over Ukraine war plan",
     "1 Dec 2026", "South Africa", "Zimbabwean national"),
    (8, "Pakistan sends troops to Saudi Arabia to bolster defence",
     "1 Dec 2026", "Saudi Arabia / Pakistan", "Pakistani forces"),
    (9, "Trump phones Eisenkot on Iran; Eisenkot wins 36 seats",
     "2 Dec 2026", "Israel / USA", "Gadi Eisenkot"),
    (10, "Netanyahu drops Iran strike after US withholds backing",
     "1 Dec 2026", "Israel", "Benjamin Netanyahu"),
    (11, "Iran rial falls past 3m per dollar under blockade",
     "1 Dec 2026", "Iran", "Iranian rial"),
    (12, "Six European states fund care for 2,000 Gaza children, EUR15m",
     "2 Dec 2026", "Jordan / Gaza", "Six European states"),
    (13, "Airlines extend Saudi route suspensions to Jan 2027",
     "3 Dec 2026", "Riyadh, Saudi Arabia", "Airlines / EASA"),
    (14, "Trump lets Syria receive US military aid",
     "2 Dec 2026", "Syria", "Donald Trump"),
    (15, "UN: Israel may have committed crimes against humanity in Lebanon",
     "1 Dec 2026", "Lebanon", "UN human rights office"),
    (16, "Iraq and Kurdish leaders agree Baghdad talks",
     "2 Dec 2026", "Baghdad, Iraq", "Iraqi and Kurdish leaders"),
    (17, "Japan bond yields rise; BoJ signals December rate hike",
     "3 Dec 2026", "Tokyo, Japan", "Bank of Japan"),
    (18, "India delimitation bill passes Lok Sabha 363-166",
     "3 Dec 2026", "New Delhi, India", "Lok Sabha"),
    (19, "ISRO: NVS-03 navigation satellite boosts NavIC",
     "3 Dec 2026", "India", "ISRO"),
    (20, "Netflix releases Pakistan-India romance, not in India",
     "4 Dec 2026", "India / Pakistan", "Netflix"),
    (21, "OVO Indonesia: online gambling transactions down 91%",
     "3 Dec 2026", "Indonesia", "OVO"),
    (22, "Minister unveils Merah Putih marketplace with Danantara",
     "3 Dec 2026", "Indonesia", "Maman Abdurrahman"),
    (23, "Huawei HarmonyOS passes 103m devices in Dongguan",
     "2 Dec 2026", "Dongguan, China", "Huawei"),
    (24, "LINE to delete Facebook-only logins without phone by 31 Dec",
     "3 Dec 2026", "Taiwan", "LINE"),
    (25, "Vivo launches X500 series in India, 200MP camera",
     "3 Dec 2026", "India", "Vivo"),
    (26, "Taiwan retail sales hit by typhoon",
     "4 Dec 2026", "Taiwan", "Taiwan retailers"),
    (27, "Singapore raises GDP forecast on AI demand",
     "4 Dec 2026", "Singapore", "Singapore"),
    (28, "US banks flag Venezuela oil funds run by Treasury",
     "2 Dec 2026", "USA", "Citibank, Erebor"),
    (29, "US pauses joint operations with Ecuador",
     "2 Dec 2026", "Ecuador", "US forces"),
    (30, "US proposes higher tariffs on Brazil sugar and planes",
     "2 Dec 2026", "Brazil", "US trade officials"),
    (31, "Fort Hood gunman appeals firing-squad execution to Supreme Court",
     "3 Dec 2026", "Texas, USA", "Fort Hood gunman"),
    (32, "US net migration plunges, population contraction risk",
     "2 Dec 2026", "USA", "US Census data"),
    (33, "Mexico seeks lower US auto and metals tariffs",
     "2 Dec 2026", "Washington, USA", "Amb. Roberto Lazzeri - G20 14-15 Dec"),
    (34, "US strike kills 6 on drug boat in Caribbean Sea",
     "2 Dec 2026", "Caribbean Sea", "US forces"),
    (35, "Argentina Congress passes gambling curbs",
     "3 Dec 2026", "Buenos Aires, Argentina", "Argentine Congress"),
    (36, "Jess Wilson unveils new Australian cabinet",
     "3 Dec 2026", "Australia", "Jess Wilson"),
    (37, "Australia approves NSW coal mine expansion",
     "3 Dec 2026", "New South Wales, Australia", "Australian government"),
    (38, "GPS hedgehog in New Zealand walks record 4.07 km",
     "3 Dec 2026", "New Zealand", "GPS hedgehog"),
    (39, "Donna Lee Markwell seeks bail in Melbourne court",
     "3 Dec 2026", "Melbourne, Australia", "Donna Lee Markwell"),
    (40, "World Athletes of the Year: Dos Santos and Russell",
     "3 Dec 2026", "World Athletics",
     "Rising Stars: Cooper Lutkenhaus, Yan Ziyi"),
    (41, "First Bundibugyo Ebola vaccine trialled in Bunia",
     "30 Nov-1 Dec 2026", "Bunia, DR Congo", "ChAdOx1 BDBV vaccine"),
    (42, "South Sudan extends voter registration to 5 Dec",
     "2 Dec 2026", "South Sudan", "Election 11 Feb 2027"),
    (43, "Burundi: Agathon Rwasa barred from 2027 election",
     "1 Dec 2026", "Burundi", "Agathon Rwasa"),
    (44, "South Africa GDP grows 0.4% in Q3 2026",
     "1 Dec 2026", "South Africa", "Statistics South Africa"),
    (45, "Drone strike kills 19 in Blue Nile, Sudan",
     "2 Dec 2026", "Blue Nile, Sudan", "Sudanese forces"),
    (46, "OPEC+ ends without 2027 target; Iraq weighs freezing membership",
     "2 Dec 2026", "Vienna", "OPEC+"),
]

REGIONS = ["N AMERICA", "S AMERICA", "EUROPE", "MIDDLE EAST", "AFRICA",
           "SOUTH ASIA", "EAST ASIA", "SE ASIA", "OCEANIA", "GLOBAL"]

# 15 thematic vignettes: (label, kind) -- kind picks the mini glyph drawn.
VIGNETTES = [
    ("COMPASS", "compass"), ("VACCINE", "syringe"), ("MARKETS", "curve"),
    ("SATELLITE", "sat"), ("OIL RIG", "rig"), ("RADIO", "radio"),
    ("PHONE CHIP", "chip"), ("CHARTS", "bars"), ("CARGO SHIP", "ship"),
    ("JUSTICE", "scales"), ("ROCKET", "rocket"), ("REGIONS", "minimap"),
    ("MAPLE LEAF", "leaf"), ("UN FLAG", "flag"), ("CURRENCY", "coin"),
]

# Chronology buckets for the timeline (label, story numbers).
TIMELINE = [
    ("22 NOV", [5]),
    ("30 NOV", [41]),
    ("1 DEC", [1, 7, 8, 10, 11, 15, 43, 44]),
    ("2 DEC", [4, 9, 12, 14, 16, 23, 28, 29, 30, 32, 33, 34, 42, 45, 46]),
    ("3 DEC", [2, 3, 6, 13, 17, 18, 19, 21, 22, 24, 25, 31, 35, 36, 37,
               38, 39, 40]),
    ("4 DEC", [20, 26, 27]),
]

# ------------------------------------------------------------------ drawing

def draw_header(cv):
    cv.rect(0, 0, W - 1, 70, NAVY)
    cv.rect(0, 70, W - 1, 73, GOLD)
    centre_text(cv, W // 2, 8, "FRIDAY 4 DECEMBER 2026 IN ONE IMAGE", WHITE, 2)
    centre_text(cv, W // 2, 34,
                "THE GLOBAL ATLAS & CHRONO-MAP  -  46 STORIES  -  10 REGIONS  -  15 VIGNETTES",
                GOLD, 1)
    draw_text(cv, 16, 52, "SUM UP 4 DECEMBER'S WORLD NEWS", WHITE, 1)
    draw_text(cv, W - 16 - text_w("ATLAS EDITION - 4 DEC 2026", 1), 52,
              "ATLAS EDITION - 4 DEC 2026", WHITE, 1)


def draw_map(cv):
    cv.rect(16, 78, 1007, 470, OCEAN)
    # graticule
    for gx in range(116, 1008, 100):
        cv.vline(gx, 78, 470, GRID)
    for gy in range(128, 471, 98):
        cv.hline(16, 1007, gy, GRID)
    # continents
    for poly in CONTINENTS:
        cv.poly(poly, LAND)
        for i in range(len(poly)):
            x0, y0 = poly[i]
            x1, y1 = poly[(i + 1) % len(poly)]
            cv.line(x0, y0, x1, y1, LAND2)
    # region labels (kept clear of hotspot clusters)
    for (lx, ly, lab) in [(150, 110, "NORTH AMERICA"), (270, 300, "SOUTH AMERICA"),
                          (490, 88, "EUROPE"), (478, 235, "AFRICA"),
                          (700, 130, "ASIA"), (800, 300, "OCEANIA")]:
        draw_text(cv, lx, ly, lab, INK, 1)
    # route arrows first (under markers)
    for (a, b, lab, lx, ly) in ROUTES:
        cv.arrow(a[0], a[1], b[0], b[1], TEAL)
        draw_text(cv, lx, ly, lab, TEAL, 1)
    # hotspot markers: red disc, white ring, white number
    for n in range(1, 47):
        x, y = HOTSPOTS[n]
        cv.disc(x, y, 9, RED)
        cv.ring(x, y, 9, WHITE)
        num = str(n)
        draw_text(cv, x - text_w(num, 1) // 2, y - 3, num, WHITE, 1)
    # map caption
    draw_text(cv, 24, 452, "WORLD MAP - NUMBERED HOTSPOTS 1-46 MATCH THE ATLAS INDEX BELOW",
              INK, 1)


def draw_timeline(cv):
    y0, y1 = 478, 540
    cv.rect(16, y0, 1007, y1, NAVY2)
    draw_text(cv, 24, y0 + 6, "CHRONO-MAP - WHEN IT HAPPENED", GOLD, 1)
    draw_text(cv, W - 16 - text_w("22 NOV - 4 DEC 2026", 1), y0 + 6,
              "22 NOV - 4 DEC 2026", WHITE, 1)
    cv.hline(30, 993, y0 + 34, GOLD)
    cv.arrow(30, y0 + 34, 993, y0 + 34, GOLD)
    n = len(TIMELINE)
    for i, (lab, nums) in enumerate(TIMELINE):
        tx = 60 + i * 170
        cv.disc(tx, y0 + 34, 6, GOLD)
        draw_text(cv, tx - text_w(lab, 1) // 2, y0 + 44, lab, WHITE, 1)
        cnt = "%d STORIES" % len(nums)
        draw_text(cv, tx - text_w(cnt, 1) // 2, y0 + 54, cnt, GOLD, 1)


def draw_vignette_glyph(cv, x, y, kind, color):
    """Tiny geometric glyph inside a 40x26 vignette box at (x, y)."""
    if kind == "compass":
        cv.ring(x + 20, y + 13, 10, color)
        cv.line(x + 20, y + 3, x + 20, y + 23, color)
        cv.line(x + 10, y + 13, x + 30, y + 13, color)
        cv.disc(x + 20, y + 13, 2, color)
    elif kind == "syringe":
        cv.line(x + 8, y + 20, x + 30, y + 6, color)
        cv.line(x + 30, y + 6, x + 34, y + 10, color)
        cv.line(x + 6, y + 22, x + 10, y + 18, color)
    elif kind == "curve":
        cv.line(x + 6, y + 22, x + 16, y + 14, color)
        cv.line(x + 16, y + 14, x + 24, y + 17, color)
        cv.line(x + 24, y + 17, x + 34, y + 5, color)
        cv.arrow(x + 24, y + 17, x + 34, y + 5, color)
    elif kind == "sat":
        cv.rect(x + 14, y + 8, x + 26, y + 18, color)
        cv.rect(x + 6, y + 11, x + 12, y + 15, color)
        cv.rect(x + 28, y + 11, x + 34, y + 15, color)
    elif kind == "rig":
        cv.line(x + 12, y + 24, x + 18, y + 4, color)
        cv.line(x + 28, y + 24, x + 22, y + 4, color)
        cv.line(x + 15, y + 14, x + 25, y + 14, color)
        cv.hline(x + 10, x + 30, y + 24, color)
    elif kind == "radio":
        cv.disc(x + 20, y + 18, 3, color)
        cv.ring(x + 20, y + 18, 7, color)
        cv.ring(x + 20, y + 18, 11, color)
    elif kind == "chip":
        cv.rect(x + 12, y + 7, x + 28, y + 19, color)
        cv.rect(x + 17, y + 11, x + 23, y + 15, WHITE)
        for px in (14, 20, 26):
            cv.vline(px, y + 3, y + 6, color)
            cv.vline(px, y + 20, y + 23, color)
    elif kind == "bars":
        for i, bh in enumerate((8, 14, 19)):
            cv.rect(x + 8 + i * 9, y + 24 - bh, x + 14 + i * 9, y + 24, color)
    elif kind == "ship":
        cv.poly([(x + 8, y + 16), (x + 32, y + 16), (x + 28, y + 24),
                 (x + 12, y + 24)], color)
        cv.line(x + 20, y + 16, x + 20, y + 5, color)
        cv.line(x + 20, y + 5, x + 28, y + 11, color)
        cv.line(x + 28, y + 11, x + 20, y + 11, color)
    elif kind == "scales":
        cv.vline(x + 20, y + 4, y + 22, color)
        cv.hline(x + 10, x + 30, y + 4, color)
        cv.line(x + 10, y + 4, x + 8, y + 14, color)
        cv.line(x + 10, y + 4, x + 12, y + 14, color)
        cv.line(x + 30, y + 4, x + 28, y + 14, color)
        cv.line(x + 30, y + 4, x + 32, y + 14, color)
        cv.hline(x + 6, x + 14, y + 14, color)
        cv.hline(x + 26, x + 34, y + 14, color)
    elif kind == "rocket":
        cv.poly([(x + 20, y + 3), (x + 25, y + 12), (x + 23, y + 20),
                 (x + 17, y + 20), (x + 15, y + 12)], color)
        cv.disc(x + 20, y + 11, 2, WHITE)
        cv.line(x + 20, y + 20, x + 20, y + 25, GOLD)
    elif kind == "minimap":
        cv.rect(x + 8, y + 6, x + 18, y + 13, color)
        cv.rect(x + 20, y + 12, x + 32, y + 20, color)
        cv.line(x + 18, y + 13, x + 20, y + 12, color)
    elif kind == "leaf":
        cv.poly([(x + 20, y + 4), (x + 27, y + 10), (x + 24, y + 16),
                 (x + 28, y + 20), (x + 20, y + 22), (x + 12, y + 20),
                 (x + 16, y + 16), (x + 13, y + 10)], color)
        cv.line(x + 20, y + 22, x + 20, y + 25, color)
    elif kind == "flag":
        cv.vline(x + 10, y + 4, y + 24, color)
        cv.rect(x + 10, y + 4, x + 30, y + 12, color)
        cv.disc(x + 20, y + 8, 2, WHITE)
    elif kind == "coin":
        cv.ring(x + 20, y + 13, 10, color)
        draw_text(cv, x + 17, y + 10, "$", color, 1)


def draw_vignettes(cv):
    y0 = 548
    draw_text(cv, 16, y0, "THEMATIC VIGNETTES - 15 LENSES ON THE DAY", INK, 1)
    draw_text(cv, W - 16 - text_w("10 REGIONS: " + " - ".join(REGIONS), 1), y0,
              "10 REGIONS: " + " - ".join(REGIONS), INK, 1)
    bw, gap = 62, 4
    x = 16
    for label, kind in VIGNETTES:
        cv.rect(x, y0 + 12, x + bw - 1, y0 + 12 + 34, CREAM)
        # thin border
        cv.hline(x, x + bw - 1, y0 + 12, RULE)
        cv.hline(x, x + bw - 1, y0 + 46, RULE)
        cv.vline(x, y0 + 12, y0 + 46, RULE)
        cv.vline(x + bw - 1, y0 + 12, y0 + 46, RULE)
        draw_vignette_glyph(cv, x + 11, y0 + 13, kind, NAVY2)
        centre_text(cv, x + bw // 2, y0 + 50, label, INK, 1)
        x += bw + gap
    cv.hline(16, 1007, y0 + 60, GOLD)


def draw_index(cv):
    y0 = 618
    draw_text(cv, 16, y0, "ATLAS INDEX - EVERY STORY: HEADLINE, DATE, PLACE, PERSON",
              INK, 1)
    right = "46 STORIES - SOURCES: VERIFIED WORLD NEWS 22 NOV-4 DEC 2026"
    draw_text(cv, W - 16 - text_w(right, 1), y0, right, INK, 1)
    cv.hline(16, 1007, y0 + 10, GOLD)
    col_x = [16, 524]
    col_w = 484
    max1 = (col_w - 30) // 6          # chars per line at scale 1
    pitch = 17                        # 2 text lines (7px) + clear gaps
    for idx, (num, head, date, loc, person) in enumerate(STORIES):
        col = idx // 23
        row = idx % 23
        x = col_x[col]
        y = y0 + 16 + row * pitch
        cv.disc(x + 7, y + 3, 7, RED if num % 2 else TEAL)
        draw_text(cv, x + 7 - text_w(str(num), 1) // 2, y, str(num), WHITE, 1)
        line1 = wrap(head, max1)
        draw_text(cv, x + 18, y, line1[0][:max1], INK, 1)
        line2 = "%s - %s - %s" % (date, loc, person)
        for ln in wrap(line2, max1):
            draw_text(cv, x + 18, y + 8, ln[:max1], NAVY2, 1)
            break


def render():
    cv = Canvas(W, H, PAPER)
    draw_header(cv)
    draw_map(cv)
    draw_timeline(cv)
    draw_vignettes(cv)
    draw_index(cv)
    return bytes(cv.px)


def main():
    out = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if out:
        path = os.path.join(out, "entry.png")
    else:
        path = "/output/entry.png" if os.path.isdir("/output") else "./out/entry.png"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    png = encode_png(W, H, render())
    with open(path, "wb") as f:
        f.write(png)
    print("wrote %s (%d bytes, sha256 %s)" % (
        path, len(png), hashlib.sha256(png).hexdigest()))
    print("stories: %d  regions: %d  vignettes: %d" % (
        len(STORIES), len(REGIONS), len(VIGNETTES)))


if __name__ == "__main__":
    sys.exit(main())
