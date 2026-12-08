"""RSL fingerspelling handshapes, written from the project's alphabet chart
(frontend/public/images/rsl-alphabet). The video clips of the letters come
from different signers and small hands in the frame, so the tracked fingers
are unreliable; each letter is described here instead and solve_video.py
builds the hand from it: finger bends, thumb place, where the fingers point
and the palm faces, and the letter's movement.

Coordinates: a right hand in its own palm frame, unit = wrist to the middle
knuckle. x: from the little finger toward the index, y: along the fingers,
z: out of the palm (the palm side). Orientation is given in camera axes of
the alphabet videos: x right, y down, z away from the camera.
"""
import math
import numpy as np

S = (0, 0, 0)          # straight
C = (85, 100, 60)      # curled into the palm
HALF = (40, 80, 40)    # loosely bent
HOOK = (5, 90, 60)     # straight from the knuckle, bent at the middle joint
DOWN, UP = (0, 1, 0), (0, -1, 0)
VIEWER, BODY = (0, 0, -1), (0, 0, 1)   # palm toward the camera / toward the signer
LEFT, RIGHT = (-1, 0, 0), (1, 0, 0)    # as seen in the picture

MCP = {"I": (0.30, 0.95), "M": (0.0, 1.0), "R": (-0.25, 0.95), "P": (-0.48, 0.85)}
LEN = {"I": (0.45, 0.27, 0.20), "M": (0.50, 0.30, 0.21), "R": (0.47, 0.28, 0.20), "P": (0.37, 0.22, 0.18)}
SPREAD0 = {"I": 6, "M": 0, "R": -6, "P": -12}


# A living hand is never ruler-straight: a little bend that grows toward the
# little finger (index least). Without it the letters looked robotic.
TONE = {"I": (3, 5, 3), "M": (4, 7, 4), "R": (6, 9, 5), "P": (8, 11, 6)}


def finger(f, flex, spread=None):
    flex = [v + t * (1 - min(1.0, abs(v) / 70)) for v, t in zip(flex, TONE[f])]
    s = math.radians(SPREAD0[f] if spread is None else spread)
    x0, y0 = MCP[f]
    pts, p, th = [], np.array([x0, y0, 0.0]), 0.0
    pts.append(p.copy())
    for k in range(3):
        th += math.radians(flex[k])
        d = np.array([math.sin(s) * math.cos(th), math.cos(s) * math.cos(th), math.sin(th)])
        p = p + d * LEN[f][k]
        pts.append(p.copy())
    return pts


def thumb(kind, fingers):
    """Thumb joints 1-4 for a placement name; may use the finger points."""
    base = np.array([0.32, 0.22, 0.12])
    if kind == "side":      # straight out to the index side
        tip = [np.array([0.62, 0.42, 0.10]), np.array([0.86, 0.56, 0.08]), np.array([1.06, 0.68, 0.06])]
    elif kind == "up":      # along the side of the index, pointing up (fist А)
        tip = [np.array([0.50, 0.48, 0.22]), np.array([0.56, 0.74, 0.26]), np.array([0.56, 0.96, 0.26])]
    elif kind == "oppose":  # curved out from the palm, opposite the fingertips (С)
        # in the fingers' curl plane (x ~ 0), well out on the palm side: with
        # the fingers arching over it the hand reads as a «С»
        tip = [np.array([0.36, 0.38, 0.45]), np.array([0.24, 0.52, 0.78]), np.array([0.12, 0.70, 1.02])]
    elif kind == "across":  # folded over the palm
        tip = [np.array([0.40, 0.48, 0.30]), np.array([0.20, 0.60, 0.40]), np.array([0.02, 0.66, 0.44])]
    else:                   # tip on a finger point: "I3", "M2", "R1"... (finger, joint)
        target = np.array(fingers[kind[0]][int(kind[1])]) + np.array([0.0, 0.0, 0.08])
        mid = (base + target) / 2 + np.array([0.18, -0.05, 0.10])
        tip = [base + (mid - base) * 0.75, mid + (target - mid) * 0.55, target]
    return [base] + tip


def letter(fingers, thumb_kind, point=UP, palm=VIEWER, spreads=None, move=None, twist=0):
    return {"fingers": fingers, "thumb": thumb_kind, "point": point, "palm": palm,
            "spreads": spreads or {}, "move": move, "twist": twist}


T = lambda a, b, c=0: (a, b, c)  # direction helper (camera axes)
# Alex's knuckles sit ~3 cm apart: fingers meant to press together converge.
TOGETHER2 = {"I": -5, "M": 5}
TOGETHER3 = {"I": -5, "M": 0, "R": 5}
TOGETHER4 = {"I": -5, "M": -1, "R": 4, "P": 8}
# Movements (shoulder widths in the picture, x right, y down), played in the
# middle of the clip: "circle", "z", "down", "upleft", "right", "arc", "shake".
SPECS = {
    "А": letter({"I": C, "M": C, "R": C, "P": C}, "up", palm=RIGHT),
    "Б": letter({"I": S, "M": (60, 70, 30), "R": C, "P": C}, "M2", move="circle"),
    "В": letter({"I": S, "M": S, "R": S, "P": S}, "side", spreads=TOGETHER4),
    "Г": letter({"I": S, "M": C, "R": C, "P": C}, "side", point=T(-0.5, 0.85), palm=BODY),
    "Д": letter({"I": S, "M": S, "R": C, "P": C}, "R2", palm=T(0.5, 0, -0.85), spreads=TOGETHER2, move="circle"),
    "Е": letter({"I": (35, 95, 50), "M": (35, 95, 50), "R": (35, 95, 50), "P": (35, 95, 50)}, "M3"),
    "Ё": letter({"I": (35, 95, 50), "M": (35, 95, 50), "R": (35, 95, 50), "P": (35, 95, 50)}, "M3", move="shake"),
    "Ж": letter({"I": (35, 10, 5), "M": (35, 10, 5), "R": (35, 10, 5), "P": (35, 10, 5)}, "M3", point=LEFT, palm=DOWN),
    "З": letter({"I": S, "M": C, "R": C, "P": C}, "M2", point=T(-0.35, -0.94), move="z"),
    # И, Й: ring and little finger up together; index and middle folded under the thumb
    "И": letter({"I": C, "M": C, "R": S, "P": S}, "M2", spreads={"R": -10, "P": -6}),
    "Й": letter({"I": C, "M": C, "R": S, "P": S}, "M2", spreads={"R": -10, "P": -6}, twist=35),
    "К": letter({"I": S, "M": (10, 15, 5), "R": C, "P": C}, "M1", spreads={"I": 4, "M": -4}, move="upleft"),
    "Л": letter({"I": S, "M": S, "R": C, "P": C}, "R2", point=DOWN, palm=BODY, spreads={"I": 9, "M": -9}),
    "М": letter({"I": S, "M": S, "R": S, "P": C}, "P2", point=DOWN, palm=BODY, spreads={"I": 9, "M": 0, "R": -9}),
    "Н": letter({"I": S, "M": S, "R": C, "P": C}, "R2", spreads={"I": 12, "M": -10}),
    "О": letter({"I": (30, 60, 35), "M": (30, 55, 30), "R": (30, 50, 30), "P": (30, 45, 25)}, "I3", palm=RIGHT),
    "П": letter({"I": S, "M": S, "R": C, "P": C}, "R2", point=DOWN, palm=BODY, spreads=TOGETHER2),
    "Р": letter({"I": S, "M": (25, 35, 15), "R": C, "P": C}, "M3"),
    "С": letter({"I": (30, 55, 35), "M": (30, 55, 35), "R": (30, 55, 35), "P": (30, 55, 35)}, "oppose", point=UP, palm=LEFT, spreads={"I": -3, "M": 0, "R": 3, "P": 6}),  # palm to the side: the viewer sees a «С» opening left, as in the chart
    "Т": letter({"I": S, "M": S, "R": S, "P": C}, "P2", point=DOWN, palm=BODY, spreads=TOGETHER3),
    "У": letter({"I": C, "M": C, "R": C, "P": S}, "side", point=T(0.45, -0.89)),
    "Ф": letter({"I": (70, 40, 20), "M": (70, 40, 20), "R": (70, 40, 20), "P": (70, 40, 20)}, "M3", palm=RIGHT),
    "Х": letter({"I": HOOK, "M": C, "R": C, "P": C}, "M2"),
    "Ц": letter({"I": S, "M": S, "R": C, "P": C}, "R2", spreads=TOGETHER2, move="down"),
    "Ч": letter({"I": (55, 55, 25), "M": (55, 55, 25), "R": C, "P": C}, "I3", palm=RIGHT),
    "Ш": letter({"I": S, "M": S, "R": S, "P": C}, "P2", spreads={"I": -1, "M": 0, "R": 1}),
    "Щ": letter({"I": S, "M": S, "R": S, "P": C}, "P2", spreads={"I": -1, "M": 0, "R": 1}, move="down"),
    "Ъ": letter({"I": HOOK, "M": HOOK, "R": C, "P": C}, "side", point=LEFT, palm=DOWN, move="arc"),
    "Ы": letter({"I": S, "M": C, "R": C, "P": S}, "M2", move="right"),
    "Ь": letter({"I": S, "M": C, "R": C, "P": C}, "side", point=T(-0.3, -0.95), move="arc"),
    "Э": letter({"I": (20, 60, 40), "M": C, "R": C, "P": C}, "side", point=LEFT, palm=T(0, 0.3, -0.95)),
    "Ю": letter({"I": S, "M": HALF, "R": C, "P": C}, "M3", point=T(-0.4, -0.92)),
    "Я": letter({"I": (-8, 0, 0), "M": (18, 8, 0), "R": C, "P": C}, "R2", point=T(0.2, -0.98), spreads={"I": -12, "M": 13})  # crossed: middle over the index on the palm side,
}


def local_points(spec):
    """21 hand points (MediaPipe order) in the palm frame."""
    fingers = {f: finger(f, spec["fingers"][f], spec["spreads"].get(f)) for f in "IMRP"}
    th = thumb(spec["thumb"], fingers)
    pts = [np.zeros(3)] + th
    for f in "IMRP":
        pts += fingers[f]
    return np.array(pts)


def orientation(spec, u):
    """Columns x, y, z of the palm frame in camera axes, at clip phase u."""
    y = np.array(spec["point"], float)
    y /= np.linalg.norm(y)
    n = np.array(spec["palm"], float)
    n = n - y * n.dot(y)
    if np.linalg.norm(n) < 1e-6:
        n = np.array([0.0, 0.0, -1.0]) - y * (-y[2])
    n /= np.linalg.norm(n)
    if spec["twist"]:  # Й: the hand turns about the fingers and back
        a = math.radians(spec["twist"]) * math.sin(math.pi * phase(u))
        n = n * math.cos(a) + np.cross(y, n) * math.sin(a)
    x = np.cross(y, n)
    # a living hand is never frozen: a slow sway of ~2° about the knuckle line
    a = math.radians(2.0) * math.sin(2 * math.pi * 1.3 * u + 0.7)
    y, n = y * math.cos(a) + n * math.sin(a), n * math.cos(a) - y * math.sin(a)
    return np.stack([x, y, n], 1)


def phase(u, a=0.3, b=0.8):
    t = min(1.0, max(0.0, (u - a) / (b - a)))
    return t * t * (3 - 2 * t)


def offset(spec, u):
    """Wrist offset (shoulder widths, picture axes) at clip phase u."""
    return _move(spec, u) + np.array([0.006 * math.sin(2 * math.pi * 0.9 * u), 0.008 * math.sin(2 * math.pi * 1.1 * u + 1.0)])


def _move(spec, u):
    m, t = spec["move"], phase(u)
    if m == "circle":
        a = 2 * math.pi * t
        return np.array([0.06 * math.sin(a), 0.06 * (1 - math.cos(a))]) * (1 if 0 < t < 1 else 0)
    if m == "z":  # right, down-left, right
        pts = [(0, 0), (0.16, 0), (0, 0.14), (0.16, 0.14)]
        k = min(2, int(t * 3))
        f = t * 3 - k
        p0, p1 = np.array(pts[k]), np.array(pts[k + 1])
        return p0 + (p1 - p0) * f - np.array([0.08, 0.07])
    if m == "down":
        return np.array([0.0, 0.14 * t])
    if m == "upleft":
        return np.array([-0.08 * t, -0.08 * t])
    if m == "right":
        return np.array([0.14 * t, 0.0])
    if m == "arc":
        return np.array([0.14 * t, -0.06 * math.sin(math.pi * t)])
    if m == "shake":
        return np.array([0.04 * math.sin(4 * math.pi * t), 0.0])
    return np.zeros(2)
