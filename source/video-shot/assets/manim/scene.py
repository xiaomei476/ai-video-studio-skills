"""Four seconds. Count visible attention pairs versus fixed-state updates."""
import os

import manimpango
import numpy as np
from manim import (
    BOLD, NORMAL, Circle, ImageMobject, Line, Polygon, Rectangle,
    RoundedRectangle, Scene, Text, UpdateFromAlphaFunc, VGroup, linear,
)

CAUSAL = True
FPS, FRAMES = 24, 96
FIRST, LAST = 24, 60
W, H, PX = 1920, 1080, 8 / 1080
INK, PALE, DIM = "#04121C", "#FFF6E6", "#9CBAC7"
GOLD, MINT, BLUE = "#FFB368", "#61E7C5", "#9DD9FF"
ZH, MONO = "Microsoft YaHei", "Cascadia Mono"


def p(x, y):
    return np.array([(x - W / 2) * PX, (H / 2 - y) * PX, 0.0])


def label(s, x, y, h, color=PALE, font=ZH, bold=True):
    word = Text(s, font=font, font_size=max(20, h * 0.6), color=color,
                weight=BOLD if bold else NORMAL, disable_ligatures=True)
    word.height = h * PX
    word.move_to(p(x, y))
    if abs(word.get_center()[0]) + word.width / 2 > (W / 2 - 74) * PX:
        raise ValueError(f"Title-safe width exceeded at {s!r}")
    return word


def box(x, y, w, h, fill, stroke=None, weight=1, r=0):
    ctor = RoundedRectangle if r else Rectangle
    kwargs = dict(corner_radius=r * PX) if r else {}
    return ctor(width=w * PX, height=h * PX, fill_opacity=1, fill_color=fill,
                stroke_color=stroke or fill, stroke_width=weight if stroke else 0,
                **kwargs).move_to(p(x, y))


def path(points, color, weight=1.1, opacity=1.0):
    return VGroup(*(Line(p(*a), p(*b), color=color, stroke_width=weight,
                         stroke_opacity=opacity) for a, b in zip(points, points[1:])))


def via(x, y, color, radius=5):
    return Circle(radius=radius * PX, color=color, stroke_width=1.7,
                  fill_opacity=1, fill_color=INK).move_to(p(x, y))


def board():
    # Generate a dark board with soft light pools and a faint 36 px via pattern.
    y, x = np.ogrid[:H, :W]
    field = np.zeros((H, W, 3), dtype=np.float32) + np.array([3, 14, 24])
    for cx, cy, tint, sx, sy in ((880, 70, (5, 19, 26), 1180, 580),
                                  (510, 535, (25, 10, 0), 370, 305),
                                  (1410, 541, (0, 24, 20), 390, 320)):
        field += np.exp(-((x - cx) / sx)**2 - ((y - cy) / sy)**2)[..., None] * tint
    field[18::36, 18::36] += [16, 30, 34]
    field[19::36, 18::36] += [16, 30, 34]
    background = ImageMobject(field.astype(np.uint8))
    background.height = H * PX
    return background


def arrow(x, y, color, length=74):
    end = x + length / 2
    return VGroup(path([(x - length / 2, y), (end - 8, y)], color, 3.9),
                  Polygon(p(end, y), p(end - 18, y - 12), p(end - 18, y + 12),
                          fill_opacity=1, color=color, stroke_width=0))


class Growth(Scene):
    def construct(self):
        missing = {ZH, MONO} - set(manimpango.list_fonts())
        if missing:
            raise RuntimeError(f"Missing fonts: {sorted(missing)}")
        self.camera.background_color = INK
        self.add(board())
        static, dynamic = VGroup(), VGroup()
        # All coordinates use output pixels. Top strip and both counters share x origins.
        static.add(label("输入长度", 248, 113, 70),
                   label("N", 445, 113, 62, BLUE, MONO),
                   path([(110, 201), (1810, 201)], "#395664", 1.4),
                   path([(960, 243), (960, 864)], "#34515B", 1.1),
                   path([(110, 878), (1810, 878)], "#395664", 1.4),
                   label("这里只数配对和更新次数，实际用时还要看每次计算的成本", 960, 917, 34, DIM, bold=False))
        for cx, title, tone in ((510, "因果全注意力" if CAUSAL else "双向全注意力", GOLD), (1410, "线性注意力", MINT)):
            static.add(label(title, cx, 275, 54, tone))
            # Traces terminate at pads outside the active data region.
            for side in (-1, 1):
                for i in range(3):
                    sx, sy = cx + side * 391, 466 + i * 32
                    ex, ey = cx + side * (260 + i * 19), sy + 54
                    static.add(path([(sx, sy), (ex + side * 54, sy), (ex, ey)], tone, 1.1, 0.22),
                               via(ex, ey, "#385059", 4))
        # Fixed-size state register, with etched package edges and pin pairs.
        for sign in (-1, 1):
            for r in range(5):
                static.add(box(1410 + sign * 185, 643 + (r - 2) * 24,
                               40, 10, "#447278", "#69999A", 0.7, 2))
        for i in range(8):
            static.add(box(1410 + (i - 3.5) * 38, 717, 13, 34, "#4D8583"))
        static.add(box(1410, 643, 344, 148, "#103B40", "#509F96", 1.4, 13),
                   box(1410, 643, 324, 128, "#092B34", "#28685F", 1.4, 9),
                   via(1266, 599, MINT, 4),
                   label("状态维度固定", 1410, 643, 38, "#C9FFEE"))
        # Each newly accepted position adds one item to the strip and one update.
        # Each new row can read up to itself. Bidirectional attention also opens future columns.
        stages = [VGroup() for _ in range(8)]
        pulses = []
        for i in range(8):
            x, u = 1055 + i * 97, 1410 + (i - 3.5) * 54
            static.add(box(x, 113, 80, 76, "#102433", "#365363", 1.5, 10),
                       box(u, 424, 44, 44, "#102D37", "#31535B", 1, 5))
            lead = [(u, 451), (u, 474), (1410 + (i - 3.5) * 38, 537),
                    (1410 + (i - 3.5) * 38, 569)]
            static.add(path(lead, "#31535B", 1.4))
            stages[i].add(
                box(x, 113, 80, 76, "#BCE8FD", r=10),
                label(str(i + 1), x, 113, 36, INK, MONO),
                box(u, 424, 44, 44, MINT, r=5), path(lead, MINT, 2.3))
            pulse = box(u, 451, 13, 13, PALE, r=5)
            pulses.append((pulse, lead))
            for j in range(8):
                if CAUSAL and i > j:
                    continue
                a, b = 510 + (i - 3.5) * 47, 539 + (j - 3.5) * 47
                static.add(box(a, b, 39, 39, "#202B31", "#414345", 1, 5))
                stages[max(i, j)].add(box(a, b, 39, 39, GOLD, r=5))
        # Keep the original four positions visible throughout.
        static.add(*stages[:4])
        dynamic.add(*stages[4:], *(pulse for pulse, _ in pulses[4:]))
        counts = {4: VGroup(label("?", 801, 113, 62, DIM, MONO),
                            label("?", 616, 827, 55, DIM, MONO),
                            label("?", 1516, 827, 55, DIM, MONO))}
        for cx, title, initial, col in ((510, "配对", 10 if CAUSAL else 16, GOLD), (1410, "更新", 4, MINT)):
            static.add(label(title, cx - 258, 827, 45), label(str(initial), cx - 106, 827, 62, PALE, MONO),
                       arrow(cx, 827, DIM))
        static.add(label("4", 600, 113, 69, PALE, MONO), arrow(702, 113, BLUE))
        for n in range(5, 9):
            counts[n] = VGroup(label(str(n), 801, 113, 69, BLUE, MONO),
                               label(str(n*(n+1)//2 if CAUSAL else n*n), 616, 827, 62, GOLD, MONO),
                               label(str(n), 1516, 827, 62, MINT, MONO))
        result = VGroup(box(792, 827, 135, 74, "#372B22", GOLD, 1.4, 13),
                        box(1692, 827, 135, 74, "#0C3435", MINT, 1.4, 13),
                        label("3.6 倍" if CAUSAL else "4 倍", 792, 827, 33, GOLD),
                        label("2 倍", 1692, 827, 39, MINT))
        # The geometry comes first, followed by the symbolic law next to each title.
        result.add(label("1+...+N" if CAUSAL else "N × N", 797, 275, 27, GOLD, MONO),
                   label("N", 1630, 275, 33, MINT, MONO))
        dynamic.add(*counts.values(), result)

        def at(frame):
            spacing = (LAST - FIRST) // 4
            n = min(8, 4 + max(0, (frame - FIRST + spacing) // spacing))
            for i in range(4, 8):
                elapsed = frame - FIRST - (i - 4) * spacing
                stages[i].set_opacity(np.clip((elapsed + 1) / 3, 0, 1))
                pulse, lead = pulses[i]
                frac = np.clip(elapsed / (spacing - 1), 0, 1)
                # Travel along the wire rather than diagonally across its bends.
                point = [np.interp(frac, (0.0, 0.2, 0.75, 1.0), coord) for coord in zip(*lead)]
                pulse.move_to(p(*point)).set_opacity(float(0 <= elapsed < spacing - 1))
            for key, value in counts.items():
                value.set_opacity(float(n == key))
            result.set_opacity(np.clip((frame - LAST + 8) / 8, 0, 1))

        still = os.getenv("MANIM_SHOT_FRAME")
        at(int(still) if still else 0)
        self.add(static, dynamic)
        if still is not None:
            return
        self.wait(FIRST / FPS)
        self.play(UpdateFromAlphaFunc(dynamic, lambda _, alpha: at(FIRST + round(alpha * (LAST - FIRST)))),
                  run_time=(LAST - FIRST) / FPS, rate_func=linear)
        self.wait((FRAMES - LAST) / FPS)
