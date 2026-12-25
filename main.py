#!/usr/bin/env python3
"""One Image: Dog Pretending It Never Touched the Sofa Cushion.

Pure-stdlib deterministic renderer: a proud golden retriever with a crooked
halo, sitting bolt upright in a sea of exploded sofa-cushion fluff, eyes
sliding sideways, insisting nothing happened. Drawn at 2x and box-downsampled
to a 1024x1024 PNG with a hand-written encoder (struct + zlib only).
"""
import math
import os
import struct
import zlib

S = 2                      # supersampling factor
W = H = 1024 * S
buf = bytearray(W * H * 3)


def C(h):
    return (int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16))


# palette
INK = C("#4A2C14")
WALL_T, WALL_B = C("#F6E3C2"), C("#EFD3A8")
FLOOR_T, FLOOR_B = C("#B97F4E"), C("#8F5C33")
RUG, RUG_RING = C("#C8553D"), C("#A63E2A")
SOFA, SOFA_D, SOFA_L = C("#2E7D7B"), C("#1F5C5A"), C("#3E9996")
GOLD, GOLD_D, GOLD_XD = C("#EFA63C"), C("#D98A28"), C("#B96F1B")
CREAM, CREAM_D = C("#FBE3B4"), C("#F3CE8F")
NOSE, EYE = C("#3A2418"), C("#2B1A10")
FLUFF, FLUFF_SH, FLUFF_LN = C("#FFFFFF"), C("#DCE6EE"), C("#B9CBD9")
HALO, HALO_D = C("#FFD94D"), C("#E0A81E")
PINK = C("#F2A0A0")


def px(x, y, col):
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        buf[i], buf[i + 1], buf[i + 2] = col


def hline(x0, x1, y, col):
    x0, x1 = max(0, x0), min(W - 1, x1)
    if x1 < x0 or not (0 <= y < H):
        return
    i = (y * W + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def rect(x, y, w, h, col):
    for yy in range(int(y * S), int((y + h) * S)):
        hline(int(x * S), int((x + w) * S) - 1, yy, col)


def ellipse(cx, cy, rx, ry, col, outline=None, ow=5):
    if outline is not None:
        ellipse(cx, cy, rx + ow, ry + ow, outline)
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    for yy in range(int(cy - ry), int(cy + ry) + 1):
        t = (yy - cy) / ry
        if abs(t) > 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        hline(int(cx - dx), int(cx + dx), yy, col)


def rrect(x, y, w, h, r, col, outline=None, ow=5):
    if outline is not None:
        rrect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow, outline)
    x0, y0, x1, y1, rr = x * S, y * S, (x + w) * S, (y + h) * S, r * S
    for yy in range(int(y0), int(y1)):
        cy = min(max(yy, y0 + rr), y1 - rr)
        dy = yy - cy
        inset = rr - math.sqrt(max(0.0, rr * rr - dy * dy)) if abs(dy) < rr else 0
        hline(int(x0 + inset), int(x1 - inset) - 1, yy, col)


def poly(pts, col):
    pts = [(x * S, y * S) for x, y in pts]
    ys = [p[1] for p in pts]
    for yy in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            hline(int(xs[i]), int(xs[i + 1]), yy, col)


def line(p1, p2, w, col):
    x1, y1 = p1[0] * S, p1[1] * S
    x2, y2 = p2[0] * S, p2[1] * S
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 2))
    r = w * S / 2
    for i in range(steps + 1):
        t = i / steps
        cx, cy = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        for yy in range(int(cy - r), int(cy + r) + 1):
            dx = math.sqrt(max(0.0, r * r - (yy - cy) ** 2))
            hline(int(cx - dx), int(cx + dx), yy, col)


def arc(cx, cy, rx, ry, a0, a1, w, col):
    steps = 90
    prev = None
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
        if prev:
            line(prev, p, w, col)
        prev = p


def rot_rect(cx, cy, w, h, deg, col, outline=None, ow=5):
    if outline is not None:
        rot_rect(cx, cy, w + 2 * ow, h + 2 * ow, deg, outline)
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for dx, dy in ((-w/2, -h/2), (w/2, -h/2), (w/2, h/2), (-w/2, h/2)):
        pts.append((cx + dx * ca - dy * sa, cy + dx * sa + dy * ca))
    poly(pts, col)


def puff(cx, cy, r, shadow=True):
    """A cloud of cushion stuffing: overlapping white lobes, soft shadow."""
    lobes = [(0, 0, 1.0), (-0.62, 0.18, 0.72), (0.62, 0.16, 0.75),
             (-0.34, -0.42, 0.68), (0.36, -0.40, 0.66), (0, 0.34, 0.8)]
    if shadow:
        for dx, dy, k in lobes:
            ellipse(cx + dx * r, cy + dy * r + r * 0.16, r * k, r * k * 0.82, FLUFF_SH)
    for dx, dy, k in lobes:
        ellipse(cx + dx * r, cy + dy * r, r * k, r * k * 0.82, FLUFF)
    # asymmetric fibre swirls (never a matching pair, so no sleepy faces)
    arc(cx - r * 0.34, cy - r * 0.10, r * 0.40, r * 0.28, 35, 165,
        max(2.5, r * 0.07), FLUFF_LN)
    arc(cx + r * 0.30, cy + r * 0.30, r * 0.46, r * 0.26, 200, 320,
        max(2.5, r * 0.07), FLUFF_LN)
    arc(cx + r * 0.52, cy - r * 0.34, r * 0.24, r * 0.16, 60, 190,
        max(2.0, r * 0.06), FLUFF_LN)


def sparkle(cx, cy, r, col):
    poly([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
           (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
           (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
           (cx - r * 0.22, cy - r * 0.22)], col)


def grad(y0, y1, top, bot):
    for yy in range(int(y0 * S), int(y1 * S)):
        t = (yy / S - y0) / max(1, (y1 - y0))
        col = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        hline(0, W - 1, yy, col)


def scene():
    # ---- room ----
    grad(0, 700, WALL_T, WALL_B)
    grad(700, 1024, FLOOR_T, FLOOR_B)
    rect(0, 682, 1024, 20, C("#D9B98A"))                    # baseboard
    for i, y in enumerate((748, 812, 884, 962)):            # floor boards
        rect(0, y, 1024, 4, C("#7A4E2A"))
    for x, y in ((180, 700), (620, 748), (330, 812), (820, 884), (120, 962)):
        rect(x, y, 4, 62, C("#7A4E2A"))
    # crooked picture frame, knocked askew by the explosion
    rot_rect(148, 168, 196, 150, -9, C("#8A5A30"), INK, 4)
    rot_rect(148, 168, 164, 118, -9, C("#BFE0E8"))
    ellipse(112, 140, 26, 26, C("#FFD94D"))
    poly([(78, 214), (140, 150), (186, 214)], C("#7FB069"))
    poly([(140, 214), (196, 162), (232, 214)], C("#5E9455"))
    # small wall clock, also crooked
    ellipse(884, 150, 62, 62, C("#FFF6E3"), INK, 6)
    line((884, 150), (884, 108), 7, INK)
    line((884, 150), (916, 164), 7, INK)
    ellipse(884, 150, 8, 8, C("#C8553D"))
    # rug
    ellipse(512, 902, 470, 118, RUG_RING)
    ellipse(512, 898, 438, 104, RUG)
    ellipse(512, 898, 360, 80, C("#D4694F"))

    # ---- sofa ----
    rrect(96, 330, 832, 330, 46, SOFA_D, INK, 6)            # back
    rrect(126, 356, 368, 250, 36, SOFA)                     # back cushions
    rrect(530, 356, 368, 250, 36, SOFA)
    for x in (200, 310, 420, 604, 714, 824):                # tuft buttons
        ellipse(x, 470, 9, 9, SOFA_D)
    rrect(70, 470, 150, 300, 52, SOFA, INK, 6)              # arms
    rrect(804, 470, 150, 300, 52, SOFA, INK, 6)
    ellipse(145, 492, 62, 40, SOFA_L)
    ellipse(879, 492, 62, 40, SOFA_L)
    rrect(196, 596, 632, 150, 30, SOFA_D, INK, 6)           # seat base
    rot_rect(352, 640, 300, 108, -3, SOFA_L, INK, 5)        # intact cushion
    rot_rect(682, 648, 300, 108, 7, SOFA_L, INK, 5)         # doomed cushion
    # jagged rip in the right cushion, dark hollow inside
    poly([(596, 612), (648, 592), (676, 626), (724, 600), (752, 640),
          (800, 622), (788, 676), (728, 660), (700, 696), (648, 664),
          (606, 690), (618, 646)], C("#123B3A"))
    poly([(596, 612), (648, 592), (676, 626), (640, 640), (606, 690),
          (618, 646)], SOFA_D)                              # torn flap
    # stuffing bursting out of the rip (kept clear of the hole's jagged edge)
    puff(748, 584, 56)
    puff(812, 540, 44)
    puff(640, 540, 38)
    for tx, ty in ((612, 606), (668, 600), (726, 606), (782, 628)):
        poly([(tx, ty), (tx + 16, ty - 20), (tx + 30, ty + 2)], FLUFF)
    puff(268, 588, 40)                                      # stray on left seat
    # sofa feet
    rect(150, 762, 34, 42, C("#5E3B1E"))
    rect(840, 762, 34, 42, C("#5E3B1E"))

    # ---- airborne fluff + motion of the explosion ----
    for cx, cy, r in ((150, 392, 34), (250, 300, 26), (862, 356, 38),
                      (780, 252, 28), (196, 540, 30), (896, 540, 32),
                      (330, 196, 22), (700, 170, 24)):
        puff(cx, cy, r)
    for cx, cy in ((420, 250), (610, 300), (120, 660), (920, 680), (512, 130)):
        sparkle(cx, cy, 15, C("#E8B34B"))

    # ---- the dog: sitting bolt upright, chest out, pure innocence ----
    # tail sweeping out to the right, fluffy tip
    arc(660, 850, 150, 74, -30, 95, 46, GOLD_D)
    arc(660, 850, 150, 74, -30, 95, 30, GOLD)
    puff(806, 796, 30)                                      # fluff on tail tip
    # haunches
    ellipse(512, 796, 216, 150, GOLD, INK, 6)
    ellipse(356, 836, 92, 104, GOLD_D, INK, 5)              # hind legs
    ellipse(668, 836, 92, 104, GOLD_D, INK, 5)
    ellipse(330, 934, 78, 34, GOLD, INK, 5)                 # hind paws splayed
    ellipse(694, 934, 78, 34, GOLD, INK, 5)
    for x in (300, 336, 664, 700):
        line((x, 916), (x, 946), 5, GOLD_XD)
    # proud chest
    poly([(408, 520), (616, 520), (664, 850), (360, 850)], GOLD)
    ellipse(512, 640, 128, 168, CREAM)                      # cream bib
    for i, y in enumerate((560, 616, 672, 728)):            # chest fur zigzag
        poly([(452, y), (512, y + 34), (572, y), (572, y + 22),
              (512, y + 56), (452, y + 22)], CREAM_D if i % 2 else CREAM)
    # front legs, perfectly parallel, paws together like a statue
    rrect(428, 724, 62, 204, 28, GOLD, INK, 5)
    rrect(534, 724, 62, 204, 28, GOLD, INK, 5)
    ellipse(512, 716, 96, 66, CREAM)                        # bib over leg tops
    ellipse(459, 936, 52, 30, CREAM, INK, 5)
    ellipse(565, 936, 52, 30, CREAM, INK, 5)
    for x in (442, 476, 548, 582):
        line((x, 918), (x, 950), 5, GOLD_XD)
    # collar + tag
    arc(512, 520, 118, 62, 18, 162, 26, C("#C0392B"))
    ellipse(512, 592, 24, 24, HALO, HALO_D, 4)
    sparkle(512, 592, 12, C("#FFF3C4"))
    # ears: long floppy, darker, framing the face
    poly([(392, 268), (306, 330), (300, 520), (356, 586), (420, 540),
          (428, 380)], GOLD_D)
    poly([(632, 268), (718, 330), (724, 520), (668, 586), (604, 540),
          (596, 380)], GOLD_D)
    poly([(386, 320), (336, 380), (340, 520), (386, 540), (404, 420)], GOLD_XD)
    poly([(638, 320), (688, 380), (684, 520), (638, 540), (620, 420)], GOLD_XD)
    ellipse(362, 548, 52, 44, GOLD_D)                       # rounded ear tips
    ellipse(662, 548, 52, 44, GOLD_D)
    ellipse(366, 520, 30, 34, GOLD_XD)
    ellipse(658, 520, 30, 34, GOLD_XD)
    # head held high
    ellipse(512, 392, 176, 162, GOLD, INK, 6)
    ellipse(512, 300, 150, 92, C("#F5B84E"))                # forehead light
    # cheek fluff
    poly([(352, 430), (316, 500), (372, 520), (352, 566), (420, 540),
          (420, 450)], GOLD)
    poly([(672, 430), (708, 500), (652, 520), (672, 566), (604, 540),
          (604, 450)], GOLD)
    # muzzle
    ellipse(512, 486, 104, 78, CREAM, INK, 5)
    ellipse(512, 452, 46, 34, NOSE)                         # nose
    ellipse(496, 440, 15, 10, C("#7A5A48"))                 # nose shine
    line((512, 484), (512, 512), 6, INK)
    # tight, too-innocent little smile, slightly lopsided
    arc(484, 506, 30, 22, 15, 140, 7, INK)
    arc(544, 502, 30, 22, 40, 165, 7, INK)
    ellipse(452, 492, 26, 16, PINK)                         # blush
    ellipse(572, 492, 26, 16, PINK)
    # eyes: huge, glossy, sliding hard to the side — who, me?
    for cx in (436, 588):
        ellipse(cx, 384, 42, 50, C("#FFFFFF"), INK, 5)
        ellipse(cx - 17, 368, 24, 30, EYE)                  # pupils up-left
        ellipse(cx - 25, 356, 9, 11, C("#FFFFFF"))
        ellipse(cx - 8, 382, 5, 6, C("#FFFFFF"))
        arc(cx, 378, 44, 52, 195, 345, 9, INK)              # upper lid line
    # eyebrows raised to maximum innocence
    arc(436, 316, 52, 30, 195, 340, 11, GOLD_XD)
    arc(588, 310, 52, 30, 200, 345, 11, GOLD_XD)
    # a guilty tuft of fluff stuck on top of the head + one on the ear
    puff(512, 222, 40)
    puff(664, 420, 26)
    # crooked halo, knocked sideways by the blast
    for wdt, col, lift in ((15, HALO_D, 0), (11, HALO, -4)):
        prev = None
        for i in range(97):
            a = 2 * math.pi * i / 96
            ex, ey = 104 * math.cos(a), 30 * math.sin(a)
            ca, sa = math.cos(math.radians(-11)), math.sin(math.radians(-11))
            p = (512 + ex * ca - ey * sa, 168 + lift + ex * sa + ey * ca)
            if prev:
                line(prev, p, wdt, col)
            prev = p
    # one nervous sweat drop flying off — totally calm, obviously
    poly([(726, 286), (700, 340), (752, 340)], C("#7FC8E8"))
    ellipse(726, 344, 27, 24, C("#7FC8E8"))
    ellipse(716, 338, 8, 10, C("#DFF4FC"))
    sparkle(640, 138, 17, HALO)
    sparkle(392, 150, 13, HALO)

    # ---- foreground wreckage ----
    # the deflated cushion casing itself, flopped on the floor, guts out
    rot_rect(196, 806, 238, 104, -13, SOFA, INK, 5)
    poly([(118, 782), (168, 758), (196, 792), (238, 764), (262, 800),
          (300, 786), (282, 836), (224, 820), (196, 848), (150, 824),
          (112, 838), (132, 806)], C("#123B3A"))
    puff(214, 800, 52)
    puff(120, 846, 36)
    puff(196, 902, 78)
    puff(838, 906, 84)
    puff(512, 972, 62)
    puff(96, 800, 46)
    puff(936, 796, 48)
    puff(310, 962, 44)
    puff(724, 966, 46)
    # torn fabric scraps
    poly([(120, 952), (196, 930), (222, 972), (150, 990)], SOFA)
    poly([(806, 948), (884, 966), (856, 1000), (792, 986)], SOFA_D)
    poly([(238, 846), (292, 832), (300, 866), (252, 874)], SOFA_L)
    # loose fluff bits scattered everywhere
    for cx, cy, r in ((150, 730, 17), (880, 726, 19), (420, 978, 15),
                      (640, 884, 14), (262, 700, 13), (770, 700, 15),
                      (512, 846, 13), (96, 612, 14), (928, 616, 15)):
        puff(cx, cy, r, shadow=False)


def downsample():
    out = bytearray(1024 * 1024 * 3)
    for y in range(1024):
        r0 = (2 * y) * W * 3
        r1 = (2 * y + 1) * W * 3
        o = y * 1024 * 3
        for x in range(1024):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
    return out


def write_png(path, rgb):
    raw = bytearray()
    for y in range(1024):
        raw.append(0)
        raw += rgb[y * 1024 * 3:(y + 1) * 1024 * 3]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    scene()
    rgb = downsample()
    for d in ("/output", "out"):
        try:
            os.makedirs(d, exist_ok=True)
            n = write_png(os.path.join(d, "entry.png"), rgb)
            print(f"wrote {d}/entry.png ({n} bytes, 1024x1024)")
            return
        except OSError:
            continue
    raise SystemExit("no writable output directory")


if __name__ == "__main__":
    main()
