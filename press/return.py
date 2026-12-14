"""The Return, a window for github.com/danschewy.

Run python3 -B press/return.py with Python 3.10+ to make both sizes and the signature.
Nothing is fetched. All distances in the plate are relative to the waterline.
"""

from base64 import b64encode
from collections import defaultdict
from itertools import pairwise
from math import cos, exp, floor, hypot, log, sin
from pathlib import Path
from random import Random
from struct import pack
from zlib import compress, crc32

from vesper import DISPLAY, SMALL

ASSETS = Path(__file__).resolve().parents[1] / "assets"
SILVER = "#d8e3ff"
GOLD = "#ffe4ce"
BLUE = "#a2b1ff"
ROSE = "#e19879"
DARK = "#0d1117"


def n(x):
    """A tenth of a unit is less than a pixel even at 8x."""
    return f"{x:.1f}".removesuffix(".0")


def xy(x, y):
    return f"{n(x)} {n(y)}"


def stops(palette):
    return "".join(
        f'<stop offset="{k}%" stop-color="{color}" stop-opacity="{a}"/>' for k, color, a in palette
    )


def linear(name, colors, direction=""):
    return f'<linearGradient id="{name}" {direction}>{stops(colors)}</linearGradient>'


def radial(name, color):
    return (
        f'<radialGradient id="{name}">'
        + stops(
            [(0, color, 1), (16, color, 0.8), (45, color, 0.36), (74, color, 0.09), (100, color, 0)]
        )
        + "</radialGradient>"
    )


def path(d, ink, opacity=1):
    return f'<path d="{d}" fill="{ink}" opacity="{opacity}"/>'


def use(name, x, y, scale=1, opacity=1):
    return (
        f'<use href="#{name}" transform="translate({xy(x, y)}) scale({scale})" '
        f'opacity="{opacity}"/>'
    )


def glow(x, y, w, h, name, opacity=1):
    return (
        f'<ellipse cx="{n(x)}" cy="{n(y)}" rx="{n(w)}" ry="{n(h)}" '
        f'fill="url(#{name})" opacity="{opacity}"/>'
    )


def group(name, contents):
    return f'<g class="{name}">{contents}</g>'


def caption(text, case, baseline, size, tracking, ink):
    parts = []
    pen = 0
    for c in text:
        width, d = case[c]
        if d:
            parts.append(f'<path transform="translate({pen})" d="{d}"/>')
        pen += width + tracking
    advance = pen - tracking
    return (
        f'<g fill="{ink}" transform="translate(0 {baseline}) scale({size / 1000} {-size / 1000}) '
        f'translate({-advance / 2})">' + "".join(parts) + "</g>"
    )


# Cubic spines and pressure from the five pen strokes of danbrand.nyc's DG.
# This impression takes a thinner nib and cuts light into each face.
NIB = [
    [
        (-258, -61, 0),
        (-185, -151, 24),
        (-157, -131, 29),
        (-116, -114, 29),
        (-55, -89, 29),
        (-33, -36, 33),
        (0, 0, 24),
        (42, 46, 23),
        (52, 109, 39),
        (112, 110, 33),
        (178, 111, 30),
        (187, 34, 32),
        (191, 1, 0),
    ],
    [
        (-247, 141, 0),
        (-192, 95, 29),
        (-177, 114, 34),
        (-122, 116, 31),
        (-62, 112, 31),
        (-41, 43, 33),
        (0, 0, 25),
        (43, -45, 26),
        (78, -115, 37),
        (147, -114, 33),
        (209, -114, 30),
        (239, -86, 18),
        (218, -49, 0),
    ],
    [
        (-246, 141, 0),
        (-179, 84, 32),
        (-183, 35, 42),
        (-157, -12, 31),
        (-135, -52, 32),
        (-129, -100, 11),
        (-102, -119, 0),
    ],
    [
        (100, 161, 0),
        (152, 140, 19),
        (179, 60, 31),
        (192, 24, 29),
        (198, 8, 19),
        (209, 3, 13),
        (237, -17, 0),
    ],
    [
        (83, 39, 0),
        (105, -7, 21),
        (128, 6, 30),
        (190, 1, 22),
        (211, -5, 18),
        (236, -15, 6),
        (255, -32, 0),
    ],
]
HEIGHT = 108
SCALE = 0.49


def bezier(knots, t):
    segments = (len(knots) - 1) // 3
    i = min(segments - 1, int(t * segments))
    t = max(0, min(1, t * segments - i))
    u = 1 - t
    return tuple(
        a * u**3 + 3 * b * u * u * t + 3 * c * u * t * t + d * t**3
        for a, b, c, d in zip(*knots[i * 3 : i * 3 + 4])
    )


def ribbon(knots, index):
    # An adjacent sample gives the tangent. Walk along the normal to draw
    # a family of nested ridges with a little torsion at each turn.
    steps = (len(knots) - 1) * 3
    spine = []
    for step in range(steps + 1):
        t = step / steps
        x, y, r = bezier(knots, t)
        x0, y0, _ = bezier(knots, t - 0.0001)
        x1, y1, _ = bezier(knots, t + 0.0001)
        dx, dy = x1 - x0, y1 - y0
        r *= 0.55 * (1 + 0.18 * sin(12 * t + index))
        bend = 0.52 * sin(t * 13 + index * 1.9) + 0.15 * cos(t * 21 + index)
        s = r / hypot(dx, dy)
        spine.append((x + 0.052 * y, y - 0.052 * x, -dy * s, dx * s, bend))

    def edge(q):
        line = []
        for x, y, nx, ny, bend in spine:
            offset = q + bend * (1 - q * q) * 0.72
            line.append((x + nx * offset, y + ny * offset))
        return line

    def trace(points):
        # Quadratic B-spline through midpoints avoids sharp facet edges.
        middle = "".join(
            xy(*a) + " " + xy((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) + " "
            for a, b in pairwise(points[1:-1])
        )
        return "Q" + middle + xy(*points[-2]) + " " + xy(*points[-1])

    def band(a, b):
        outer, inner = edge(a), edge(b)
        return "M" + xy(*outer[0]) + trace(outer) + trace(inner[::-1]) + "Z"

    parts = []
    for a, b, ink, opacity in [
        (-1, 1, "url(#quicksilver)", 1),
        (-0.958, 0.88, "url(#reverse)", 1),
        (-0.86, -0.72, "url(#glaze)", 0.95),
        (-0.55, 0.42, "url(#metal)", 1),
        (-0.46, 0.16, "url(#quicksilver)", 0.79),
        (-0.26, -0.17, "#ffffff", 0.63),
        (-0.024, 0.69, "url(#black)", 0.89),
        (0.64, 0.75, "url(#glaze)", 1),
        (0.88, 0.98, "url(#quicksilver)", 0.92),
    ]:
        parts.append(path(band(a, b), ink, opacity))
    return "".join(parts)


def engraving():
    curves = [ribbon(knots, i) for i, knots in enumerate(NIB)]
    return (
        f'<g transform="translate(0 {-HEIGHT}) scale({SCALE})">'
        + curves[1]
        + glow(0, 0, 85, 72, "shadow", 0.99)
        + curves[0]
        + curves[2]
        + curves[3]
        + curves[4]
        + "</g>"
    )


def polished():
    result = []
    for name, tones, direction in [
        (
            "quicksilver",
            ["#fff7ea", "#687285", "#f7faff", "#fdf1da", "#8d7f88", "#fff", "#b0c6fd", "#fff4de"],
            'x2="87%" y2="54%"',
        ),
        (
            "reverse",
            [
                "#50546e",
                "#141626",
                "#9aaacd",
                "#262436",
                "#0b0b15",
                "#98858a",
                "#343951",
                "#0f1019",
            ],
            'x2="26%" y2="88%"',
        ),
        (
            "metal",
            [
                "#212741",
                "#fff2da",
                "#202333",
                "#0a0b11",
                "#617299",
                "#11111a",
                "#fff7e1",
                "#283047",
            ],
            'x2="62%" y2="72%"',
        ),
        (
            "glaze",
            ["#ffbda0", "#fff", "#7786ac", "#e1e8ff", "#fafafa", "#c2d2ff", "#fff4dd", "#8996bc"],
            'x2="90%" y2="25%"',
        ),
        (
            "black",
            [
                "#191b21",
                "#3c3444",
                "#050507",
                "#8e9dbf",
                "#30333e",
                "#0b0b16",
                "#151423",
                "#070912",
            ],
            'x2="10%" y2="98%"',
        ),
    ]:
        result.append(
            linear(
                name,
                [(round(i * 100 / (len(tones) - 1)), c, 1) for i, c in enumerate(tones)],
                direction,
            )
        )
    return "".join(result)


def diffraction():
    result = []
    for kind, hue, halo in [("ice", "#eef6ff", "blue"), ("fire", "#fff2db", "peach")]:
        rays = "M-23 0 Q-.7 -.55 0 -1.2 Q.65 -.45 23 0 Q.7 .48 0 1.2 Q-.6 .46 -23 0Z"
        result.append(
            f'<g id="{kind}">'
            + glow(0, 0, 29, 29, halo, 0.32)
            + glow(0, 0, 9, 9, halo, 0.7)
            + glow(0, 0, 6, 6, "ivory", 0.72)
            + path(rays, hue, 0.77)
            + '<g transform="rotate(90) scale(.71 1)">'
            + path(rays, hue, 0.84)
            + '</g><g transform="rotate(45) scale(.28 .53)">'
            + path(rays, hue, 0.62)
            + '</g><g transform="rotate(-45) scale(.28 .53)">'
            + path(rays, hue, 0.62)
            + '</g><circle r="1.8" fill="#fffef9"/></g>'
        )
    return "".join(result)


def dots(points):
    # Zero-length subpaths share a round pen. Keep the SVG DOM small.
    pens = defaultdict(list)
    for x, y, diameter, ink, opacity in points:
        if opacity > 0.03:
            pens[ink, diameter, round(opacity * 10) / 10].append(f"M{xy(x, y)}h0")
    return "".join(
        f'<path stroke="{ink}" stroke-width="{diam}" opacity="{a}" '
        f'stroke-linecap="round" d="{"".join(pts)}"/>'
        for (ink, diam, a), pts in pens.items()
        if a
    )


def stars():
    rng = Random(2334)
    points = []
    for _ in range(862):
        x = rng.uniform(-500, 500)
        y = rng.uniform(-272, -5)
        weight = rng.random() ** 6
        alpha = (0.18 + 0.64 * weight) * rng.uniform(0.5, 1.1)
        points.append((x, y, 0.7 if weight < 0.3 else 1.25, rng.choice([SILVER, GOLD]), alpha))
    lights = [
        (-294, -152, 0.52),
        (-167, -209, 0.32),
        (-338, -70, 0.24),
        (174, -67, 0.44),
        (330, -204, 0.29),
        (230, -163, 0.58),
        (399, -111, 0.25),
        (-24, -207, 0.32),
        (-184, -93, 0.28),
        (127, -191, 0.2),
        (-379, -183, 0.29),
        (13, -37, 0.24),
    ]
    return dots(points) + group(
        "sigh",
        "".join(
            use("ice" if i % 3 else "fire", x, y, s, 0.83) for i, (x, y, s) in enumerate(lights)
        ),
    )


# Two sheets of dust pass at different distances. The short curves near the
# middle are steeper, so the light bunches at the fold before it opens again.
CURVES = [
    [
        (-526, -54),
        (-324, -184),
        (-240, -14),
        (-72, -16),
        (144, -19),
        (199, -189),
        (364, -154),
        (445, -134),
        (478, -100),
        (530, -109),
    ],
    [
        (-526, -184),
        (-376, -105),
        (-308, -5),
        (-129, -54),
        (62, -113),
        (187, 5),
        (317, -49),
        (397, -82),
        (441, -87),
        (530, -34),
    ],
]


def stream(side, k):
    offsets = [
        [62, 98, -68, 4, 20, -54, 40, 116, 40, -18],
        [-74, 53, 14, -13, -101, 61, 12, -52, 43, 34],
    ][side]
    return [
        (x + sin(i * 1.4 + k) * k * 39, y + k * offsets[i] + k * k * 19 * cos(i * 3 + side))
        for i, (x, y) in enumerate(CURVES[side])
    ]


def filaments(side):
    rng = Random(9921 + side)
    hue = GOLD if not side else SILVER
    parts = []
    points = []
    count = 13 - side
    for i in range(count):
        k = ((i / (count - 1)) - 0.5) * 1.7
        knots = stream(side, k)
        d = "M" + xy(*knots[0]) + "C" + " ".join(xy(*p) for p in knots[1:])
        parts.append(f'<path d="{d}" opacity="{rng.uniform(0.09, 0.34):.2f}"/>')
        for j in range(177):
            t = rng.random()
            x, y = bezier(knots, t)
            spread = rng.random() ** 2.9
            y += rng.gauss(0, 28 * spread + 0.55)
            a = (0.13 + 0.88 * rng.random() ** 3) * (1 - 0.48 * spread)
            if abs(x) < 112:
                a *= 0.34
            points.append((x, y, 0.79 if rng.random() < 0.87 else 1.53, hue, a))
    strokes = (
        f'<g fill="none" stroke="url(#veil{side})" stroke-width=".83">' + "".join(parts) + "</g>"
    )
    return group("far" if side else "near", strokes + dots(points))


def mist():
    result = [
        glow(0, -109, 490, 298, "shade", 0.75),
        glow(-210, -77, 274, 171, "violet", 0.17),
        glow(282, -117, 230, 146, "rose", 0.15),
        glow(40, -108, 201, 185, "blue", 0.09),
        glow(0, -9, 478, 111, "peach", 0.14),
        glow(0, 2, 307, 71, "rose", 0.19),
        glow(-36, -5, 239, 47, "peach", 0.18),
    ]
    return "".join(result)


# Bake the atmospheric scattering once. An indexed field of translucent
# pigment takes far less space than thousands of soft ellipses. No SVG filter
# or animation ever has to recalculate the noise.
def pigment(rows, colors):
    def chunk(kind, data):
        return pack(">I", len(data)) + kind + data + pack(">I", crc32(kind + data))

    width, height = len(rows[0]), len(rows)
    rgb = bytes(c for color in colors for c in color[:3])
    alpha = bytes(color[3] for color in colors)
    scanlines = b"".join(b"\0" + bytes(row) for row in rows)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", pack(">2I5B", width, height, 8, 3, 0, 0, 0))
        + chunk(b"PLTE", rgb)
        + chunk(b"tRNS", alpha)
        + chunk(b"IDAT", compress(scanlines, 9))
        + chunk(b"IEND", b"")
    )
    return "data:image/png;base64," + b64encode(png).decode()


def weather():
    rng = Random(3650)
    grid = [rng.random() for _ in range(65536)]

    def noise(x, y):
        i, j = floor(x), floor(y)
        u, v = x - i, y - j
        u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
        k = i + 257 * j
        a = grid[k & 65535] * (1 - u) + grid[(k + 1) & 65535] * u
        b = grid[(k + 257) & 65535] * (1 - u) + grid[(k + 258) & 65535] * u
        return a * (1 - v) + b * v - 0.5

    def band(z):
        return exp(-z * z)

    # The crease is illuminated on one face, folded out of the light on
    # the other. A coarser current carries the fine grains with it.
    def cloud(x, y):
        a = noise(x * 0.009, y * 0.014)
        b = noise(x * 0.019 + a, y * 0.035 + a)
        c = noise(x * 0.048 + b, y * 0.056 + b)
        d = noise(x * 0.114, y * 0.14)
        e = noise(x * 0.26, y * 0.26)
        f = a + 0.68 * b + 0.48 * c + 0.32 * d + 0.22 * e
        u = y + 29 * f
        left = (u + 139 - 0.26 * x + 43 * cos(x * 0.012 + 0.2)) / 76
        right = (u + 40 + 0.46 * x + 35 * cos(x * 0.019)) / 68
        mist = (0.55 * band(left) + 0.36 * band(right)) * max(0, 0.71 + f) ** 1.7
        mist *= (1 - 0.91 * band((left - 0.25 + f * 0.13) * 6)) * (
            1 - 0.75 * band((right - 0.21) * 9)
        )
        mist += 0.42 * band((y + 28 + a * 10 + b * 16) / 23) * (0.65 - 0.64 * f)
        mist *= min(1, abs(y / 16), max(0, (y + 262) / 60))
        mist *= 1 - 0.94 * band(x / 159)
        return min(40, round(mist * 24))

    # The near ripples are long enough to separate their crests. Each
    # specular highlight is displaced in proportion to the local slope.
    def surface(x, y):
        k = 1 + y * 0.037
        u, v = x / (16 * k), 128 * log(1 + y * 0.037)
        a = noise(u, v)
        b = noise(u * 2.25 + a, v * 1.63)
        c = noise(u * 7.3, v * 2.61 + b)
        slope = 0.69 * a + 0.38 * b + 0.22 * c
        caustic = max(0, 0.61 + slope) ** 3
        sky = band(x / 285) * exp(-y / 35)
        halo = band((x + sin(y * 0.28) * 9) / 100) * exp(-y / 44)
        water = (sky + 0.74 * halo) * caustic
        return min(40, round(32 * water))

    rows = []
    for j in range(-135, 80):
        row = []
        for i in range(-300, 300):
            x, y = i * 5 / 3, j * 2
            value = cloud(x, y) if y < 0 else surface(x, y)
            # Six temperature steps with a soft transition through silver.
            hue = min(1, max(0, (x + 20 + sin(y * 0.02) * 41) / 274))
            hue += (1 - hue) * min(1, max(0, 1 + y / 94)) ** 2
            row.append(value + 41 * round(5 * hue) if value else 0)
        rows.append(row)

    palette = [
        (164 + 18 * k, 177 + 2 * k, 252 - 22 * k, round(2.93 * i))
        for k in range(6)
        for i in range(41)
    ]
    return (
        f'<image x="-500" y="-270" width="1000" height="430" '
        f'preserveAspectRatio="none" href="{pigment(rows, palette)}"/>'
    )


def emulsion():
    rng = Random(529)
    tile = [[rng.randrange(4) for _ in range(128)] for _ in range(128)]
    ink = [(255, 253, 242, i) for i in (0, 2, 4, 7)]
    return (
        '<defs><pattern id="grain" width="128" height="128" patternUnits="userSpaceOnUse">'
        f'<image width="128" height="128" href="{pigment(tile, ink)}"/>'
        '</pattern></defs><path d="M-500-260H500V182H-500Z" fill="url(#grain)"/>'
    )


def shore():
    result = [
        glow(0, -0.75, 420, 13, "rose", 0.35),
        glow(0, -0.6, 292, 5, "peach", 0.57),
        glow(0, 0, 240, 1.48, "ivory", 0.94),
        glow(-188, -0.8, 97, 2.5, "blue", 0.47),
        glow(108, -1, 64, 1.7, "peach", 0.6),
    ]
    rng = Random(540)
    for i in range(20):
        x = rng.gauss(0, 183)
        result.append(
            glow(
                x,
                -rng.uniform(0.8, 10),
                rng.uniform(22, 99),
                rng.uniform(1, 4),
                "ivory" if i % 2 else "peach",
                0.09,
            )
        )
    return "".join(result)


def water():
    rng = Random(119)
    # Fold the original spines, then sample their intersections with the
    # water. With distance each image is broken into shorter, finer facets.
    segments = []
    for curve in NIB:
        samples = [bezier(curve, i / 72) for i in range(73)]
        for p, q in pairwise(samples):
            x, y, r = p
            x2, y2, _ = q
            segments.append(
                (
                    (x + 0.052 * y) * SCALE,
                    HEIGHT - (y - 0.052 * x) * SCALE,
                    r * SCALE,
                    (x2 + 0.052 * y2) * SCALE,
                    HEIGHT - (y2 - 0.052 * x2) * SCALE,
                )
            )

    def ripples(which):
        strokes = defaultdict(list)

        def line(x, y, w, color, alpha):
            if alpha < 0.055:
                return
            width = 0.6 if y < 49 or rng.random() < 0.68 else 1.2
            # Very short facets are straight. The longer ones carry part of a crest.
            if w < 5.5 or y < 12:
                stroke = f"h{n(w)}"
            else:
                rise = (0.26 + 0.017 * y) * sin(0.077 * x + 0.51 * y)
                stroke = f"q{xy(w * 0.45, rise)} {xy(w, 0.41 * rise)}"
            strokes[color, width, round(alpha * 10) / 10].append(f"M{xy(x - w / 2, y)}{stroke}")

        for _ in range(630):
            t = rng.random() ** 1.7
            y = t * 136
            x = rng.gauss(0, 175 + 44 * t)
            gain = exp(-((x / 280) ** 2) - 3 * t)
            w = (0.5 + t * 2) * rng.uniform(1, 23)
            color = rng.choice([DARK, "#151019", ROSE, GOLD])
            line(x, y, w, color, gain * rng.uniform(0.08, 0.66))
        for i in range(112):
            y = (i + rng.random()) * 1.18 + 12
            depth = y / 152
            ray = (y + rng.gauss(0, 1 + depth * 6)) / 0.79
            tide = rng.gauss(0, 1 + depth * 6)
            for x1, y1, r, x2, y2 in segments:
                if not (min(y1, y2) <= ray < max(y1, y2)):
                    continue
                x = x1 + (x2 - x1) * (ray - y1) / (y2 - y1) + tide
                alpha = (0.5 + rng.random() ** 2) * (1 - depth**1.77) ** 1.63
                for _ in range(rng.randint(1, 3)):
                    xx = x + rng.gauss(0, r * 0.48 + depth * 4)
                    length = rng.uniform(0.7, 10) * (0.55 + depth * 1.45)
                    line(
                        xx,
                        y + rng.uniform(-0.37, 0.37),
                        length,
                        rng.choice([SILVER, GOLD, BLUE]),
                        alpha * rng.uniform(0.18, 0.84),
                    )
        return group(
            which,
            "".join(
                f'<path d="{"".join(lines)}" stroke="{hue}" stroke-width="{weight}" '
                f'stroke-linecap="round" opacity="{a:.2f}"/>'
                for (hue, weight, a), lines in strokes.items()
            ),
        )

    return (
        '<path d="M-500 0H500V200H-500Z" fill="url(#lake)"/>'
        + glow(0, 0, 280, 86, "rose", 0.19)
        + glow(0, 0, 128, 79, "peach", 0.14)
        + glow(-57, 61, 43, 91, "blue", 0.13)
        + glow(61, 56, 47, 89, "blue", 0.12)
        + ripples("wash")
        + ripples("wake")
    )


def definitions():
    colors = {
        "shade": "#1f111c",
        "peach": "#ffc187",
        "rose": "#d59091",
        "blue": "#a1afff",
        "violet": "#868bdf",
        "shadow": "#060607",
        "ivory": "#fff7ef",
    }
    parts = [radial(name, color) for name, color in colors.items()]
    parts += [polished(), diffraction()]
    vertical = 'x2="0" y2="1"'
    parts.append(
        linear(
            "lake",
            [
                (0, "#352630", 1),
                (5, "#2d212e", 1),
                (13, "#201c29", 1),
                (31, "#131423", 1),
                (56, "#0c0d13", 1),
                (86, "#09080b", 1),
            ],
            vertical,
        )
    )
    for side, hue in enumerate([ROSE, BLUE]):
        parts.append(
            linear(
                f"veil{side}",
                [
                    (0, hue, 0),
                    (22, hue, 1),
                    (43, hue, 0.34),
                    (55, hue, 0.1),
                    (79, hue, 1),
                    (100, hue, 0),
                ],
            )
        )
    return "".join(parts)


# Twenty seconds. At first the two lights have independent bearings.
# At 6.6 s they share a latitude. The water lets them go a little later.
MOTION = """
    .left {opacity:.84}
    .right {opacity:.8}
    .wake {opacity:.54}
    .wash {opacity:.87}
    .echo {opacity:.6}
    .gleam {opacity:.31}
    .patina {opacity:.73}
    @media (prefers-reduced-motion: no-preference) {
      .left {animation:left 20s ease-in-out infinite}
      .right {animation:right 20s ease-in-out infinite}
      .gleam {animation:gleam 20s ease-in-out infinite}
      .echo {animation:echo 20s ease-in-out infinite}
      .patina {animation:sigh 9s ease-in-out infinite alternate-reverse}
      .sigh {animation:sigh 6s ease-in-out infinite alternate}
      .near {animation:near 19s ease-in-out infinite alternate}
      .far {animation:far 23s ease-in-out infinite alternate}
      .wash {animation:wash 4.8s ease-in-out infinite alternate}
      .wake {animation:wake 3.8s ease-in-out infinite alternate}
    }
    /* A picture source can also select the still directly. */
    #still:target * {animation:none}
    @media (prefers-reduced-motion: reduce) {
      * {animation:none}
    }
    @keyframes left {
      0%,100% {transform:translate(-17px,-12px);opacity:.88}
      17% {transform:translate(-11px,-6px);opacity:.52}
      33%,40% {transform:translate(0,0);opacity:1}
      41.6% {transform:translate(0,0);opacity:.06}
      44% {transform:translate(1px,0);opacity:.88}
      66% {transform:translate(10px,10px);opacity:.12}
      78% {transform:translate(2px,2px);opacity:.26}
    }
    @keyframes right {
      0%,100% {transform:translate(23px,24px);opacity:.21}
      17% {transform:translate(6px,6px);opacity:.76}
      33%,40% {transform:translate(0,0);opacity:1}
      41.9% {transform:translate(0,0);opacity:.09}
      44% {transform:translate(-1px,0);opacity:.76}
      68% {transform:translate(-8px,-11px);opacity:.43}
      84% {transform:translate(9px,-14px);opacity:.72}
    }
    @keyframes gleam {
      0%,100% {opacity:.06}
      32% {opacity:.2}
      41% {opacity:.64}
      49% {opacity:.09}
    }
    @keyframes echo {
      0%,100% {opacity:.08}
      36% {opacity:.64}
      43% {opacity:.94}
      47% {opacity:.43}
      58% {opacity:.04}
    }
    @keyframes sigh {from {opacity:.51} to {opacity:.94}}
    @keyframes near {from {transform:translate(-6px,2px)} to {transform:translate(7px,-6px)}}
    @keyframes far {from {transform:translate(7px,-4px)} to {transform:translate(-7px,6px)}}
    @keyframes wash {from {transform:translate(-1px,0);opacity:.96} to {transform:translate(2px,1px);opacity:.45}}
    @keyframes wake {from {transform:translate(2px,-1px);opacity:.32} to {transform:translate(-2px,1.4px);opacity:.83}}
"""


def answer():
    lights = []
    echo = []
    rng = Random(561)
    for name, x, kind, hue in [("left", -39, "fire", "peach"), ("right", 39, "ice", "blue")]:
        y = -112
        lights.append(group(name, glow(x, y, 54, 39, hue, 0.19) + use(kind, x, y, 0.87)))
        echo.append(glow(x, 70, 21, 54, hue, 0.27))
        for _ in range(17):
            dx = x + rng.gauss(0, 4)
            dy = rng.gauss(72, 8)
            echo.append(glow(dx, dy, rng.uniform(3, 13), 0.85, "ivory", 0.65))
    # The light leaves the silver, then the water. There is a short interval
    # when the two reflections seem to have no source.
    gleam = (
        glow(-13, -118, 23, 30, "peach", 0.45)
        + glow(14, -94, 26, 26, "blue", 0.53)
        + glow(0, 0, 112, 8, "ivory", 0.48)
    )
    return "".join(lights) + group("gleam", gleam) + group("echo", "".join(echo))


def spindrift():
    # A few grains escape the pen. At the two extremities, the silver
    # passes into the long filaments beyond the edge of the plate.
    rng = Random(614)
    dust = []
    for knots in NIB:
        for _ in range(149):
            t = rng.random()
            x, y, r = bezier(knots, t)
            k = rng.choice((-1, 1))
            offset = 0.26 * r * k + rng.gauss(0, 3.5)
            x1, y1, _ = bezier(knots, t - 0.001)
            x2, y2, _ = bezier(knots, t + 0.001)
            radius = offset / hypot(x2 - x1, y2 - y1)
            u = (x + 0.052 * y) * SCALE + (y2 - y1) * radius
            v = (y - 0.052 * x) * SCALE - (x2 - x1) * radius - HEIGHT
            dust.append((u, v, 0.72, SILVER, 0.13 + 0.56 * rng.random() ** 3))
    light = (
        glow(-69, -159, 32, 23, "blue", 0.25)
        + glow(64, -54, 45, 24, "peach", 0.18)
        + glow(-8, -112, 32, 35, "violet", 0.19)
    )
    return group("patina", dots(dust) + light)


def plate():
    return (
        '<path fill="#09080b" d="M-500-274H500V209H-500Z"/>'
        + mist()
        + water()
        + weather()
        + stars()
        + filaments(0)
        + filaments(1)
        + shore()
        + engraving()
        + spindrift()
        + answer()
        + emulsion()
    )


def frame(width):
    edge = [(0, DARK, 1), (4, DARK, 0.93), (10, DARK, 0.6), (19, DARK, 0.18), (31, DARK, 0)]
    edge += [(100 - k, col, a) for k, col, a in reversed(edge)]
    top = [
        (0, DARK, 1),
        (6, DARK, 0.87),
        (20, DARK, 0.03),
        (35, DARK, 0),
        (64, DARK, 0),
        (83, DARK, 0.15),
        (93, DARK, 0.8),
        (100, DARK, 1),
    ]
    return (
        "<defs>"
        + linear("edges", edge)
        + linear("end", top, 'x2="0" y2="1"')
        + "</defs>"
        + "".join(
            f'<rect x="{-width // 2}" y="-260" width="{width}" height="442" fill="url(#{name})"/>'
            for name in ("edges", "end")
        )
    )


def print_svg(exposure, small):
    width = 600 if small else 1000
    x0 = -width // 2
    file = ASSETS / ("return-small.svg" if small else "return.svg")
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" id="still" viewBox="{x0} -260 {width} 442" width="{width}" height="442">
<title>The Return · Daniel Gildenbrand</title>
<desc>A silver DG above dark water. Two lights fall into alignment, then slip apart.</desc>
<style>{MOTION}</style>
<defs>{definitions()}</defs>
{exposure}
{frame(width)}
</svg>
"""
    write_svg(file, svg)


def signature(dark):
    # GitHub replaces the full media query of any source that declares a
    # color scheme. Give the signature its own picture so that switching
    # themes can never override the crop or the still frame of the plate.
    theme = "dark" if dark else "light"
    ink, accent = ("#efe6de", "#d4b8a9") if dark else ("#181820", "#735648")
    baseline = 54 if dark else 63
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="-300 0 600 145" width="486" height="117">
<title>Daniel Gildenbrand · danbrand.nyc</title>
{caption("Daniel Gildenbrand", DISPLAY, baseline, 43, 7, ink)}
{caption("danbrand.nyc", SMALL, baseline + 45, 25, 90, accent)}
</svg>
"""
    write_svg(ASSETS / f"signature-{theme}.svg", svg)


def write_svg(file, svg):
    if len(svg.encode()) > 300000:
        raise ValueError(f"{file.name} exceeds the plate budget ({len(svg)} bytes)")
    file.write_text(svg, encoding="utf-8")
    print(f"{file.name}   {file.stat().st_size:,} bytes")


if __name__ == "__main__":
    ASSETS.mkdir(exist_ok=True)
    scene = plate()
    for small in (False, True):
        print_svg(scene, small)
    for dark in (False, True):
        signature(dark)
