#!/usr/bin/env python3
"""Loaf Achieved: A Flour-Dusted Robot's First Sourdough.

Draws one 1024x1024 picture to /output/entry.png: a tiny earnest
kitchen robot, apron and face dusted white after losing a fight with
a bag of flour, both arms hoisting a board whose hilariously lopsided
sourdough loaf leans and sags like it might slide off. One glowing
eye is wide with hope, the other squints with pride.

Standard library only, no network, fully deterministic. The scene is
rasterised from vector shapes at 2x supersampling with a small
scanline renderer (three colour planes, slice fills, alpha via byte
translation tables), box-downsampled, and written as a PNG with zlib.
MAKEFUN_OUTPUT_DIR overrides the output directory for local testing.
"""

import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
W = H = 1024 * SS
MAX_BYTES = 1_048_576       # 1 MiB gate

# ---------------------------------------------------------------- canvas
planes = [bytearray(W * H) for _ in range(3)]
_tables = {}


def _table(channel_value, alpha):
    key = (channel_value, alpha)
    t = _tables.get(key)
    if t is None:
        inv = 255 - alpha
        t = bytes((channel_value * alpha + v * inv) // 255 for v in range(256))
        _tables[key] = t
    return t


def span(y, x0, x1, colour, alpha=255):
    """Fill one supersampled scanline span [x0, x1)."""
    if y < 0 or y >= H:
        return
    x0 = max(0, x0)
    x1 = min(W, x1)
    if x1 <= x0:
        return
    base = y * W
    if alpha >= 255:
        n = x1 - x0
        for p in range(3):
            planes[p][base + x0:base + x1] = bytes((colour[p],)) * n
    elif alpha > 0:
        for p in range(3):
            seg = bytes(planes[p][base + x0:base + x1])
            planes[p][base + x0:base + x1] = seg.translate(
                _table(colour[p], alpha))


def lerp(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ------------------------------------------------------------ primitives
# All coordinates below are in logical 1024x1024 space.

def rect(x0, y0, x1, y1, colour, alpha=255):
    for y in range(round(y0 * SS), round(y1 * SS)):
        span(y, round(x0 * SS), round(x1 * SS), colour, alpha)


def ellipse(cx, cy, rx, ry, colour, alpha=255, rot=0.0):
    if rot:
        pts = []
        cr, sr = math.cos(rot), math.sin(rot)
        for i in range(56):
            a = 2 * math.pi * i / 56
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        poly(pts, colour, alpha)
        return
    y0, y1 = round((cy - ry) * SS), round((cy + ry) * SS)
    for y in range(y0, y1):
        dy = ((y + 0.5) / SS - cy) / ry
        if abs(dy) >= 1:
            continue
        dx = rx * math.sqrt(1 - dy * dy)
        span(y, round((cx - dx) * SS), round((cx + dx) * SS), colour, alpha)


def circle(cx, cy, r, colour, alpha=255):
    ellipse(cx, cy, r, r, colour, alpha)


def poly(pts, colour, alpha=255):
    ys = [p[1] for p in pts]
    y0, y1 = round(min(ys) * SS), round(max(ys) * SS)
    n = len(pts)
    for y in range(y0, y1):
        ly = (y + 0.5) / SS
        xs = []
        for i in range(n):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % n]
            if (ay <= ly < by) or (by <= ly < ay):
                xs.append(ax + (ly - ay) * (bx - ax) / (by - ay))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(y, round(xs[i] * SS), round(xs[i + 1] * SS), colour, alpha)


def rrect(x0, y0, x1, y1, r, colour, alpha=255):
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)
    for y in range(round(y0 * SS), round(y1 * SS)):
        ly = (y + 0.5) / SS
        if ly < y0 + r:
            dy = (y0 + r - ly) / r
            inset = r - r * math.sqrt(max(0.0, 1 - dy * dy))
        elif ly > y1 - r:
            dy = (ly - (y1 - r)) / r
            inset = r - r * math.sqrt(max(0.0, 1 - dy * dy))
        else:
            inset = 0.0
        span(y, round((x0 + inset) * SS), round((x1 - inset) * SS),
             colour, alpha)


def capsule(p1, p2, width, colour, alpha=255):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length * width / 2, dx / length * width / 2
    poly([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
          (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)],
         colour, alpha)
    circle(p1[0], p1[1], width / 2, colour, alpha)
    circle(p2[0], p2[1], width / 2, colour, alpha)


def stroke(pts, width, colour, alpha=255):
    """Polyline with round joints (stamped circles)."""
    for i in range(len(pts) - 1):
        capsule(pts[i], pts[i + 1], width, colour, alpha)


def arc(cx, cy, r, a0, a1, width, colour, alpha=255, ry=None):
    steps = max(8, int(abs(a1 - a0) * r / 4))
    pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / steps),
            cy + (ry or r) * math.sin(a0 + (a1 - a0) * i / steps))
           for i in range(steps + 1)]
    stroke(pts, width, colour, alpha)


def bezier(p0, p1, p2, p3, width, colour, alpha=255):
    pts = []
    for i in range(33):
        t = i / 32
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    stroke(pts, width, colour, alpha)


def splodge(cx, cy, r, colour, alpha=255, seed=0):
    """Irregular flour splat: a deterministic cluster of blobs."""
    offsets = [(0, 0, 1.0), (-0.62, 0.18, 0.55), (0.58, -0.22, 0.6),
               (0.3, 0.48, 0.5), (-0.35, -0.45, 0.48), (0.85, 0.35, 0.34),
               (-0.9, -0.3, 0.3), (0.05, -0.75, 0.36)]
    for i, (ox, oy, s) in enumerate(offsets):
        rot = seed * 1.7 + i * 0.9
        ellipse(cx + (ox * math.cos(rot) - oy * math.sin(rot)) * r,
                cy + (ox * math.sin(rot) + oy * math.cos(rot)) * r,
                r * s, r * s * 0.82, colour, alpha)


def soft_ellipse(cx, cy, rx, ry, colour, alpha, steps=16):
    """Feathered ellipse. Layers are concentric filled ellipses, so
    each layer only adds the increment of the target falloff curve;
    the centre ends near `alpha`, the rim near zero, with no banding
    from stacked full-strength fills."""
    def target(f):
        return alpha * max(0.0, 1 - f * f * 0.92)
    for i in range(steps, 0, -1):
        f = i / steps
        layer = target(f - 1 / steps) - target(f)
        if layer >= 1:
            ellipse(cx, cy, rx * f, ry * f, colour, round(layer))


# --------------------------------------------------------------- palette
INK = (74, 47, 35)          # warm brown outline
WALL_TOP = (250, 231, 199)
WALL_BOT = (243, 205, 160)
CREAM = (253, 243, 224)
TEAL = (79, 168, 160)
TEAL_DK = (53, 128, 124)
TEAL_LT = (126, 199, 190)
SCREEN = (43, 54, 64)
AMBER = (255, 190, 74)
TERRA = (211, 104, 72)
TERRA_DK = (178, 79, 52)
WOOD = (176, 122, 74)
WOOD_DK = (146, 96, 55)
WOOD_LT = (203, 154, 102)
CRUST = (214, 141, 63)
CRUST_DK = (176, 104, 42)
CRUST_LT = (238, 178, 105)
SCORE = (250, 222, 170)
FLOUR = (255, 252, 244)
SAGE = (150, 178, 138)


def draw():
    # ---- warm kitchen wall -------------------------------------------
    for y in range(H):
        t = y / H
        c = lerp(WALL_TOP, WALL_BOT, min(1.0, t * 1.25))
        span(y, 0, W, c)
    soft_ellipse(512, 430, 560, 470, (255, 240, 205), 90)   # warm glow

    # arched window, left, morning light
    rrect(58, 96, 292, 470, 116, INK)
    rrect(68, 106, 282, 460, 108, (196, 228, 218))
    ellipse(175, 300, 107, 160, (214, 238, 226))
    circle(128, 196, 40, (255, 214, 120))                    # sun
    circle(128, 196, 58, (255, 226, 150), 90)
    ellipse(225, 432, 80, 40, SAGE)                          # hills
    ellipse(105, 446, 72, 34, (126, 164, 116))
    rect(168, 106, 182, 460, WOOD_DK)                        # mullions
    rect(68, 282, 282, 296, WOOD_DK)
    rrect(48, 458, 302, 484, 10, WOOD)                       # sill
    # little plant on the sill
    poly([(228, 458), (262, 458), (254, 424), (236, 424)], TERRA)
    for dx, dy in [(-16, -34), (0, -46), (16, -34), (-8, -24), (9, -25)]:
        ellipse(245 + dx, 424 + dy, 11, 17, (96, 156, 102),
                rot=dx * 0.02)

    # shelf with jars, right (kept sparse)
    rrect(726, 238, 968, 258, 8, WOOD)
    rrect(726, 238, 968, 248, 8, WOOD_LT)
    for jx, jw, jh, jc in [(748, 52, 74, (233, 196, 140)),
                           (818, 44, 58, (214, 150, 104)),
                           (880, 56, 84, (240, 220, 180))]:
        rrect(jx, 238 - jh, jx + jw, 238, 12, INK)
        rrect(jx + 4, 238 - jh + 4, jx + jw - 4, 234, 9, jc)
        rrect(jx + 6, 238 - jh - 12, jx + jw - 6, 238 - jh + 6, 6, WOOD_DK)
        ellipse(jx + jw * 0.32, 238 - jh * 0.55, 7, jh * 0.3,
                (255, 250, 235), 110)
    # hanging utensils under shelf
    for ux in (776, 848, 916):
        capsule((ux, 258), (ux, 292), 7, WOOD_DK)
    ellipse(776, 316, 17, 26, WOOD_LT)                       # spoon
    ellipse(776, 316, 11, 19, WOOD)
    rrect(830, 292, 866, 338, 8, TEAL)                       # spatula
    circle(916, 318, 24, (196, 196, 200))                    # ladle
    circle(916, 318, 17, (160, 162, 168))

    # pendant lamp, top right
    capsule((884, 0), (884, 66), 6, INK)
    poly([(838, 122), (930, 122), (902, 62), (866, 62)], TERRA)
    poly([(838, 122), (884, 122), (884, 62), (866, 62)], TERRA_DK)
    circle(884, 130, 17, (255, 220, 140))
    soft_ellipse(884, 150, 120, 90, (255, 226, 160), 70)

    # bunting across the top-left corner
    bezier((0, 30), (150, 96), (300, 96), (430, 26), 5, WOOD_DK)
    flag_cols = [TERRA, (240, 190, 92), TEAL, (226, 140, 150), SAGE]
    for i in range(6):
        t = 0.08 + i * 0.15
        u = 1 - t
        fx = 3 * u * u * t * 150 + 3 * u * t * t * 300 + t**3 * 430
        fy = u**3 * 30 + 3 * u * u * t * 96 + 3 * u * t * t * 96 + t**3 * 26
        poly([(fx - 24, fy), (fx + 24, fy + 4), (fx, fy + 52)],
             flag_cols[i % len(flag_cols)])

    # ---- counter ------------------------------------------------------
    rect(0, 816, 1024, 1024, WOOD)
    rect(0, 816, 1024, 842, WOOD_LT)
    rect(0, 842, 1024, 850, WOOD_DK)
    for px in (128, 384, 640, 896):                          # plank seams
        rect(px, 850, px + 5, 1024, WOOD_DK, 120)
    soft_ellipse(512, 884, 330, 46, (90, 55, 30), 110)       # robot shadow

    # tipped flour bag, left, spilling
    soft_ellipse(196, 856, 130, 26, (90, 55, 30), 90)
    poly([(104, 852), (104, 772), (124, 722), (164, 700), (228, 700),
          (268, 722), (288, 772), (288, 852)], INK)
    poly([(112, 848), (112, 774), (130, 728), (166, 708), (226, 708),
          (262, 728), (280, 774), (280, 848)], (238, 224, 196))
    ellipse(196, 712, 66, 20, INK)                           # rolled cuff
    ellipse(196, 710, 60, 16, (250, 240, 218))
    ellipse(196, 708, 44, 11, (214, 196, 164))
    splodge(196, 704, 30, FLOUR, 240, seed=27)               # flour mound
    ellipse(196, 796, 44, 34, (226, 196, 150))                # label
    ellipse(196, 790, 26, 20, (240, 214, 170))
    capsule((182, 816), (208, 772), 5, (190, 140, 80))       # wheat stalk
    for t in (0.15, 0.4, 0.65, 0.9):
        gx, gy = 182 + 26 * t, 816 - 44 * t
        ellipse(gx - 9, gy, 6, 11, (205, 158, 92), rot=-0.6)
        ellipse(gx + 9, gy, 6, 11, (205, 158, 92), rot=0.6)
    splodge(300, 852, 52, FLOUR, 235, seed=3)                # spill
    splodge(120, 862, 40, FLOUR, 220, seed=7)
    for fx, fy, fr in [(330, 830, 9), (356, 856, 7), (96, 828, 8)]:
        circle(fx, fy, fr, FLOUR, 200)

    # mixing bowl with dough, right
    soft_ellipse(838, 862, 118, 24, (90, 55, 30), 90)
    ellipse(830, 776, 70, 34, (246, 226, 188))               # dough dome
    ellipse(814, 766, 32, 16, (252, 238, 210))
    poly([(742, 786), (934, 786), (896, 856), (780, 856)], INK)
    poly([(750, 790), (926, 790), (892, 850), (784, 850)], TEAL)
    poly([(750, 790), (838, 790), (838, 850), (784, 850)], TEAL_DK)
    ellipse(838, 790, 88, 15, TEAL_LT)
    capsule((878, 762), (940, 694), 15, WOOD_LT)             # spoon handle
    ellipse(872, 768, 20, 14, WOOD, rot=0.7)

    # ---- robot arms (behind body, stretched up to the board) ---------
    for sx, hx, hy in [(402, 292, 352), (622, 732, 306)]:
        capsule((sx, 676), (hx, hy + 26), 52, INK)
        capsule((sx, 676), (hx, hy + 26), 40, TEAL)
        capsule((sx, 676), (hx, hy + 26), 40, TEAL_DK, 0)
        # elbow joint + rivets
        mx, my = (sx + hx) / 2, (676 + hy + 26) / 2
        circle(mx, my, 27, INK)
        circle(mx, my, 21, TEAL_LT)
        circle(mx, my, 8, TERRA)
    # shoulder pads
    for sx in (402, 622):
        circle(sx, 676, 44, INK)
        circle(sx, 676, 37, TERRA)
        circle(sx - 10, 664, 13, (232, 140, 108))

    # ---- legs and boots ----------------------------------------------
    for lx in (452, 572):
        rrect(lx - 34, 818, lx + 34, 884, 16, TEAL_DK)
        rrect(lx - 46, 872, lx + 52, 912, 18, INK)
        rrect(lx - 40, 876, lx + 46, 906, 14, TERRA)
        rrect(lx - 40, 876, lx + 46, 890, 12, TERRA_DK)
    splodge(452, 884, 20, FLOUR, 200, seed=5)
    splodge(600, 892, 16, FLOUR, 190, seed=9)

    # ---- body ----------------------------------------------------------
    rrect(382, 612, 642, 852, 86, INK)
    rrect(390, 620, 634, 844, 80, TEAL)
    ellipse(448, 700, 52, 96, TEAL_LT, 120)                  # sheen
    ellipse(600, 790, 60, 70, TEAL_DK, 110)                  # shade

    # apron: cream, flour-dusted, pocket with spoon
    poly([(452, 640), (572, 640), (606, 838), (418, 838)], INK)
    poly([(458, 646), (566, 646), (598, 832), (426, 832)],
         (252, 246, 232))
    poly([(458, 646), (512, 646), (512, 832), (426, 832)],
         (244, 234, 214))
    capsule((466, 646), (486, 612), 13, TERRA)               # neck strap
    capsule((558, 646), (538, 612), 13, TERRA)
    rect(426, 700, 598, 712, TERRA, 160)                     # waist band hint
    rrect(462, 748, 562, 824, 14, INK)                       # pocket
    rrect(468, 754, 556, 818, 11, (240, 228, 204))
    capsule((540, 760), (566, 712), 13, WOOD_LT)             # spoon in pocket
    ellipse(570, 704, 15, 20, WOOD, rot=0.5)
    # stitched heart on the apron chest
    circle(496, 682, 15, TERRA)
    circle(528, 682, 15, TERRA)
    poly([(482, 688), (542, 688), (512, 724)], TERRA)
    # flour all over the apron + a proud handprint
    splodge(470, 736, 34, FLOUR, 215, seed=2)
    splodge(548, 700, 20, FLOUR, 190, seed=6)
    splodge(500, 812, 30, FLOUR, 190, seed=11)
    splodge(446, 668, 20, FLOUR, 210, seed=4)
    circle(576, 792, 15, FLOUR, 225)
    for a in (-0.9, -0.45, 0.0, 0.45, 0.9):
        circle(576 + 24 * math.sin(a), 792 - 24 * math.cos(a), 7,
               FLOUR, 225)

    # ---- head ----------------------------------------------------------
    # ear knobs
    for ex in (332, 692):
        circle(ex, 532, 34, INK)
        circle(ex, 532, 27, TERRA)
        circle(ex, 532, 12, TERRA_DK)
    # bent antenna with a flour puff on the end
    bezier((512, 424), (520, 376), (576, 368), (604, 398), 13, INK)
    bezier((512, 424), (520, 376), (576, 368), (604, 398), 8, TEAL_DK)
    splodge(612, 404, 26, FLOUR, 240, seed=8)
    circle(606, 400, 10, TERRA)

    rrect(330, 414, 694, 646, 96, INK)
    rrect(338, 422, 686, 638, 90, CREAM)
    ellipse(420, 500, 66, 104, (255, 250, 238), 160)         # sheen
    ellipse(640, 590, 58, 66, (238, 220, 192), 150)          # shade
    # chef-ish flour cap: a white splodge worn like a hat
    splodge(500, 430, 48, FLOUR, 240, seed=1)
    splodge(420, 446, 34, FLOUR, 230, seed=13)
    splodge(606, 450, 30, FLOUR, 225, seed=15)

    # face screen
    rrect(378, 462, 646, 612, 66, INK)
    rrect(386, 470, 638, 604, 60, SCREEN)
    ellipse(452, 512, 70, 44, (84, 102, 116), 130)           # glass sheen

    # left eye: wide, glowing, hopeful
    soft_ellipse(462, 530, 42, 50, AMBER, 120)
    ellipse(462, 530, 25, 34, (232, 150, 44))
    ellipse(462, 528, 21, 30, AMBER)
    ellipse(462, 516, 13, 16, (255, 220, 145))
    circle(454, 514, 8, (255, 252, 240))
    circle(472, 546, 5, (255, 240, 200))
    # right eye: squinting with pride (half-lidded, tilted)
    soft_ellipse(572, 534, 40, 30, AMBER, 110)
    ellipse(572, 540, 30, 17, AMBER)
    ellipse(572, 532, 30, 12, (255, 226, 160))
    capsule((538, 522), (606, 510), 13, SCREEN)              # heavy lid
    capsule((538, 522), (606, 510), 6, INK)
    circle(560, 536, 6, (255, 252, 240))
    # raised proud brow over the squint, hopeful brow over the wide eye
    arc(462, 506, 42, math.radians(212), math.radians(318), 7, CREAM)
    arc(572, 494, 44, math.radians(220), math.radians(326), 7, CREAM)
    # cheeks
    soft_ellipse(424, 572, 30, 17, (244, 150, 130), 150)
    soft_ellipse(606, 568, 28, 16, (244, 150, 130), 150)
    # proud little smirk, off to the squint side
    arc(518, 560, 34, math.radians(18), math.radians(128), 10, AMBER)
    circle(552, 574, 7, AMBER)
    # flour dust across the face: nose splodge + screen smears
    splodge(514, 556, 11, FLOUR, 225, seed=17)
    splodge(404, 492, 15, FLOUR, 150, seed=19)
    splodge(626, 590, 14, FLOUR, 145, seed=21)
    splodge(452, 600, 12, FLOUR, 140, seed=23)
    for fx, fy in [(420, 560), (596, 492), (500, 486), (640, 530)]:
        circle(fx, fy, 5, FLOUR, 200)

    # ---- board + lopsided loaf, hoisted high --------------------------
    # board tilted: left low, right high; loaf sliding right and sagging
    tilt = -0.145                                            # radians
    bx, by = 512, 348                                        # board centre

    def bp(x, y):
        """Board-local (x right, y down) to canvas."""
        return (bx + x * math.cos(tilt) - y * math.sin(tilt),
                by + x * math.sin(tilt) + y * math.cos(tilt))

    soft_ellipse(512, 392, 300, 34, (120, 80, 45), 70)       # board shadow
    board = [bp(-292, -16), bp(292, -16), bp(292, 18), bp(-292, 18)]
    poly([(x, y + 7) for x, y in board], INK)
    poly(board, WOOD_LT)
    poly([bp(-292, 4), bp(292, 4), bp(292, 18), bp(-292, 18)], WOOD)
    for gx in (-200, -80, 60, 190):                          # grain
        capsule(bp(gx, -8), bp(gx + 70, -8), 5, WOOD, 140)
    # handle hole end
    hx, hy = bp(-262, 1)
    ellipse(hx, hy, 15, 8, WOOD_DK, rot=tilt)

    # the loaf: big proud bulge left, sagging droop spilling right
    def loaf_shape(scale, dy, colour, alpha=255):
        pts = []
        # hand-tuned lopsided silhouette in board-local space
        outline = [(-198, -12), (-212, -58), (-204, -116), (-164, -164),
                   (-96, -192), (-22, -198), (44, -184), (102, -156),
                   (146, -116), (176, -70), (198, -34), (224, -6),
                   (232, 26), (216, 58), (188, 62), (172, 38),
                   (170, 4), (150, -12), (60, -9), (-80, -9),
                   (-162, -11)]
        for x, y in outline:
            pts.append(bp(x * scale, y * scale + dy))
        poly(pts, colour, alpha)

    loaf_shape(1.035, 3, INK)                                # outline
    loaf_shape(1.0, 0, CRUST)
    # baked shading: darker base, golden top light
    loaf_shape(0.97, 14, CRUST_DK, 90)
    ex, ey = bp(-70, -150)
    ellipse(ex, ey, 118, 52, CRUST_LT, 150, rot=tilt - 0.12)
    ex, ey = bp(96, -96)
    ellipse(ex, ey, 66, 44, CRUST_DK, 90, rot=tilt + 0.4)
    # the droop: a sagging tongue of dough over the board's edge
    dx, dy = bp(202, 26)
    ellipse(dx, dy, 34, 46, CRUST, rot=tilt + 0.25)
    ellipse(dx + 4, dy + 22, 24, 30, CRUST_DK, 110, rot=tilt + 0.25)
    ellipse(dx - 8, dy - 12, 16, 22, CRUST_LT, 160, rot=tilt + 0.25)
    # scoring slashes, opening pale
    for sx, sy, ang in [(-122, -124, -0.52), (-36, -150, -0.44),
                        (54, -136, -0.36)]:
        cx, cy = bp(sx, sy)
        ellipse(cx, cy + 3, 48, 10, CRUST_DK, rot=tilt + ang)
        ellipse(cx, cy, 46, 8, SCORE, rot=tilt + ang)
        ellipse(cx, cy - 2, 36, 5, (255, 242, 210), rot=tilt + ang)
    # flour dusting on the crust
    for fx, fy, fr, sd in [(-150, -140, 30, 31), (-20, -176, 36, 33),
                           (86, -140, 26, 35), (150, -76, 20, 37),
                           (-186, -70, 20, 39)]:
        cx, cy = bp(fx, fy)
        splodge(cx, cy, fr * 0.65, FLOUR, 95, seed=sd)
    # a few heroic crumbs tumbling off
    for cx, cy, cr in [(748, 372, 10), (776, 412, 8), (724, 424, 6),
                       (262, 392, 7)]:
        circle(cx, cy, cr, CRUST_LT)
        circle(cx - cr * 0.3, cy - cr * 0.3, cr * 0.45, SCORE)

    # hands gripping the board's front edge, floury fingers
    for hx, hy in [bp(-220, 16), bp(220, 16)]:
        circle(hx, hy + 8, 30, INK)
        circle(hx, hy + 8, 24, TEAL)
        for f in (-16, 0, 16):
            capsule((hx + f, hy + 16), (hx + f, hy - 12), 15, INK)
            capsule((hx + f, hy + 16), (hx + f, hy - 12), 10, TEAL_LT)
        splodge(hx, hy + 14, 17, FLOUR, 220, seed=41)

    # steam curls, proud and wavy
    for sx, ph in [(392, 0.0), (512, 1.4), (624, 2.6)]:
        pts = [(sx + 20 * math.sin(ph + t * 4.4), 150 - t * 92)
               for t in (i / 24 for i in range(25))]
        stroke(pts, 13, (255, 252, 246), 120)
        stroke(pts, 7, (255, 255, 252), 150)

    # flour puffs still hanging in the air from the fight
    for px, py, pr, sd in [(300, 470, 34, 43), (726, 452, 30, 45),
                           (262, 600, 26, 47), (762, 590, 24, 49),
                           (356, 330, 22, 51), (676, 300, 20, 53)]:
        splodge(px, py, pr, FLOUR, 130, seed=sd)
    for px, py in [(330, 540), (700, 520), (290, 680), (740, 680),
                   (420, 300), (610, 268)]:
        circle(px, py, 6, FLOUR, 170)

    # proud sparkles around the loaf
    for sx, sy, sr in [(252, 196, 20), (788, 168, 24), (724, 452, 15),
                       (300, 430, 13)]:
        poly([(sx, sy - sr), (sx + sr * 0.28, sy - sr * 0.28),
              (sx + sr, sy), (sx + sr * 0.28, sy + sr * 0.28),
              (sx, sy + sr), (sx - sr * 0.28, sy + sr * 0.28),
              (sx - sr, sy), (sx - sr * 0.28, sy - sr * 0.28)],
             (255, 196, 84), 225)
        circle(sx, sy, sr * 0.22, (255, 240, 200))
    # floury footprints trailing from the bag to the robot
    for fx, fy, fa in [(352, 884, 0.4), (402, 902, -0.3), (648, 898, 0.3)]:
        ellipse(fx, fy, 17, 10, FLOUR, 150, rot=fa)
        for t in (-0.5, 0.0, 0.5):
            circle(fx + 20 * math.cos(fa + t), fy + 20 * math.sin(fa + t),
                   4, FLOUR, 150)

    # gentle corner warmth to keep the eye on the joke
    for cx, cy in [(0, 0), (1024, 0), (0, 1024), (1024, 1024)]:
        soft_ellipse(cx, cy, 420, 420, (150, 96, 52), 42)


# ---------------------------------------------------------------- output
def downsample():
    """Box-downsample the supersampled planes to 1024x1024 RGB rows."""
    rows = []
    for y in range(1024):
        row = bytearray(1024 * 3)
        for p in range(3):
            top = planes[p][(2 * y) * W:(2 * y + 1) * W]
            bot = planes[p][(2 * y + 1) * W:(2 * y + 2) * W]
            chan = bytes((top[2 * x] + top[2 * x + 1] +
                          bot[2 * x] + bot[2 * x + 1] + 2) // 4
                         for x in range(1024))
            row[p::3] = chan
        rows.append(bytes(row))
    return rows


def png_bytes(rows):
    raw = b"".join(b"\x00" + r for r in rows)

    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data +
                struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    draw()
    data = png_bytes(downsample())
    if not 0 < len(data) <= MAX_BYTES:
        raise SystemExit(f"entry.png would be {len(data)} bytes, "
                         f"outside the 1..{MAX_BYTES} gate")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    print(f"wrote {path}: 1024x1024, {len(data)} bytes")


if __name__ == "__main__":
    main()
