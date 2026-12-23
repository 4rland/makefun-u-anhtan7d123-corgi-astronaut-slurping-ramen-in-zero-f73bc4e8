#!/usr/bin/env python3
"""Corgi astronaut slurping ramen in zero gravity.

Pure-stdlib PNG renderer (zlib + struct). Draws one 1024x1024 picture:
a cheerful corgi in a tiny spacesuit floats beside a big window over
Earth while one runaway noodle loops right around its helmet on its way
from the ramen cup to the corgi's mouth.
"""
import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
W = H = 1024
CW = W * SS                 # canvas size in device pixels

# palette
INK = (24, 32, 52)
WALL_TOP = (31, 62, 96)
WALL_BOT = (13, 30, 52)
PANEL = (38, 76, 112)
METAL = (168, 182, 198)
METAL_D = (104, 122, 142)
SPACE = (7, 14, 34)
EARTH = (36, 116, 214)
EARTH_D = (22, 78, 168)
LAND = (64, 176, 96)
LAND_D = (42, 138, 78)
CLOUD = (244, 250, 255)
ORANGE = (232, 138, 58)
ORANGE_D = (198, 102, 34)
CREAM = (255, 243, 224)
PINK = (244, 150, 160)
TONGUE = (238, 104, 128)
SUIT = (244, 247, 250)
SUIT_SH = (203, 216, 230)
RED = (217, 58, 43)
RED_D = (168, 36, 28)
NOODLE = (247, 201, 72)
NOODLE_D = (222, 158, 40)
BROTH = (240, 164, 64)
BROWN = (146, 92, 48)
TEAL = (38, 178, 170)
YELLOW = (250, 204, 64)


class Canvas:
    def __init__(self):
        self.px = bytearray(CW * CW * 3)

    # -- low level -----------------------------------------------------
    def span(self, y, x0, x1, color, alpha=255, clip=None):
        """Fill device-pixel span [x0, x1] on row y."""
        if y < 0 or y >= CW:
            return
        if clip is not None:
            cx, cy, r = clip
            dy = y - cy
            if abs(dy) >= r:
                return
            half = math.sqrt(r * r - dy * dy)
            x0 = max(x0, int(cx - half))
            x1 = min(x1, int(cx + half))
        x0 = max(0, x0)
        x1 = min(CW - 1, x1)
        if x1 < x0:
            return
        base = (y * CW + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            a = alpha / 255.0
            ia = 1.0 - a
            r, g, b = color
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i] = int(r * a + px[i] * ia)
                px[i + 1] = int(g * a + px[i + 1] * ia)
                px[i + 2] = int(b * a + px[i + 2] * ia)

    # -- shapes (logical 1024 coords) ----------------------------------
    def rect(self, x, y, w, h, color, alpha=255, clip=None):
        c = None if clip is None else tuple(v * SS for v in clip)
        x0, x1 = int(x * SS), int((x + w) * SS) - 1
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x0, x1, color, alpha, c)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, clip=None):
        c = None if clip is None else tuple(v * SS for v in clip)
        cy_d, ry_d = cy * SS, ry * SS
        for yy in range(int(cy_d - ry_d), int(cy_d + ry_d) + 1):
            t = (yy - cy_d) / ry_d
            if abs(t) >= 1:
                continue
            half = rx * SS * math.sqrt(1 - t * t)
            self.span(yy, int(cx * SS - half), int(cx * SS + half),
                      color, alpha, c)

    def circle(self, cx, cy, r, color, alpha=255, clip=None):
        self.ellipse(cx, cy, r, r, color, alpha, clip)

    def polygon(self, pts, color, alpha=255, clip=None):
        c = None if clip is None else tuple(v * SS for v in clip)
        pts_d = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts_d]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            for i in range(len(pts_d)):
                x1, y1 = pts_d[i]
                x2, y2 = pts_d[(i + 1) % len(pts_d)]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    xs.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, int(xs[i]), int(xs[i + 1]), color, alpha, c)

    def line(self, x1, y1, x2, y2, width, color, alpha=255):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist / max(1.0, width * 0.4)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        width / 2, color, alpha)

    def path(self, pts, width, color, alpha=255):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color, alpha)

    def bezier(self, p0, p1, p2, p3, width, color, alpha=255):
        pts = []
        for i in range(41):
            t = i / 40
            mt = 1 - t
            x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
                 + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
            y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
                 + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
            pts.append((x, y))
        self.path(pts, width, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=255):
        steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 4))
        pts = []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        self.path(pts, width, color, alpha)

    def ring(self, cx, cy, r, width, color, alpha=255):
        self.arc(cx, cy, r, r, 0, math.tau, width, color, alpha)

    def outline_ellipse(self, cx, cy, rx, ry, color=INK, grow=5):
        self.ellipse(cx, cy, rx + grow, ry + grow, color)


# tiny 5x7 bitmap font, only the glyphs the picture needs
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."],
    "-": [".....", ".....", ".....", "#####", ".....", ".....", "....."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    " ": ["....."] * 7,
}


def text(cv, s, cx, cy, scale, color):
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    y = cy - 3.5 * scale
    for ch in s:
        glyph = FONT[ch]
        for row in range(7):
            for col in range(5):
                if glyph[row][col] == "#":
                    cv.rect(x + col * scale, y + row * scale, scale, scale,
                            color)
        x += 6 * scale


def draw(cv):
    # ---- cabin wall ---------------------------------------------------
    for yy in range(CW):
        t = yy / CW
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t)
                    for i in range(3))
        cv.span(yy, 0, CW - 1, col)
    # wall panels + rivets
    for x in (64, 512, 960):
        cv.line(x, 0, x, 1024, 3, PANEL)
    cv.line(0, 120, 1024, 120, 3, PANEL)
    cv.line(0, 920, 1024, 920, 3, PANEL)
    for x in range(40, 1024, 120):
        for y in (40, 984):
            cv.circle(x, y, 6, METAL_D)
            cv.circle(x - 2, y - 2, 2, METAL)
    # floor glow at the bottom
    cv.ellipse(512, 1120, 640, 190, TEAL, alpha=36)

    # ---- big round window with Earth ----------------------------------
    wx, wy = 735, 335
    cv.circle(wx, wy, 292, INK)
    cv.circle(wx, wy, 284, METAL)
    cv.circle(wx, wy, 262, METAL_D)
    cv.circle(wx, wy, 254, SPACE)
    clip = (wx, wy, 254)
    # stars in the window
    stars = [(560, 150), (640, 105), (730, 140), (850, 110), (940, 180),
             (520, 260), (905, 300), (600, 210), (815, 175), (955, 90),
             (690, 90), (565, 360)]
    for i, (sx, sy) in enumerate(stars):
        r = 3 + (i % 3)
        cv.circle(sx, sy, r, CLOUD, clip=clip)
        if i % 4 == 0:
            cv.line(sx - 12, sy, sx + 12, sy, 3, CLOUD)
            cv.line(sx, sy - 12, sx, sy + 12, 3, CLOUD)
    # Earth, low in the window so its curve reads at a glance
    ex, ey, er = 795, 455, 238
    cv.circle(ex, ey, er, EARTH, clip=clip)
    cv.circle(ex - 60, ey - 70, er - 40, (66, 150, 232), alpha=120,
              clip=clip)
    # continents: irregular landmasses, not plain blobs
    cv.polygon([(618, 318), (668, 272), (742, 262), (792, 300), (762, 348),
                (800, 392), (748, 438), (690, 420), (664, 470), (622, 428),
                (646, 372)], LAND, clip=clip)
    cv.polygon([(838, 268), (908, 248), (958, 292), (930, 344), (962, 402),
                (918, 462), (872, 420), (884, 356), (836, 322)],
               LAND_D, clip=clip)
    cv.polygon([(724, 492), (796, 468), (848, 502), (812, 548), (736, 540),
                (706, 516)], LAND, clip=clip)
    cv.circle(646, 500, 20, LAND_D, clip=clip)
    cv.circle(826, 420, 15, LAND, clip=clip)
    cv.ellipse(795, 240, 84, 20, CLOUD, alpha=150, clip=clip)  # polar cap
    # cloud swirls, thinner and broken up
    for (cx, cy, rx, ry, a0, a1) in [
            (690, 318, 96, 28, 3.6, 5.3), (892, 352, 104, 30, 3.5, 5.2),
            (762, 452, 122, 34, 3.7, 5.5), (664, 438, 66, 22, 3.6, 5.3),
            (902, 272, 72, 22, 3.6, 5.4), (720, 392, 58, 18, 3.8, 5.4)]:
        cv.arc(cx, cy, rx, ry, a0, a1, 12, CLOUD, alpha=215)
    # atmosphere rim + window shine
    cv.arc(ex, ey, er - 4, er - 4, math.pi * 1.02, math.pi * 1.72, 10,
           (140, 205, 255), alpha=200)
    cv.arc(wx, wy, 226, 226, math.pi * 1.1, math.pi * 1.36, 10, CLOUD,
           alpha=55)
    # window bolts
    for i in range(12):
        a = i * math.tau / 12 + 0.26
        bx, by = wx + 273 * math.cos(a), wy + 273 * math.sin(a)
        cv.circle(bx, by, 9, INK)
        cv.circle(bx, by, 6, METAL)
        cv.circle(bx - 2, by - 2, 2, CLOUD)

    # ---- floating clutter (kept light): packet, droplets --------------
    cv.polygon([(92, 128), (176, 104), (196, 172), (112, 198)], INK)
    cv.polygon([(98, 132), (172, 110), (190, 168), (116, 190)], YELLOW)
    cv.polygon([(98, 132), (172, 110), (178, 132), (104, 154)], RED)
    text(cv, "YUM!", 146, 162, 3, INK)
    for (dx, dy, dr) in [(905, 640, 13), (945, 720, 9), (880, 790, 11),
                         (150, 760, 10), (105, 660, 7), (620, 140, 8)]:
        cv.circle(dx, dy, dr, BROTH)
        cv.circle(dx - dr * 0.35, dy - dr * 0.35, dr * 0.32, CREAM)

    # ---- backpack ------------------------------------------------------
    cv.polygon([(138, 512), (248, 478), (286, 700), (168, 748)], INK)
    cv.polygon([(150, 520), (242, 492), (276, 692), (178, 736)], SUIT_SH)
    cv.rect(168, 544, 62, 96, TEAL)
    cv.circle(199, 576, 13, RED)
    cv.circle(199, 612, 13, YELLOW)
    cv.line(240, 500, 300, 430, 13, METAL_D)      # hose to helmet
    cv.line(240, 500, 300, 430, 7, METAL)

    # ---- legs, paddling in zero-g --------------------------------------
    # left leg kicked down-left, right leg bent up
    cv.line(330, 740, 272, 852, 74, INK)
    cv.line(330, 740, 272, 852, 62, SUIT)
    cv.line(330, 740, 272, 852, 62, SUIT_SH, alpha=90)
    cv.outline_ellipse(258, 872, 52, 34, grow=5)
    cv.ellipse(258, 872, 52, 34, RED)
    cv.ellipse(258, 884, 52, 20, RED_D)
    cv.line(478, 748, 578, 806, 74, INK)
    cv.line(478, 748, 578, 806, 62, SUIT)
    cv.outline_ellipse(606, 812, 54, 36, grow=5)
    cv.ellipse(606, 812, 54, 36, RED)
    cv.ellipse(606, 825, 54, 20, RED_D)
    # corgi tail stub poking out of the suit
    cv.circle(238, 716, 30, INK)
    cv.circle(238, 716, 25, ORANGE)
    cv.circle(228, 706, 11, CREAM)

    # ---- torso: tilted white suit --------------------------------------
    cv.outline_ellipse(405, 648, 178, 168, grow=6)
    cv.ellipse(405, 648, 178, 168, SUIT)
    cv.ellipse(470, 700, 130, 120, SUIT_SH, alpha=110)
    cv.ellipse(340, 575, 105, 80, CREAM, alpha=160)
    # belly / zipper / belt
    cv.arc(405, 640, 150, 140, 0.35, 2.75, 6, SUIT_SH)
    cv.line(405, 520, 405, 760, 7, METAL_D)
    cv.rect(272, 724, 266, 30, TEAL)
    cv.rect(272, 724, 266, 9, (24, 140, 134))
    cv.rect(382, 722, 46, 34, YELLOW)
    cv.rect(392, 730, 26, 18, INK)
    # chest control panel, low on the right so the arm clears it
    cv.polygon([(458, 632), (546, 644), (540, 718), (454, 708)], INK)
    cv.polygon([(464, 640), (538, 650), (533, 710), (461, 702)], METAL_D)
    cv.circle(488, 664, 12, RED)
    cv.circle(518, 668, 12, TEAL)
    cv.circle(490, 692, 12, YELLOW)
    cv.rect(510, 684, 20, 15, CLOUD)
    # mission patch: paw + K-9, clear of the neck ring and arm
    cv.circle(298, 656, 42, INK)
    cv.circle(298, 656, 37, RED)
    cv.circle(298, 656, 31, CREAM)
    cv.ellipse(298, 664, 13, 10, ORANGE_D)
    for (px, py) in [(280, 648), (292, 640), (305, 640), (317, 649)]:
        cv.circle(px, py, 6, ORANGE_D)
    text(cv, "K-9", 298, 706, 3, INK)

    # ---- left arm waving, right arm reaching for the cup ---------------
    cv.line(292, 596, 152, 500, 66, INK)
    cv.line(292, 596, 152, 500, 54, SUIT)
    cv.circle(134, 478, 40, INK)
    cv.circle(134, 478, 35, ORANGE)
    for (px, py) in [(110, 454), (134, 446), (158, 456)]:
        cv.circle(px, py, 13, ORANGE)
    cv.ellipse(134, 488, 17, 13, CREAM)
    cv.line(512, 618, 632, 596, 66, INK)
    cv.line(512, 618, 632, 596, 54, SUIT)

    # ---- head inside the helmet ----------------------------------------
    hx, hy = 368, 362
    # ears, upright and proud
    for (exx, flip) in [(262, -1), (474, 1)]:
        cv.polygon([(exx - 62, 306), (exx + flip * 8, 152),
                    (exx + 64, 296)], INK)
        cv.polygon([(exx - 53, 300), (exx + flip * 7, 168),
                    (exx + 55, 290)], ORANGE)
        cv.polygon([(exx - 30, 292), (exx + flip * 5, 200),
                    (exx + 32, 288)], PINK)
    # face
    cv.outline_ellipse(hx, hy, 152, 138, grow=6)
    cv.ellipse(hx, hy, 152, 138, ORANGE)
    cv.ellipse(hx - 62, hy + 66, 86, 66, ORANGE_D, alpha=70)
    # white blaze + muzzle
    cv.ellipse(hx + 6, hy - 62, 44, 84, CREAM)
    cv.outline_ellipse(hx + 10, hy + 62, 96, 72, color=ORANGE_D, grow=3)
    cv.ellipse(hx + 10, hy + 62, 96, 72, CREAM)
    # cheeks
    cv.ellipse(hx - 104, hy + 52, 30, 19, PINK, alpha=170)
    cv.ellipse(hx + 118, hy + 46, 28, 18, PINK, alpha=170)
    # raised brows, eyes locked on the runaway noodle (down-right)
    cv.arc(hx - 64, hy - 58, 34, 20, math.pi * 1.12, math.pi * 1.82, 9, INK)
    cv.arc(hx + 66, hy - 62, 34, 20, math.pi * 1.18, math.pi * 1.88, 9, INK)
    for exx in (hx - 62, hx + 68):
        cv.ellipse(exx, hy - 26, 27, 33, CLOUD)
        cv.circle(exx + 11, hy - 12, 15, INK)
        cv.circle(exx + 16, hy - 18, 5, CLOUD)
    # nose
    cv.outline_ellipse(hx + 14, hy + 34, 30, 21, grow=4)
    cv.ellipse(hx + 14, hy + 34, 30, 21, INK)
    cv.ellipse(hx + 4, hy + 27, 10, 6, (110, 124, 150))
    # open slurping mouth + tongue reaching for the noodle
    cv.ellipse(hx + 26, hy + 92, 52, 34, INK)
    cv.ellipse(hx + 26, hy + 100, 40, 24, (120, 40, 52))
    cv.polygon([(hx + 34, hy + 104), (hx + 96, hy + 128),
                (hx + 88, hy + 152), (hx + 30, hy + 128)], TONGUE)
    cv.circle(hx + 92, hy + 140, 15, TONGUE)
    cv.line(hx + 44, hy + 116, hx + 84, hy + 136, 5, (205, 70, 96))
    # freckles
    for (fx, fy) in [(hx - 58, hy + 58), (hx - 42, hy + 68),
                     (hx + 78, hy + 52), (hx + 92, hy + 64)]:
        cv.circle(fx, fy, 4, ORANGE_D)

    # helmet glass + rim (over the head, mostly clear)
    cv.circle(hx, hy - 6, 204, (170, 220, 255), alpha=34)
    cv.ring(hx, hy - 6, 204, 17, INK)
    cv.ring(hx, hy - 6, 204, 11, METAL)
    cv.arc(hx, hy - 6, 182, 182, math.pi * 1.06, math.pi * 1.44, 15,
           CLOUD, alpha=150)
    cv.arc(hx, hy - 6, 190, 190, math.pi * 0.18, math.pi * 0.4, 9,
           CLOUD, alpha=80)
    # neck ring
    cv.ellipse(hx + 8, hy + 198, 102, 28, INK)
    cv.ellipse(hx + 8, hy + 194, 102, 26, METAL)
    cv.ellipse(hx + 8, hy + 189, 88, 19, METAL_D)
    for i in range(5):
        cv.circle(hx - 56 + i * 32, hy + 198, 5, INK)

    # ---- ramen cup, floating -------------------------------------------
    cup_x, cup_y = 722, 748          # centre of the cup body
    # shadow blob behind cup for depth
    cv.ellipse(cup_x + 16, cup_y + 118, 118, 26, INK, alpha=70)
    # cup body (trapezoid), lid peeled back
    cv.polygon([(cup_x - 122, cup_y - 92), (cup_x + 122, cup_y - 92),
                (cup_x + 88, cup_y + 104), (cup_x - 88, cup_y + 104)], INK)
    cv.polygon([(cup_x - 114, cup_y - 86), (cup_x + 114, cup_y - 86),
                (cup_x + 82, cup_y + 96), (cup_x - 82, cup_y + 96)], RED)
    cv.polygon([(cup_x - 114, cup_y - 86), (cup_x - 40, cup_y - 86),
                (cup_x - 30, cup_y + 96), (cup_x - 82, cup_y + 96)],
               (232, 96, 76))
    cv.polygon([(cup_x - 106, cup_y + 12), (cup_x + 106, cup_y + 12),
                (cup_x + 97, cup_y + 62), (cup_x - 97, cup_y + 62)], CREAM)
    text(cv, "RAMEN", cup_x, cup_y + 37, 5, RED_D)
    text(cv, "YUM!", cup_x, cup_y - 44, 4, CREAM)
    # peeled foil lid flapping in zero-g
    cv.polygon([(cup_x + 96, cup_y - 96), (cup_x + 196, cup_y - 158),
                (cup_x + 214, cup_y - 96), (cup_x + 118, cup_y - 66)], INK)
    cv.polygon([(cup_x + 102, cup_y - 94), (cup_x + 192, cup_y - 148),
                (cup_x + 206, cup_y - 98), (cup_x + 120, cup_y - 72)],
               METAL)
    cv.line(cup_x + 118, cup_y - 88, cup_x + 196, cup_y - 132, 5, METAL_D)
    # broth + noodle mound on top
    cv.ellipse(cup_x, cup_y - 88, 122, 34, INK)
    cv.ellipse(cup_x, cup_y - 90, 116, 30, BROTH)
    for i in range(7):
        nx = cup_x - 84 + i * 28
        cv.arc(nx, cup_y - 96, 17, 12, math.pi, math.tau, 9, NOODLE)
    cv.circle(cup_x - 52, cup_y - 98, 15, CREAM)          # egg slice
    cv.circle(cup_x - 52, cup_y - 98, 8, YELLOW)
    cv.circle(cup_x + 58, cup_y - 92, 10, LAND)           # spring onion
    cv.circle(cup_x + 34, cup_y - 102, 8, LAND_D)

    # ---- chopsticks in the right paw ------------------------------------
    paw = (648, 592)
    cv.line(paw[0] - 62, paw[1] - 118, cup_x - 6, cup_y - 96, 13, INK)
    cv.line(paw[0] - 62, paw[1] - 118, cup_x - 6, cup_y - 96, 8, BROWN)
    cv.line(paw[0] - 8, paw[1] - 124, cup_x + 40, cup_y - 100, 13, INK)
    cv.line(paw[0] - 8, paw[1] - 124, cup_x + 40, cup_y - 100, 8, BROWN)
    cv.circle(paw[0], paw[1], 40, INK)
    cv.circle(paw[0], paw[1], 35, ORANGE)
    for (px, py) in [(paw[0] - 22, paw[1] - 24), (paw[0] + 2, paw[1] - 32),
                     (paw[0] + 24, paw[1] - 20)]:
        cv.circle(px, py, 12, ORANGE)
    cv.ellipse(paw[0], paw[1] + 12, 16, 12, CREAM)

    # noodles dangling from the chopstick tips back into the cup
    for off in (-16, 0, 16):
        pts = []
        for i in range(21):
            t = i / 20
            x = cup_x + 16 + off + 14 * math.sin(t * 9 + off)
            y = (cup_y - 150) + t * 62
            pts.append((x, y))
        cv.path(pts, 11, NOODLE_D)
        cv.path(pts, 7, NOODLE)

    # ---- THE runaway noodle: cup -> loop around helmet -> mouth --------
    mouth = (hx + 92, hy + 108)
    loop_pts = []
    # rise from the cup, wobbling
    for i in range(25):
        t = i / 24
        x = (cup_x - 30) + (596 - (cup_x - 30)) * t + 26 * math.sin(t * 7)
        y = (cup_y - 104) + (470 - (cup_y - 104)) * t
        loop_pts.append((x, y))
    # one full loop around the helmet
    for i in range(73):
        t = i / 72
        a = 0.42 - t * math.tau          # clockwise from lower-right
        r_x = 240 + 24 * math.sin(t * 12 + 0.7)
        r_y = 226 + 20 * math.cos(t * 10)
        loop_pts.append((hx + r_x * math.cos(a), hy - 6 + r_y * math.sin(a)))
    # dive from the loop's end into the mouth
    start = loop_pts[-1]
    for i in range(1, 17):
        t = i / 16
        x = start[0] + (mouth[0] - start[0]) * t + 30 * math.sin(t * math.pi)
        y = start[1] + (mouth[1] - start[1]) * t
        loop_pts.append((x, y))
    cv.path(loop_pts, 17, NOODLE_D)
    cv.path(loop_pts, 11, NOODLE)
    # a second, thinner strand trailing beside the first on the rise
    trail = [(x + 20, y + 6) for (x, y) in loop_pts[:25]]
    cv.path(trail, 9, NOODLE_D)
    cv.path(trail, 6, NOODLE)
    # a loose second strand sagging inside the top of the loop
    sag = []
    for i in range(33):
        t = i / 32
        a = -0.5 - t * 2.2
        sag.append((hx + 214 * math.cos(a), hy - 6 + 200 * math.sin(a)
                    + 16 * math.sin(t * 9)))
    cv.path(sag, 9, NOODLE_D)
    cv.path(sag, 6, NOODLE)
    # broth droplets flung off the loop
    for (dx, dy, dr) in [(600, 300, 10), (368, 96, 12), (128, 300, 9),
                         (180, 560, 8), (560, 560, 9)]:
        cv.circle(dx, dy, dr, BROTH)
        cv.circle(dx - 3, dy - 3, dr * 0.35, CREAM)

    # sparkles of pure joy around the corgi
    for (sx, sy) in [(120, 330), (640, 210), (905, 540), (210, 900)]:
        cv.line(sx - 16, sy, sx + 16, sy, 6, YELLOW)
        cv.line(sx, sy - 16, sx, sy + 16, 6, YELLOW)
        cv.circle(sx, sy, 6, CREAM)


def downsample(cv):
    """Box-downsample the supersampled canvas to 1024x1024 RGB bytes."""
    src = cv.px
    out = bytearray(W * H * 3)
    s = SS
    for y in range(H):
        row0 = (y * s) * CW * 3
        row1 = (y * s + 1) * CW * 3
        obase = y * W * 3
        for x in range(W):
            i0 = row0 + x * s * 3
            i1 = row1 + x * s * 3
            o = obase + x * 3
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1]
                          + src[i1 + 4]) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2]
                          + src[i1 + 5]) >> 2
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    cv = Canvas()
    draw(cv)
    rgb = downsample(cv)
    try:
        os.makedirs("/output", exist_ok=True)
        out = "/output/entry.png"
        write_png(out, rgb)
    except OSError:
        os.makedirs("output", exist_ok=True)
        write_png(os.path.join("output", "entry.png"), rgb)


if __name__ == "__main__":
    main()
