#!/usr/bin/env python3
"""Eight Arms, One Ramen Pot.

Pure-stdlib deterministic renderer: draws the scene on a 2x supersampled
canvas with scanline span fills, box-downsamples to 1024x1024 and encodes
the PNG by hand (zlib + struct). No Pillow, no randomness, no text.
"""
import math
import os
import struct
import zlib

S = 2            # supersample factor
W = H = 1024 * S


def C(hexs):
    return bytes((int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16)))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def _span(self, y, x0, x1, col):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0); x1 = min(W - 1, x1)
        if x1 < x0:
            return
        i = (y * W + x0) * 3
        n = x1 - x0 + 1
        self.px[i:i + n * 3] = col * n

    def rect(self, x, y, w, h, col):
        for yy in range(int(y * S), int((y + h) * S)):
            self._span(yy, int(x * S), int((x + w) * S) - 1, col)

    def vgrad(self, y0, y1, top, bot):
        for yy in range(int(y0 * S), int(y1 * S)):
            t = (yy / S - y0) / max(1.0, (y1 - y0))
            col = bytes(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self._span(yy, 0, W - 1, col)

    def ellipse(self, cx, cy, rx, ry, col):
        cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, int(cx - dx), int(cx + dx), col)

    def circle(self, cx, cy, r, col):
        self.ellipse(cx, cy, r, r, col)

    def poly(self, pts, col):
        p = [(x * S, y * S) for x, y in pts]
        ys = [q[1] for q in p]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(p)):
                x1, y1 = p[i]; x2, y2 = p[(i + 1) % len(p)]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, int(xs[i]), int(xs[i + 1]), col)

    def line(self, x1, y1, x2, y2, w, col):
        d = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(d / max(1.0, w * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, col)

    def curve(self, p0, p1, p2, w, col):
        steps = 90
        prev = None
        for i in range(steps + 1):
            t = i / steps
            x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
            y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
            if prev:
                self.line(prev[0], prev[1], x, y, w, col)
            prev = (x, y)

    def arc(self, cx, cy, rx, ry, a0, a1, w, col):
        steps = max(12, int(abs(a1 - a0) * max(rx, ry) / max(1.0, w * 0.4)))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            x, y = cx + rx * math.cos(a), cy + ry * math.sin(a)
            if prev:
                self.line(prev[0], prev[1], x, y, w, col)
            prev = (x, y)

    def ring(self, cx, cy, rx, ry, w, col):
        self.arc(cx, cy, rx, ry, 0, math.tau, w, col)

    def save(self, path):
        out = bytearray(1024 * 1024 * 3)
        src = self.px
        for y in range(1024):
            r0 = (2 * y) * W * 3
            r1 = (2 * y + 1) * W * 3
            o = y * 1024 * 3
            for x in range(1024):
                i0 = r0 + 6 * x; i1 = r1 + 6 * x; j = o + 3 * x
                out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
                out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
                out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
        raw = b"".join(b"\x00" + bytes(out[y * 3072:(y + 1) * 3072]) for y in range(1024))

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(raw, 9))
               + chunk(b"IEND", b""))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(png)
        return len(png)


INK = C("#2b2118")


OCTO = C("#e86a5e")
OCTO_D = C("#c94f43")
CREAM = C("#fff3dd")


def speckle(cv, seed, n, x0, x1, y0, y1, cols, rmax=4):
    s = seed
    for _ in range(n):
        s = (s * 1103515245 + 12345) & 0x7FFFFFFF
        x = x0 + (s % 10000) / 10000 * (x1 - x0)
        s = (s * 1103515245 + 12345) & 0x7FFFFFFF
        y = y0 + (s % 10000) / 10000 * (y1 - y0)
        s = (s * 1103515245 + 12345) & 0x7FFFFFFF
        cv.circle(x, y, 1.5 + (s % 100) / 100 * rmax, cols[s % len(cols)])


def arm(cv, p0, p1, p2, w=56):
    """One octopus arm: dark outline pass, body pass, cream suckers."""
    cv.curve(p0, p1, p2, w + 14, INK)
    cv.curve(p0, p1, p2, w, OCTO)
    cv.curve((p0[0], p0[1] - w * 0.22), (p1[0], p1[1] - w * 0.22),
             (p2[0], p2[1] - w * 0.22), w * 0.34, C("#f28a76"))
    for i in range(2, 9):
        t = i / 9
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        cv.circle(x, y + w * 0.30, 8.5 - t * 3, C("#ffd9c4"))
    cv.circle(p2[0], p2[1], w * 0.52, OCTO)
    cv.ring(p2[0], p2[1], w * 0.52, w * 0.52, 6, INK)


def steam(cv, x, y, h=90, col=None):
    col = col or C("#ffe8cf")
    for dx in (-26, 0, 26):
        cv.curve((x + dx, y), (x + dx - 18, y - h * 0.5), (x + dx + 6, y - h), 9, col)


def bowl(cv, cx, cy, r, body, broth=True):
    cv.ellipse(cx, cy, r, r * 0.34, INK)
    cv.ellipse(cx, cy - 4, r - 6, r * 0.34 - 5, C("#f7ead2"))
    if broth:
        cv.ellipse(cx, cy - 5, r - 18, r * 0.34 - 13, C("#e8a13c"))
        cv.arc(cx - r * 0.3, cy - 6, r * 0.34, r * 0.13, 0, math.tau, 6, C("#f7d774"))
        cv.circle(cx + r * 0.42, cy - 8, r * 0.16, C("#fff6e0"))      # egg half
        cv.circle(cx + r * 0.42, cy - 8, r * 0.08, C("#f59b23"))
        for dx in (-0.55, -0.38, -0.2):
            cv.circle(cx + r * dx, cy - 4, 7, C("#4d9b47"))           # scallion
    cv.poly([(cx - r, cy), (cx + r, cy), (cx + r * 0.62, cy + r * 0.72),
             (cx - r * 0.62, cy + r * 0.72)], body)
    cv.arc(cx, cy + r * 0.1, r * 0.92, r * 0.55, 0.25, math.pi - 0.25, 7, INK)
    cv.rect(cx - r * 0.4, cy + r * 0.72, r * 0.8, 12, body)


def lantern(cv, cx, cy, r, col):
    cv.line(cx, 0, cx, cy - r, 6, INK)
    cv.ellipse(cx, cy, r, r * 1.18, col)
    cv.ring(cx, cy, r, r * 1.18, 6, INK)
    for f in (-0.62, -0.3, 0, 0.3, 0.62):
        cv.arc(cx, cy, r * abs(f) + 4, r * 1.18, 0, math.tau, 4, INK)
    cv.ellipse(cx, cy, r * 0.45, r * 0.6, C("#ffd98a"))
    cv.rect(cx - 16, cy - r * 1.18 - 10, 32, 14, INK)
    cv.rect(cx - 16, cy + r * 1.18 - 4, 32, 14, INK)


def draw():
    cv = Canvas()
    # warm kitchen wall + wooden slats
    cv.vgrad(0, 760, C("#5a3423"), C("#7a4a2a"))
    for x in range(64, 1024, 128):
        cv.line(x, 0, x, 760, 6, C("#4a2a1a"))
    cv.rect(0, 150, 1024, 18, C("#4a2a1a"))
    # noren curtain strips behind the chef
    for i, x in enumerate(range(288, 720, 108)):
        cv.rect(x, 168, 96, 150, C("#274b63") if i % 2 else C("#31597a"))
    lantern(cv, 108, 118, 62, C("#d94f3d"))
    lantern(cv, 916, 118, 62, C("#e8a13c"))
    lantern(cv, 512, 74, 46, C("#d94f3d"))
    # shelf with jars (edges)
    cv.rect(24, 300, 150, 14, C("#3d2317"))
    for (jx, jc) in [(52, "#c96f3b"), (104, "#7d9b5a"), (150, "#b84a34")]:
        cv.rect(jx - 20, 252, 40, 50, C(jc)); cv.rect(jx - 22, 242, 44, 12, INK)
    cv.rect(850, 300, 150, 14, C("#3d2317"))
    for (jx, jc) in [(884, "#7d9b5a"), (936, "#c96f3b"), (978, "#31597a")]:
        cv.rect(jx - 20, 252, 40, 50, C(jc)); cv.rect(jx - 22, 242, 44, 12, INK)

    # counter (drawn before arms so arms work over it)
    cv.poly([(0, 742), (1024, 742), (1024, 800), (0, 800)], C("#a9743f"))
    cv.rect(0, 800, 1024, 224, C("#6e4525"))
    for x in range(0, 1024, 146):
        cv.line(x, 806, x, 1024, 7, C("#57351c"))
    cv.line(0, 800, 1024, 800, 10, INK)
    cv.line(0, 742, 1024, 742, 8, C("#c98d54"))

    # ===== eight arms, eight jobs (origins hide under the body) =====
    arm(cv, (368, 310), (216, 226), (212, 348))          # 1 noodle lift
    arm(cv, (332, 452), (158, 402), (152, 528))          # 2 kettle pour
    arm(cv, (692, 452), (856, 402), (862, 508))          # 7 egg plate
    arm(cv, (656, 310), (826, 220), (812, 324))          # 8 tea pour

    # ===== body + head =====
    cv.poly([(392, 560), (632, 560), (668, 756), (356, 756)], OCTO)
    cv.poly([(430, 586), (594, 586), (622, 756), (402, 756)], CREAM)   # apron
    cv.line(430, 586, 402, 756, 7, INK); cv.line(594, 586, 622, 756, 7, INK)
    cv.rect(462, 668, 100, 62, C("#f2dfba"))                            # apron pocket
    cv.line(462, 668, 562, 668, 6, INK)
    cv.ellipse(512, 392, 208, 216, OCTO)
    cv.ring(512, 392, 208, 216, 9, INK)
    cv.ellipse(448, 330, 120, 140, C("#f07f6d"))
    speckle(cv, 41, 46, 340, 690, 230, 560, [OCTO_D, C("#f28a76")], 7)
    # hachimaki: white band hugging the head, red disc, knot + tails attached
    cv.poly([(322, 318), (356, 238), (512, 196), (668, 238), (702, 318),
             (664, 348), (512, 306), (360, 348)], CREAM)
    cv.arc(512, 392, 208, 216, math.pi * 1.08, math.pi * 1.92, 9, INK)
    cv.curve((360, 348), (512, 306), (664, 348), 8, INK)
    cv.circle(512, 262, 34, C("#d94f3d"))
    cv.ring(512, 262, 34, 34, 6, INK)
    cv.circle(688, 300, 24, CREAM); cv.ring(688, 300, 24, 24, 6, INK)   # knot
    cv.poly([(700, 316), (758, 356), (726, 396), (684, 344)], CREAM)   # tails
    cv.poly([(684, 330), (716, 404), (676, 420), (662, 348)], C("#f2dfba"))
    cv.line(700, 316, 758, 356, 6, INK); cv.line(758, 356, 726, 396, 6, INK)
    # focused face
    cv.line(396, 398, 468, 420, 15, INK)
    cv.line(628, 398, 556, 420, 15, INK)
    for ex in (438, 586):
        cv.ellipse(ex, 452, 30, 36, C("#ffffff")); cv.ring(ex, 452, 30, 36, 6, INK)
        cv.circle(ex - 6, 460, 14, INK); cv.circle(ex - 11, 452, 5, C("#ffffff"))
    cv.ellipse(512, 540, 26, 20, C("#7a2e26"))                          # effort mouth
    cv.ellipse(512, 548, 16, 10, C("#d96a5e"))
    cv.circle(382, 512, 24, C("#f49a86")); cv.circle(642, 512, 24, C("#f49a86"))
    # sweat drops of a chef in the rush
    for (sx, sy) in [(318, 392), (706, 392)]:
        cv.poly([(sx, sy - 30), (sx + 18, sy + 12), (sx, sy + 28), (sx - 18, sy + 12)], C("#7fc4e8"))
        cv.circle(sx, sy + 12, 15, C("#7fc4e8"))

    # lower arms drawn in front of the body so all eight read clearly
    arm(cv, (604, 706), (694, 840), (768, 852))          # 5 service bell
    arm(cv, (652, 612), (782, 672), (842, 706))          # 6 serve bowl

    # ===== job 1: chopsticks lifting noodles over a bowl =====
    bowl(cv, 162, 512, 104, C("#274b63"))
    for i in range(9):
        x = 196 + i * 7
        cv.curve((x, 356), (x - 14 + (i % 3) * 12, 430), (x - 26, 506), 7, C("#f7d774"))
    cv.line(212, 348, 316, 268, 11, C("#8a5a33"))
    cv.line(228, 366, 332, 292, 11, C("#6e4525"))
    steam(cv, 120, 486, 70)
    # ===== job 2: kettle pouring broth into a waiting bowl =====
    bowl(cv, 300, 682, 74, C("#b84a34"))
    cv.ellipse(152, 612, 72, 62, C("#3d4a56")); cv.ring(152, 612, 72, 62, 7, INK)
    cv.ellipse(152, 560, 34, 16, C("#2c363f"))
    cv.poly([(206, 580), (262, 622), (244, 648), (196, 624)], C("#3d4a56"))  # spout
    cv.arc(152, 566, 58, 44, math.pi, math.tau, 12, INK)                     # handle
    cv.curve((252, 634), (272, 656), (292, 668), 10, C("#e8a13c"))          # broth stream
    steam(cv, 300, 656, 56)
    # ===== job 3: big ramen pot, ladle stirring =====
    cv.ellipse(372, 806, 150, 44, INK)
    cv.ellipse(372, 800, 142, 40, C("#e8a13c"))
    cv.arc(330, 798, 74, 22, 0, math.tau, 8, C("#f7d774"))
    cv.arc(420, 804, 52, 16, 0, math.tau, 7, C("#c97e22"))
    cv.poly([(226, 806), (518, 806), (486, 952), (258, 952)], C("#46586a"))
    cv.line(226, 806, 258, 952, 9, INK); cv.line(518, 806, 486, 952, 9, INK)
    cv.rect(258, 940, 228, 16, C("#2c363f"))
    cv.circle(222, 852, 20, C("#2c363f")); cv.circle(522, 852, 20, C("#2c363f"))
    cv.line(322, 712, 392, 796, 13, C("#8a5a33"))                            # ladle
    cv.ellipse(398, 800, 30, 15, C("#c9d4de")); cv.ring(398, 800, 30, 15, 5, INK)
    steam(cv, 372, 772, 104)
    # flames under the pot
    for fx in (300, 372, 444):
        cv.poly([(fx - 24, 1006), (fx, 952), (fx + 24, 1006)], C("#e86a2e"))
        cv.poly([(fx - 12, 1006), (fx, 972), (fx + 12, 1006)], C("#f7c65c"))
    # ===== job 4: big striped towel wiping the counter =====
    cv.poly([(150, 852), (300, 826), (348, 906), (196, 946)], C("#f7ead2"))
    for i in range(4):
        cv.line(168 + i * 8, 856 + i * 22, 318 + i * 6, 832 + i * 22, 13, C("#2e6f8e"))
    for a, b in [((150, 852), (300, 826)), ((300, 826), (348, 906)),
                 ((348, 906), (196, 946)), ((196, 946), (150, 852))]:
        cv.line(a[0], a[1], b[0], b[1], 7, INK)
    for r in (52, 78):
        cv.arc(252, 878, r, r * 0.5, math.pi * 1.15, math.pi * 1.75, 7, C("#ffd98a"))
    # stir + wipe arms on top of pot/towel so their grip reads
    arm(cv, (372, 612), (262, 676), (322, 712))          # 3 stir the pot
    cv.line(322, 712, 392, 796, 13, C("#8a5a33"))
    arm(cv, (420, 706), (318, 852), (238, 884))          # 4 wipe counter

    # ===== job 5: big yellow service bell, arm pressing it =====
    cv.ellipse(812, 924, 96, 22, C("#57351c"))
    cv.arc(812, 918, 82, 78, math.pi, math.tau, 10, INK)
    cv.poly([(730, 918), (812, 838), (894, 918)], C("#f7c65c"))
    cv.ellipse(812, 884, 82, 52, C("#f7c65c"))
    cv.ellipse(782, 862, 34, 24, C("#ffe08a"))
    cv.rect(722, 910, 180, 20, C("#d99a26"))
    cv.line(722, 910, 902, 910, 7, INK); cv.line(722, 930, 902, 930, 7, INK)
    cv.circle(812, 836, 17, C("#d99a26")); cv.ring(812, 836, 17, 17, 6, INK)
    for a in (-0.9, -0.45, 0, 0.45, 0.9):                                    # ring! motion ticks
        cv.line(812 + 104 * math.sin(a), 862 - 74 * math.cos(a),
                812 + 128 * math.sin(a), 862 - 96 * math.cos(a), 8, C("#ffd98a"))
    # ===== job 6: serving a steaming bowl =====
    bowl(cv, 856, 668, 98, C("#b84a34"))
    steam(cv, 856, 640, 84)
    # ===== job 7: plate of halved eggs =====
    cv.ellipse(868, 540, 96, 30, C("#f7ead2")); cv.ring(868, 540, 96, 30, 7, INK)
    cv.ellipse(868, 534, 74, 21, C("#e8d9bc"))
    for (ex, ey) in [(816, 522), (868, 510), (920, 522)]:
        cv.ellipse(ex, ey, 30, 24, C("#fff6e0")); cv.ring(ex, ey, 30, 24, 5, INK)
        cv.circle(ex, ey, 13, C("#f59b23"))
    # ===== job 8: teapot pouring tea into a cup =====
    cv.ellipse(736, 486, 44, 20, C("#f7ead2")); cv.ring(736, 486, 44, 20, 6, INK)
    cv.ellipse(736, 484, 34, 14, C("#b8762e"))
    cv.poly([(700, 486), (772, 486), (758, 532), (714, 532)], C("#31597a"))
    cv.ellipse(838, 392, 66, 54, C("#7d9b5a")); cv.ring(838, 392, 66, 54, 7, INK)
    cv.ellipse(838, 346, 30, 14, C("#5d7a42")); cv.circle(838, 334, 11, INK)
    cv.poly([(782, 372), (736, 428), (756, 448), (794, 408)], C("#7d9b5a"))  # spout
    cv.arc(902, 392, 30, 38, -1.2, 1.2, 12, C("#5d7a42"))                    # handle
    cv.curve((746, 438), (742, 460), (738, 478), 9, C("#d99a4a"))           # tea stream
    steam(cv, 736, 470, 44)
    return cv


if __name__ == "__main__":
    n = draw().save(os.environ.get("ENTRY_OUT", "/output/entry.png"))
    print("wrote", n, "bytes")
