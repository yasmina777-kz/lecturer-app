"""Solve Alex's skeleton directly from video landmarks (MediaPipe pose + hands,
ml/rsl/capture_motion.py), with game-style anatomical limits.

  Blender -b art/realistic-male/build/avatar.blend --python art/realistic-male/solve_video.py -- all | <ids>
  env BATCH=i/n splits the work.

Per frame:
  * arms: shoulder/elbow/wrist directions; bone lengths stay the avatar's own
    (no stretching), elbow twist from the bend plane, forearm takes part of the
    wrist roll (pronation) like a real forearm;
  * hand: palm frame from wrist / index / middle / pinky knuckles;
  * fingers: flexion per joint and spread at the knuckle, clamped to human
    ranges; neighbouring fingers may not sweep past each other; spread closes
    as the hand makes a fist. This is what stops fingers crossing;
  * torso / head: small rotations relative to the signer's own neutral pose.
Landmarks are smoothed in time, short tracking gaps are filled, and every clip
eases from and back to the same relaxed pose so words join seamlessly.
"""
from pathlib import Path
import bpy, json, math, os, sys
import numpy as np
from mathutils import Vector, Matrix, Quaternion

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("MOTION_DIR", ROOT / "ml/rsl/data/motion"))
OUT = Path(os.environ.get("AVATAR_OUT", ROOT / "frontend/public/avatars/alex"))
OUT.mkdir(parents=True, exist_ok=True)
P = "mixamorig:"
FPS = 30
HOLD = int(0.1 * FPS)   # relaxed pose held at both ends
TRANS = int(0.3 * FPS)  # move into / out of the sign
rig = bpy.data.objects["Avatar"]
W = rig.matrix_world.copy()
bones = rig.data.bones
order = []
def walk(b):
    order.append(b.name)
    for c in b.children:
        walk(c)
for b in bones:
    if b.parent is None:
        walk(b)
rest = {n: W @ bones[n].matrix_local for n in order}
restq = {n: rest[n].to_quaternion() for n in order}
parent = {n: bones[n].parent.name if bones[n].parent else None for n in order}
head = {n: rest[n].translation.copy() for n in order}
Y = Vector((0, 1, 0))
cv = lambda p: Vector((p[0], p[2], -p[1]))
FINGERS = {"Index": [5, 6, 7, 8], "Middle": [9, 10, 11, 12], "Ring": [13, 14, 15, 16], "Pinky": [17, 18, 19, 20]}
THUMB = [1, 2, 3, 4]
SPREAD = {"Index": (-5, 22), "Middle": (-8, 8), "Ring": (-20, 5), "Pinky": (-32, 0)}  # degrees, + toward the index side, from the palm axis
FLEX_MAX = (90, 105, 80)
FLEX_MIN = (-15, -5, -5)  # a little hyperextension, as real fingers allow
# Signed bend about the palm's side axis (index − pinky) is + toward the palm
# for the right hand and − for the left (measured on 2 000+ tracked hands).
FLEX_SIGN = {"Right": 1, "Left": -1}


def look(q, d):
    if d.length < 1e-6:
        return q.copy()
    return (q @ Y).rotation_difference(d.normalized()) @ q


def frame(f, a):
    y = f.normalized()
    x = (a - y * a.dot(y)).normalized()
    return Matrix((x, y, x.cross(y))).transposed()


def limit(q, ref, deg):
    d = ref.rotation_difference(q)
    ang = d.angle
    if ang <= math.radians(deg):
        return q
    return ref.slerp(q, math.radians(deg) / ang)


def frac(q, t):
    return Quaternion().slerp(q, t)


def signed(v1, v2, axis):
    a = axis.normalized()
    p1 = (v1 - a * v1.dot(a)).normalized()
    p2 = (v2 - a * v2.dot(a)).normalized()
    ang = p1.angle(p2, 0.0)
    return ang if a.dot(p1.cross(p2)) >= 0 else -ang


def twist(q, axis):
    """Twist part of q about axis (swing-twist decomposition)."""
    a = axis.normalized()
    v = Vector((q.x, q.y, q.z))
    p = a * v.dot(a)
    t = Quaternion((q.w, p.x, p.y, p.z))
    if t.magnitude < 1e-9:
        return Quaternion()
    t.normalize()
    return t


# --- rig rest measurements ------------------------------------------------------
def rig_palm(side):
    w = head[P + side + "Hand"]
    return frame(head[P + side + "HandMiddle1"] - w, head[P + side + "HandIndex1"] - head[P + side + "HandPinky1"])


def rig_palm_normal(side):
    # Rest fingers are slightly curled: the curl points to the palm side.
    n = Vector()
    for f in FINGERS:
        a, tip = head[P + side + "Hand" + f + "1"], rest[P + side + "Hand" + f + "3"] @ Vector((0, bones[P + side + "Hand" + f + "3"].length, 0))
        d1 = (head[P + side + "Hand" + f + "2"] - a).normalized()
        c = tip - a
        n += c - d1 * c.dot(d1)
    return n.normalized()


# Alex's own face landmarks, measured on the mesh: nose tip and ear span.
def _face_geometry():
    body = bpy.data.objects.get("Avatar.body")
    if not body:
        return head[P + "Head"] + Vector((0, -0.16, 0.055)), 0.166
    vs = [body.matrix_world @ v.co for v in body.data.vertices]
    hz = head[P + "Head"].z
    face = [v for v in vs if hz + 0.02 < v.z < hz + 0.12 and abs(v.x) < 0.03]
    nose = min(face, key=lambda v: v.y) if face else head[P + "Head"] + Vector((0, -0.16, 0.055))
    band = [v for v in vs if abs(v.z - nose.z) < 0.03 and v.y > nose.y + 0.08]
    ear = (max(v.x for v in band) - min(v.x for v in band)) if band else 0.166
    return nose, ear


NOSE_AV, EARS_AV = _face_geometry()
print("face geometry", [round(c, 3) for c in NOSE_AV], round(EARS_AV, 3), flush=True)
RP = {s: rig_palm(s) for s in ("Left", "Right")}
RN = {s: rig_palm_normal(s) for s in ("Left", "Right")}
# Rig palm normal must agree in sign with frame z for the solver below.
RNSIGN = {s: (1 if RN[s].dot(RP[s].col[2]) >= 0 else -1) for s in RN}
print("palm normal sign", RNSIGN, flush=True)


def _hinge(d, n):
    """Bend axis of a finger pointing along d on a palm with normal n:
    +angle about it curls the finger toward the palm."""
    h = d.cross(n).normalized()
    return -h if h.cross(d).dot(n) < 0 else h


# Each finger bone's own bend axis, in bone space (from the rest pose). Used to
# give the solved phalanges their roll as well as their direction: with the
# direction alone (shortest-arc "look"), each phalanx picked up a random twist
# about its length and curled fingers looked crooked and corkscrewed.
HINGE_LOCAL = {}
for _s in ("Left", "Right"):
    for _f in ("Index", "Middle", "Ring", "Pinky"):
        for _k in (1, 2, 3):
            _b = P + _s + "Hand" + _f + str(_k)
            if _b in restq:
                HINGE_LOCAL[_b] = restq[_b].inverted() @ _hinge(restq[_b] @ Y, RN[_s])


def orient(bname, direction, hinge):
    """World rotation for a finger bone: length along `direction`, bend axis on `hinge`."""
    hl = HINGE_LOCAL.get(bname)
    if hl is None:
        return None
    world = frame(direction, hinge)
    local = frame(Y, hl)
    return (world @ local.transposed()).to_quaternion()


def relaxed_pose():
    """Arms down, slightly forward, fingers softly curled."""
    q = {}
    for n in order:
        p = parent[n]
        q[n] = restq[n].copy() if p is None else q[p] @ restq[p].inverted() @ restq[n]
        short = n.removeprefix(P)
        for s, sg in (("Left", 1), ("Right", -1)):
            if short == s + "Arm":
                q[n] = look(q[n], Vector((sg * 0.16, -0.06, -1)))
            elif short == s + "ForeArm":
                q[n] = look(q[n], Vector((sg * 0.04, -0.42, -1)))
    # Softly curled fingers on their own hinges (the rig's rest fingers are
    # bunched and the thumb sticks out).
    for s in ("Left", "Right"):
        solve_fingers(q, s, None)
    return q


# --- landmark preparation ---------------------------------------------------------
def series(frames, get, size):
    """[T, size, 3] with NaN where missing."""
    out = np.full((len(frames), size, 3), np.nan)
    for i, f in enumerate(frames):
        v = get(f)
        if v is not None:
            out[i] = np.asarray(v, float)
    return out


def fill_smooth(a, max_gap=6, sigma=1.0):
    t = np.arange(len(a))
    ok = ~np.isnan(a[:, 0, 0])
    present = ok.copy()
    if ok.sum() < 2:
        return a, ok
    for j in range(a.shape[1]):
        for k in range(3):
            a[:, j, k] = np.interp(t, t[ok], a[ok, j, k])
    # Mark long gaps as missing again.
    run = 0
    for i in range(len(ok)):
        run = run + 1 if not ok[i] else 0
        if run > max_gap:
            present[i - run + 1:i + 1] = False
        elif not ok[i]:
            present[i] = True
    r = int(3 * sigma)
    kern = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    kern /= kern.sum()
    pad = np.pad(a, ((r, r), (0, 0), (0, 0)), mode="edge")
    sm = np.stack([np.convolve(pad[:, j, k], kern, "valid") for j in range(a.shape[1]) for k in range(3)], 1)
    return sm.reshape(a.shape), present


def resample(a, t_src, t_dst):
    """Smooth (cubic Hermite, Catmull-Rom tangents) resampling to the output
    rate. The captures sample the video unevenly (two frames, skip one, ...);
    straight segments between them made the speed pulse at that rhythm, which
    reads as stutter."""
    t = np.asarray(t_src, float)
    n = len(t)
    if n < 3:
        out = np.empty((len(t_dst),) + a.shape[1:])
        for j in range(a.shape[1]):
            for k in range(a.shape[2]):
                out[:, j, k] = np.interp(t_dst, t, a[:, j, k])
        return out
    m = np.empty_like(a)
    m[1:-1] = (a[2:] - a[:-2]) / (t[2:] - t[:-2])[:, None, None]
    m[0] = (a[1] - a[0]) / (t[1] - t[0])
    m[-1] = (a[-1] - a[-2]) / (t[-1] - t[-2])
    m = np.nan_to_num(m, nan=0.0)  # next to a tracking gap: flat tangent, gap stays a gap
    td = np.clip(np.asarray(t_dst, float), t[0], t[-1])
    i = np.clip(np.searchsorted(t, td, side="right") - 1, 0, n - 2)
    h = (t[i + 1] - t[i])[:, None, None]
    u = ((td - t[i])[:, None, None]) / h
    h00, h10, h01, h11 = 2 * u**3 - 3 * u**2 + 1, u**3 - 2 * u**2 + u, -2 * u**3 + 3 * u**2, u**3 - u**2
    return h00 * a[i] + h10 * h * m[i] + h01 * a[i + 1] + h11 * h * m[i + 1]


def assign_hands(f, key="world"):
    """Match detected hands to the pose wrists (15 left, 16 right) in the image."""
    res = {"Left": None, "Right": None}
    pose = f.get("pose")
    sides = []
    for h in f["hands"]:
        if pose:
            wl, wr = np.array(pose[15][:2]), np.array(pose[16][:2])
            p = np.array(h["image"][0][:2])
            sides.append("Left" if np.linalg.norm(p - wl) < np.linalg.norm(p - wr) else "Right")
        else:
            sides.append("Right" if h["side"] == "Left" else "Left")
    # Crossed or touching hands: both land on one wrist. WiLoR (score present)
    # tells left from right by the hand itself, so use its labels then.
    hs = f["hands"]
    if len(hs) == 2 and sides[0] == sides[1] and all(h.get("score") is not None for h in hs) and hs[0]["side"] != hs[1]["side"]:
        sides = ["Right" if h["side"] == "Left" else "Left" for h in hs]
    for h, side in zip(hs, sides):
        if res[side] is None:
            res[side] = h[key]
    return res


def mean_quat(qs):
    acc = np.zeros(4)
    ref = qs[0]
    for q in qs:
        v = np.array(q[:]) * (1 if q.dot(ref) >= 0 else -1)
        acc += v
    m = Quaternion(acc)
    m.normalize()
    return m


# --- hand contact -------------------------------------------------------------------------
# Signs where one hand touches the other (ИМЯ: two fingers tap the thumb) must
# touch on Alex too. Bone directions alone leave a gap, since Alex's arms and
# shoulders are not the signer's; so where the video shows a fingertip on the
# other hand, the touching arm is bent (CCD on upper arm and forearm) until the
# same fingertip reaches the same point of Alex's other hand.
TIPS = [4, 8, 12, 16, 20]
MIN_TOUCH = int(0.15 * FPS)
RAMP = int(0.2 * FPS)  # frames to ease a touch in and out
MAX_PULL = 0.18  # m: a bigger gap on Alex is not the same touch
children = {n: [] for n in order}
for _n in order:
    if parent[_n]:
        children[parent[_n]].append(_n)


def subtree(n):
    out, stack = [], [n]
    while stack:
        m = stack.pop()
        out.append(m)
        stack.extend(children[m])
    return out


def fk(q):
    pos = {}
    for n in order:
        p = parent[n]
        pos[n] = head[n].copy() if p is None else pos[p] + (q[p] @ restq[p].inverted()) @ (head[n] - head[p])
    return pos


_tip3 = {}
for _s in ("Left", "Right"):
    for _f in ("Thumb", "Index", "Middle", "Ring", "Pinky"):
        _b = P + _s + "Hand" + _f + "3"
        _tip3[_b] = rest[_b] @ Vector((0, bones[_b].length, 0))


def keypoint(q, pos, side, k):
    if k == 0:
        return pos[P + side + "Hand"]
    f = ("Thumb", "Index", "Middle", "Ring", "Pinky")[(k - 1) // 4]
    j = (k - 1) % 4
    if j < 3:
        return pos[P + side + "Hand" + f + str(j + 1)]
    b = P + side + "Hand" + f + "3"
    return pos[b] + (q[b] @ restq[b].inverted()) @ (_tip3[b] - head[b])


def contacts(himg, aspect, T):
    """Per output frame: (touching side, its tip, other side, point, weight)."""
    res = [None] * T
    w = np.zeros(T)
    dist = np.full(T, np.inf)
    for i in range(T):
        hl, pl = himg["Left"]
        hr, pr = himg["Right"]
        if hl is None or hr is None or not (pl[i] and pr[i]):
            continue
        pts = {"Left": np.array(hl[i])[:, :2] * [aspect, 1], "Right": np.array(hr[i])[:, :2] * [aspect, 1]}
        best = None
        for a, b in (("Left", "Right"), ("Right", "Left")):
            size = np.linalg.norm(pts[b][9] - pts[b][0])
            if size < 1e-4:
                continue
            for ka in TIPS:
                d = np.linalg.norm(pts[b] - pts[a][ka], axis=1) / size
                kb = int(d.argmin())
                if best is None or d[kb] < best[0]:
                    best = (float(d[kb]), a, ka, b, kb)
        if best:
            x = max(0.0, min(1.0, (0.6 - best[0]) / 0.35))  # full at <= 0.25 hand size
            w[i] = x * x * (3 - 2 * x)
            res[i] = best[1:]
            dist[i] = best[0]
    # A touch lasts: a hand passing in front of the other for a frame or two
    # (one-handed letters) is not one.
    on = w > 0.5
    i = 0
    while i < T:
        if on[i]:
            j = i
            while j < T and on[j]:
                j += 1
            if j - i < MIN_TOUCH:
                w[i:j] = 0
            i = j
        else:
            i += 1
    on = w > 0.5
    for i in range(T):
        if w[i] > 0 and not on[max(0, i - MIN_TOUCH):i + MIN_TOUCH + 1].any():
            w[i] = 0
    # no flicker: a short gap inside a touch is a touch
    k = np.exp(-0.5 * (np.arange(-3, 4) / 1.2) ** 2)
    ws = np.convolve(np.pad(w, 3, mode="edge"), k / k.sum(), mode="valid")
    ws = np.maximum(ws, w * 0.85)
    for i in range(T):
        if res[i] is None:
            # carry the nearest touch target into the smoothed ramp
            near = [j for j in (i - 1, i + 1, i - 2, i + 2, i - 3, i + 3) if 0 <= j < T and res[j] is not None]
            res[i] = res[near[0]] if near and ws[i] > 0.05 else None
    return [(r + (float(ws[i]), float(dist[i]))) if r and ws[i] > 0.05 else None for i, r in enumerate(res)]


def reach_to(q, a, ka, goal_of):
    """Bend side a's arm until fingertip ka is at goal_of(tip) (CCD)."""
    chain = [P + a + "ForeArm", P + a + "Arm"]
    pos = fk(q)
    goal = goal_of(keypoint(q, pos, a, ka))
    for _ in range(5):
        pos = fk(q)
        if (goal - keypoint(q, pos, a, ka)).length < 0.004:
            break
        for bone in chain:
            pos = fk(q)
            tip = keypoint(q, pos, a, ka)
            u, v = tip - pos[bone], goal - pos[bone]
            if u.length < 1e-4 or v.length < 1e-4:
                continue
            R = limit(u.rotation_difference(v), Quaternion(), 20)
            for n in subtree(bone):
                q[n] = R @ q[n]


def apply_contacts(out, touch):
    """One shift per touch: the two hands move toward each other by the gap
    Alex has at the closest moment of the touch, ramped in and out. Movement within the touch
    (taps, rubbing) stays as in the video instead of being glued in place."""
    i, T = 0, len(out)
    while i < T:
        if touch[i] is None:
            i += 1
            continue
        j = i
        while j < T and touch[j] is not None:
            j += 1
        m = min(range(i, j), key=lambda k: touch[k][5])
        a, ka, b, kb = touch[m][:4]
        pos = fk(out[m])
        gap = keypoint(out[m], pos, b, kb) - keypoint(out[m], pos, a, ka)
        if gap.length <= MAX_PULL:
            # weights: the touch, eased in and out over RAMP frames, smoothed
            lo, hi = max(0, i - RAMP), min(T, j + RAMP)
            wts = np.zeros(hi - lo)
            for k in range(lo, hi):
                if k < i:
                    x = (k - (i - RAMP)) / RAMP
                    wts[k - lo] = touch[i][4] * x * x * (3 - 2 * x)
                elif k >= j:
                    x = ((j - 1 + RAMP) - k) / RAMP
                    wts[k - lo] = touch[j - 1][4] * x * x * (3 - 2 * x)
                else:
                    wts[k - lo] = touch[k][4]
            g = np.exp(-0.5 * (np.arange(-4, 5) / 1.6) ** 2)
            wts = np.convolve(np.pad(wts, 4, mode="edge"), g / g.sum(), mode="valid")
            for k in range(lo, hi):
                w = float(wts[k - lo])
                if w < 0.01:
                    continue
                # both hands meet halfway
                reach_to(out[k], a, ka, lambda tip, w=w: tip + gap * (0.5 * w))
                reach_to(out[k], b, kb, lambda pt, w=w: pt - gap * (0.5 * w))
        if os.environ.get("DEBUG_CONTACT"):
            ds = []
            for k in range(max(0, i - RAMP), min(T, j + RAMP)):
                p_ = fk(out[k])
                ds.append(round((keypoint(out[k], p_, b, kb) - keypoint(out[k], p_, a, ka)).length * 100, 1))
            print("CONTACT", a, ka, b, kb, "gap cm", round(gap.length * 100, 1), "after", ds, flush=True)
        i = j


# --- letter handshapes -----------------------------------------------------------------
# Fingerspelled letters hold one handshape. The consensus shape of many signers
# (ml/wilor/letter_shapes.py) replaces the single video's noisy fingers; the
# tracked palm keeps its place, orientation and size.
_shapes_file = Path(__file__).resolve().parent / "letter-shapes.json"
LETTER_SHAPES = json.loads(_shapes_file.read_text()) if _shapes_file.exists() else {}


def _palm_frame_np(j):
    y = j[9] - j[0]
    y = y / max(np.linalg.norm(y), 1e-9)
    a = j[5] - j[17]
    x = a - y * a.dot(y)
    x = x / max(np.linalg.norm(x), 1e-9)
    return np.stack([x, y, np.cross(x, y)], 1)


def letter_shape(hands, img, label):
    shape = LETTER_SHAPES.get(label)
    if not shape or os.environ.get("NO_LETTER_SHAPE") or (label in letter_specs.SPECS and not os.environ.get("NO_LETTER_SPEC")):
        return
    local = np.array(shape["points"], float)
    # the signing hand: the one held higher in the picture
    side = min(("Left", "Right"), key=lambda s: float(np.mean(img[:, 15 if s == "Left" else 16, 1])))
    h, present = hands[side]
    if h is None:
        return
    loc = local.copy()
    if side == "Left":
        loc[:, 2] *= -1  # left hand: mirror image of the right-hand shape
    for i in range(len(h)):
        j = h[i]
        if not present[i] or np.isnan(j).any():
            continue
        size = np.linalg.norm(j[9] - j[0])
        h[i] = j[0] + (loc * size) @ _palm_frame_np(j).T


# --- fingerspelling: one hand, one place ------------------------------------------------
# The alphabet clips come from many signers: half sign with the left hand, and
# every one holds it at another height. Spelled one after another, Alex's hand
# switched sides and jumped around. A letter is therefore mirrored to the right
# hand when needed, and its wrist is moved to one fingerspelling spot by the
# shoulder; only the clip's own motion around that spot (Й, Щ, Ц...) is kept.
_POSE_PAIRS = [(1, 4), (2, 5), (3, 6), (7, 8), (9, 10), (11, 12), (13, 14), (15, 16), (17, 18), (19, 20),
               (21, 22), (23, 24), (25, 26), (27, 28), (29, 30), (31, 32)]
SPELL_SPOT = (-0.45, 0.03)  # right wrist from the shoulders' middle, in shoulder widths (x right, y down in the picture)


def _mirror_pose(pts, image):
    out = [list(p) for p in pts]
    for p in out:
        p[0] = (1 - p[0]) if image else -p[0]
    for a, b in _POSE_PAIRS:
        out[a], out[b] = out[b], out[a]
    return out


sys.path.insert(0, str(Path(__file__).resolve().parent))
import letter_specs  # noqa: E402

HAND_M = 0.088  # wrist to middle knuckle, metres
SPEC_HAND = [False]  # solving a chart letter (letter_specs): exact finger spreads


def normalize_letter(frames, label=""):
    fr = [f for f in frames if f.get("pose")]
    if not fr:
        return
    left = np.mean([f["pose"][15][1] for f in fr]) < np.mean([f["pose"][16][1] for f in fr])
    if left:
        for f in frames:
            if f.get("pose"):
                f["pose"] = _mirror_pose(f["pose"], True)
            if f.get("world"):
                f["world"] = _mirror_pose(f["world"], False)
            for h in f.get("hands", []):
                h["image"] = [[1 - x, y, z] for x, y, z in h["image"]]
                h["world"] = [[-x, y, z] for x, y, z in h["world"]]
                h["side"] = "Right" if h["side"] == "Left" else "Left"
    spec = letter_specs.SPECS.get(label)
    if spec and not os.environ.get("NO_LETTER_SPEC"):
        # The letter from the chart: wrist on the spot plus the letter's own
        # movement, the hand built from the description (the clip's tracked
        # hand is not used).
        t0, t1 = fr[0]["t"], fr[-1]["t"]
        local = letter_specs.local_points(spec)
        for f in fr:
            u = (f["t"] - t0) / max(t1 - t0, 1e-3)
            mid = (np.array(f["pose"][11][:2]) + np.array(f["pose"][12][:2])) / 2
            sw = abs(f["pose"][11][0] - f["pose"][12][0])
            want = mid + (np.array(SPELL_SPOT) + letter_specs.offset(spec, u)) * sw
            d = want - np.array(f["pose"][16][:2])
            for k in (14, 16, 18, 20, 22):
                f["pose"][k] = [f["pose"][k][0] + d[0], f["pose"][k][1] + d[1]] + list(f["pose"][k][2:])
            if f.get("world"):
                sww = abs(f["world"][11][0] - f["world"][12][0])
                dw = d / max(sw, 1e-3) * sww
                for k in (14, 16, 18, 20, 22):
                    f["world"][k] = [f["world"][k][0] + dw[0], f["world"][k][1] + dw[1]] + list(f["world"][k][2:])
            R = letter_specs.orientation(spec, u)
            world = (R @ (local * HAND_M).T).T
            f["hands"] = [{"image": [[want[0], want[1], 0.0]] * 21, "world": np.round(world, 5).tolist(), "side": "Left", "score": 1.0}]
        return
    rel = lambda f, key: (np.array(f[key][16][:2]) - (np.array(f[key][11][:2]) + np.array(f[key][12][:2])) / 2) / max(abs(f[key][11][0] - f[key][12][0]), 1e-3)
    med_img = np.median([rel(f, "pose") for f in fr], 0)
    for f in fr:
        sw = abs(f["pose"][11][0] - f["pose"][12][0])
        d = (np.array(SPELL_SPOT) - med_img) * sw
        wr = np.array(f["pose"][16][:2])
        # the signing hand: the detection nearest the right wrist (before the move)
        if f.get("hands"):
            h = min(f["hands"], key=lambda h: np.hypot(*(np.array(h["image"][0][:2]) - wr)))
            h["image"] = [[x + d[0], y + d[1], z] for x, y, z in h["image"]]
        for k in (14, 16, 18, 20, 22):
            f["pose"][k] = [f["pose"][k][0] + d[0], f["pose"][k][1] + d[1]] + list(f["pose"][k][2:])
        if f.get("world"):
            sww = abs(f["world"][11][0] - f["world"][12][0])
            dw = d / max(sw, 1e-3) * sww
            for k in (14, 16, 18, 20, 22):
                f["world"][k] = [f["world"][k][0] + dw[0], f["world"][k][1] + dw[1]] + list(f["world"][k][2:])


# --- solver -----------------------------------------------------------------------------
def solve_clip(cap):
    if str(cap.get("entry", {}).get("id", "")).startswith("letter") or cap.get("entry", {}).get("category") == "Алфавит":
        normalize_letter(cap["frames"], cap.get("entry", {}).get("label", ""))
    SPEC_HAND[0] = cap.get("entry", {}).get("label", "") in letter_specs.SPECS and not os.environ.get("NO_LETTER_SPEC") and (
        str(cap.get("entry", {}).get("id", "")).startswith("letter") or cap.get("entry", {}).get("category") == "Алфавит")
    frames = [f for f in cap["frames"] if f.get("world")]
    if len(frames) < 4:
        raise ValueError("too few pose frames")
    t_src = np.array([f["t"] for f in frames])
    pose, _ = fill_smooth(series(frames, lambda f: f["world"], 33), max_gap=10**6, sigma=1.2)
    img, _ = fill_smooth(series(frames, lambda f: f.get("pose"), 33), max_gap=10**6, sigma=1.0)
    aspect = float(cap.get("aspect") or 1.0)
    hands = {}
    himg = {}
    for s in ("Left", "Right"):
        a, present = fill_smooth(series(frames, lambda f, s=s: assign_hands(f)[s], 21), max_gap=6, sigma=1.0)
        hands[s] = (a, present)
        himg[s] = fill_smooth(series(frames, lambda f, s=s: assign_hands(f, "image")[s], 21), max_gap=6, sigma=1.0)
    dur = float(t_src[-1] - t_src[0])
    t_dst = t_src[0] + np.arange(0, dur + 1e-6, 1 / FPS)
    pose = resample(pose, t_src, t_dst)
    img = resample(img, t_src, t_dst)
    for s in hands:
        a, present = hands[s]
        idx = np.clip(np.searchsorted(t_src, t_dst), 0, len(t_src) - 1)
        hands[s] = (resample(a, t_src, t_dst) if not np.isnan(a).all() else None, present[idx])
        a, present = himg[s]
        himg[s] = (resample(a, t_src, t_dst) if not np.isnan(a).all() else None, present[idx])
    T = len(t_dst)
    one_hand = str(cap.get("entry", {}).get("id", "")).startswith("letter") or cap.get("entry", {}).get("category") == "Алфавит"
    touch = contacts(himg, float(cap.get("aspect") or 1.0), T) if not (os.environ.get("NO_CONTACT") or one_hand) else [None] * T
    if one_hand:
        letter_shape(hands, img, cap.get("entry", {}).get("label", ""))

    # Signer's neutral torso / head orientation (removes camera angle and posture).
    def torso(i):
        L, R = cv(pose[i, 11]), cv(pose[i, 12])
        return Vector((1, 0, 0)).rotation_difference((L - R).normalized())

    def headq(i):
        e7, e8, nose = cv(pose[i, 7]), cv(pose[i, 8]), cv(pose[i, 0])
        x = (e7 - e8).normalized()
        back = -(nose - (e7 + e8) / 2)
        return frame(back, x).to_quaternion() @ frame(Y, Vector((1, 0, 0))).to_quaternion().inverted()

    T0 = mean_quat([torso(i) for i in range(T)])
    H0 = mean_quat([T0.inverted() @ headq(i) for i in range(T)])
    relax = relaxed_pose()
    out = []
    prev_twist = {}
    # Hands are placed where the signer's hands are relative to the shoulders,
    # in the avatar's own proportions (scale = shoulder span ratio), then reached
    # with two-bone IK; the elbow points where the signer's elbow points.
    span_avatar = (head[P + "LeftArm"] - head[P + "RightArm"]).length
    span_signer = float(np.median([np.linalg.norm(pose[i, 11] - pose[i, 12]) for i in range(T)]))
    scale = span_avatar / max(span_signer, 1e-3)
    # Where things are ACROSS and UP comes from the image (exact as seen);
    # only the depth comes from the 3D estimate, which wanders, and is clamped.
    gi = lambda i_, j: Vector(((img[i_, j, 0] - 0.5) * aspect, 0.0, -(img[i_, j, 1] - 0.5)))
    span_img = float(np.median([abs(img[i, 11, 0] - img[i, 12, 0]) * aspect for i in range(T)]))
    scale_img = span_avatar / max(span_img, 1e-3)
    ears_img = float(np.median([np.hypot((img[i, 7, 0] - img[i, 8, 0]) * aspect, img[i, 7, 1] - img[i, 8, 1]) for i in range(T)]))
    face_img = EARS_AV / max(ears_img, 1e-3)
    ears = float(np.median([np.linalg.norm(pose[i, 7] - pose[i, 8]) for i in range(T)]))
    face_scale = EARS_AV / max(ears, 1e-3)
    head_c = Vector((NOSE_AV.x, NOSE_AV.y + 0.1, NOSE_AV.z + 0.02))  # avatar skull centre
    nose_av = NOSE_AV
    reach = {s_: ((head[P + s_ + "ForeArm"] - head[P + s_ + "Arm"]).length, (head[P + s_ + "Hand"] - head[P + s_ + "ForeArm"]).length) for s_ in ("Left", "Right")}
    # How much each arm hangs relaxed (low hand), smoothed in time so the arm
    # eases between hanging and signing instead of switching in a frame.
    low_w = {}
    for s_, jw_ in (("Left", 15), ("Right", 16)):
        ws_ = np.zeros(T)
        for i in range(T):
            sh_y = (img[i, 11, 1] + img[i, 12, 1]) / 2
            hip_y = (img[i, 23, 1] + img[i, 24, 1]) / 2
            down = (img[i, jw_, 1] - sh_y) / max(hip_y - sh_y, 0.05)
            x = max(0.0, min(1.0, (down - 0.45) / 0.2))
            ws_[i] = x * x * (3 - 2 * x)
        g_ = np.exp(-0.5 * (np.arange(-6, 7) / 2.5) ** 2)
        low_w[s_] = np.convolve(np.pad(ws_, 6, mode="edge"), g_ / g_.sum(), mode="valid")
    for i in range(T):
        inv = T0.inverted()
        g = lambda j: inv @ cv(pose[i, j])
        q = {}
        pos = {}
        arm_dirs = {}
        sig_mid = (g(11) + g(12)) / 2
        img_mid = (gi(i, 11) + gi(i, 12)) / 2
        D = limit(inv @ torso(i), Quaternion(), 12)
        Hd = limit(H0.inverted() @ D.inverted() @ inv @ headq(i), Quaternion(), 30)
        for n in order:
            p = parent[n]
            base = restq[n].copy() if p is None else q[p] @ restq[p].inverted() @ restq[n]
            short = n.removeprefix(P)
            if short in ("Spine", "Spine1", "Spine2"):
                k = {"Spine": 0.3, "Spine1": 0.6, "Spine2": 1.0}[short]
                base = frac(D, k) @ restq[n] if p is None else frac(D, k) @ restq[n]
            elif short == "Neck":
                base = D @ frac(Hd, 0.4) @ restq[n]
            elif short == "Head":
                base = D @ Hd @ restq[n]
            q[n] = base
            pos[n] = head[n].copy() if p is None else pos[p] + (q[p] @ restq[p].inverted()) @ (head[n] - head[p])
            for s, (js, je, jw) in (("Left", (11, 13, 15)), ("Right", (12, 14, 16))):
                if short == s + "Arm":
                    S = pos[n]
                    av_mid = (pos[n] + (pos.get(P + ("Right" if s == "Left" else "Left") + "Arm") or (head[P + ("Right" if s == "Left" else "Left") + "Arm"]))) / 2
                    rel = gi(i, jw) - img_mid
                    nose_rel = gi(i, 0) - img_mid
                    # Two vertical anchors: shoulders and nose. Above the shoulders the
                    # scale makes the signer's nose land on Alex's nose (selfie videos
                    # enlarge the head), below it is the shoulder-span scale.
                    k_up = (nose_av.z - av_mid.z) / max(nose_rel.z, 0.02)
                    k_up = max(0.6 * scale_img, min(2.2 * scale_img, k_up))
                    zr = rel.z * (k_up if rel.z > 0 else scale_img)
                    xr = (rel.x - nose_rel.x * max(0.0, min(1.0, rel.z / max(nose_rel.z, 0.02)))) * scale_img + nose_av.x * 0
                    depth = max(-0.5, min(0.0, (g(jw) - sig_mid).y * scale))
                    T_ = av_mid + Vector((xr + (nose_av.x - av_mid.x) * max(0.0, min(1.0, rel.z / max(nose_rel.z, 0.02))), depth, zr))
                    # Near the face the hand stays close in depth too.
                    relf = gi(i, jw) - gi(i, 0)
                    to_nose = relf.length / max(ears_img, 1e-3)
                    wf = max(0.0, min(1.0, 2.2 - to_nose / 1.6))
                    if wf > 0:
                        T_.y = T_.y + (max(-0.22, min(0.0, (g(jw) - g(0)).y * face_scale)) + nose_av.y - 0.02 - T_.y) * wf
                    # never inside the head
                    off = T_ - head_c
                    if off.length < 0.13:
                        T_ = head_c + (off.normalized() if off.length > 1e-4 else Vector((0, -1, 0))) * 0.13
                    # keep the hand in front of the chest, never inside the body
                    chest = pos.get(P + "Spine2", head[P + "Spine2"])
                    if abs(T_.x - chest.x) < 0.17 and head[P + "Hips"].z < T_.z < pos.get(P + "Neck", head[P + "Neck"]).z + 0.02:
                        T_.y = min(T_.y, chest.y - 0.13)
                    if os.environ.get("DEBUG_IK") and i == T // 2:
                        print("IK", s, "signer wrist-mid", [round(v, 3) for v in (g(jw) - sig_mid)], "nose-mid", [round(v, 3) for v in (g(0) - sig_mid)],
                              "shoulder", [round(v, 3) for v in S], "avmid", [round(v, 3) for v in av_mid], "target", [round(v, 3) for v in T_],
                              "head", [round(v, 3) for v in head[P + "Head"]], "scale", round(scale, 3), flush=True)
                    a_len, b_len = reach[s]
                    dv = T_ - S
                    d = min(max(dv.length, abs(a_len - b_len) + 1e-3), (a_len + b_len) * 0.995)
                    u = dv.normalized()
                    pole = (gi(i, je) - gi(i, js)) * scale_img + Vector((0, (g(je) - g(js)).y * scale, 0))
                    pole = pole - u * pole.dot(u)
                    if pole.length < 1e-4:
                        pole = Vector((0, 0, -1)) - u * u.z
                    pole.normalize()
                    cosA = max(-1.0, min(1.0, (a_len * a_len + d * d - b_len * b_len) / (2 * a_len * d)))
                    E_ = S + u * (a_len * cosA) + pole * (a_len * math.sqrt(max(0.0, 1 - cosA * cosA)))
                    W_ = S + u * d
                    d1, d2 = E_ - S, W_ - E_
                    arm_dirs[s] = (d1, d2)
                    qa = look(base, d1)
                    hinge_rest = (restq[n].inverted() @ (restq[n] @ Y).cross(Vector((0, -1, 0)))).normalized()
                    normal = d1.cross(d2)
                    if normal.length > 0.15 * d1.length * d2.length:
                        ang = signed(qa @ hinge_rest, normal, d1)
                        prev_twist[s] = ang
                    else:
                        ang = prev_twist.get(s, 0.0)
                    q[n] = Quaternion(d1.normalized(), ang) @ qa
                elif short == s + "ForeArm":
                    d1, d2 = arm_dirs.get(s, (g(je) - g(js), g(jw) - g(je)))
                    q[n] = look(base, d2)
                    pos[n] = pos[p] + (q[p] @ restq[p].inverted()) @ (head[n] - head[p])
                elif short == s + "Hand":
                    h, present = hands[s]
                    if h is not None and present[i]:
                        hp = [inv @ cv(v) for v in h[i]]
                        B = frame(hp[9] - hp[0], hp[5] - hp[17])
                        target = (B @ RP[s].inverted()).to_quaternion() @ restq[n]
                        # Forearm takes 60% of the roll about its own axis.
                        fore = P + s + "ForeArm"
                        axis = q[fore] @ Y
                        roll = twist(target @ base.inverted(), axis)
                        q[fore] = frac(roll, 0.6) @ q[fore]
                        base = q[fore] @ restq[fore].inverted() @ restq[n]
                        q[n] = limit(target, base, 75)
                        q["_hand_" + s] = hp
                    else:
                        q[n] = base
        # Fingers (after the hands so they use the final palm orientation).
        for s in ("Left", "Right"):
            hp = q.pop("_hand_" + s, None)
            solve_fingers(q, s, hp)
        # A hand resting low (on the lap of a seated signer, on a table) is not
        # part of the sign: the standing avatar lets that arm hang relaxed.
        for s, jw in (("Left", 15), ("Right", 16)):
            w = low_w[s][i]
            if w <= 0.01:
                continue
            for n in order:
                short = n.removeprefix(P)
                if short.startswith(s) and ("Arm" in short or "Hand" in short):
                    a = q[n]
                    b = relax[n] if relax[n].dot(a) >= 0 else -relax[n]
                    q[n] = a.slerp(b, w)
        out.append(q)
    apply_contacts(out, touch)
    # The sign itself plays in full, frame for frame as on the video; the move
    # from and back to the shared relaxed pose is added OUTSIDE it.
    def blend(a, b, w):
        r = {}
        for n in order:
            qb = b[n] if a[n].dot(b[n]) >= 0 else -b[n]
            r[n] = a[n].slerp(qb, w)
        return r
    smooth = lambda x: x * x * (3 - 2 * x)
    lead = [blend(relax, out[0], smooth((k + 1) / (TRANS + 1))) for k in range(TRANS)]
    tail = [blend(out[-1], relax, smooth((k + 1) / (TRANS + 1))) for k in range(TRANS)]
    hold = [dict(relax) for _ in range(HOLD)]
    return hold + lead + out + tail + hold


def solve_fingers(q, s, hp):
    hand = P + s + "Hand"
    Qh = q[hand]
    rot = Qh @ restq[hand].inverted()
    n_c = rot @ RN[s]
    a_c = rot @ (head[P + s + "HandIndex1"] - head[P + s + "HandPinky1"])
    spreads, flexes = {}, {}
    if hp is not None and abs(frame(hp[9] - hp[0], hp[5] - hp[17]).determinant()) < 1e-6:
        hp = None  # degenerate tracked palm in this frame: relaxed fingers
    if hp is not None:
        B = frame(hp[9] - hp[0], hp[5] - hp[17])
        x, y = B.col[0], B.col[1]
        for f, ids in FINGERS.items():
            m = hp[ids[0]] - hp[0]
            s1 = hp[ids[1]] - hp[ids[0]]
            s2 = hp[ids[2]] - hp[ids[1]]
            s3 = hp[ids[3]] - hp[ids[2]]
            z = x.cross(y)
            # Flexion: SIGNED angles in the finger's own bending plane (about the
            # palm's side axis). Unsigned 3D angles counted sideways wobble,
            # tracking noise and slight hyperextension as extra bend, so every
            # finger came out ~20-25° more curled than on the video.
            k_ = FLEX_SIGN[s]
            f1 = k_ * signed(m, s1, x)
            f2 = k_ * signed(s1, s2, x)
            f3 = k_ * signed(s2, s3, x)
            f3 = 0.5 * f3 + 0.5 * 0.67 * f2  # DIP follows PIP (tracking is noisy at the tip)
            flexes[f] = [min(max(v, math.radians(lo)), math.radians(mx)) for v, lo, mx in zip((f1, f2, f3), FLEX_MIN, FLEX_MAX)]
            # spread in the palm plane, toward the index side positive
            s1q = s1 - z * s1.dot(z)
            sp = -signed(y, s1q, z)  # angle from the palm axis, + toward the index side
            lo, hi = SPREAD[f]
            if not SPEC_HAND[0]:  # a chart letter's spread is exact (fingers may press together)
                sp = max(math.radians(lo), min(math.radians(hi), sp))
            sp *= 1 - 0.75 * min(1.0, flexes[f][0] / math.radians(80))  # fist closes the fan
            spreads[f] = sp
        # Neighbours may not sweep past each other (index ≥ middle ≥ ring ≥ pinky - 4°).
        names = ["Index", "Middle", "Ring", "Pinky"]
        gap = math.radians(3)
        for _ in range(0 if SPEC_HAND[0] else 3):
            for a, b in zip(names, names[1:]):
                if spreads[a] < spreads[b] + gap:
                    mid = (spreads[a] + spreads[b]) / 2
                    spreads[a], spreads[b] = mid + gap / 2, mid - gap / 2
    else:
        # A relaxed hand: index almost straight, each next finger a little more
        # curled (the natural cascade), small fan.
        for (f, sp), k in zip(zip(FINGERS, (4, 0, -4, -9)), range(4)):
            flexes[f] = [math.radians(v + 4 * k) for v in (8, 14, 6)]
            spreads[f] = math.radians(sp)
    f_c = rot @ (head[P + s + "HandMiddle1"] - head[hand])
    f_c = (f_c - n_c * f_c.dot(n_c)).normalized()
    if os.environ.get("DEBUG_FINGERS") and hp is not None:
        print("FINGERS", s, {f: round(math.degrees(v), 1) for f, v in spreads.items()}, {f: [round(math.degrees(x)) for x in v] for f, v in flexes.items()}, flush=True)
    sign = 1 if n_c.cross(f_c).dot(a_c) >= 0 else -1
    # One fixed hinge axis per finger (perpendicular to the palm normal and the
    # finger's straight direction): every joint bends about it, so a curled
    # finger stays in its plane instead of twisting sideways.
    for f in FINGERS:
        chain = [P + s + "Hand" + f + str(k) for k in (1, 2, 3)]
        d = Quaternion(n_c, sign * spreads[f]) @ f_c
        h = d.cross(n_c).normalized()
        if h.cross(d).dot(n_c) < 0:  # +θ about h must move d toward the palm
            h = -h
        prev, prev_name, cum = q[hand], hand, 0.0
        for k, bname in enumerate(chain):
            base = prev @ restq[prev_name].inverted() @ restq[bname]
            cum += flexes[f][k]
            target = Quaternion(h, cum) @ d
            q[bname] = orient(bname, target, h) or look(base, target)
            prev, prev_name = q[bname], bname
    if os.environ.get("DEBUG_FINGERS") and hp is not None:
        dirs = {f: (q[P + s + "Hand" + f + "1"] @ Y) for f in FINGERS}
        print("FINGERDIRS", round(math.degrees(dirs["Index"].angle(dirs["Middle"])), 1), round(math.degrees(dirs["Middle"].angle(dirs["Ring"])), 1), flush=True)
    # Thumb: the tracked directions, taken relative to the tracked palm and put
    # on Alex's palm (so a clamped wrist does not swing the thumb across it).
    chain = [P + s + "HandThumb" + str(k) for k in (1, 2, 3)]
    if hp is not None:
        av_palm = (rot.to_matrix() @ RP[s])
        to_av = av_palm @ B.inverted()
    prev, prev_name = q[hand], hand
    for k, bname in enumerate(chain):
        base = prev @ restq[prev_name].inverted() @ restq[bname]
        if hp is not None:
            dirk = to_av @ (hp[THUMB[k + 1]] - hp[THUMB[k]])
            q[bname] = limit(look(base, dirk), base, (45, 55, 70)[k])
        else:
            # Relaxed thumb rests beside the index finger instead of pointing out.
            cur = base @ Y
            toward = (cur.normalized() * 0.55 + f_c * 0.45 + n_c * 0.12).normalized()
            q[bname] = limit(look(base, toward), base, (28, 14, 10)[k])
        prev, prev_name = q[bname], bname


def bake(name, poses):
    action = bpy.data.actions.new("Alex_" + name)
    rig.animation_data_create()
    rig.animation_data.action = action
    for pb in rig.pose.bones:
        pb.rotation_mode = "QUATERNION"
    T = len(poses)
    for n in order:
        p = parent[n]
        vals = []
        lastq = None
        for pose in poses:
            Q = pose[n]
            if p is None:
                L = restq[n].inverted() @ Q
            else:
                L = (restq[p].inverted() @ restq[n]).inverted() @ pose[p].inverted() @ Q
            L.normalize()
            if lastq is not None and L.dot(lastq) < 0:
                L.negate()
            lastq = L
            vals.append(L)
        for axis in range(4):
            c = action.fcurves.new(data_path=f'pose.bones["{n}"].rotation_quaternion', index=axis, action_group=n)
            c.keyframe_points.add(T)
            co = []
            for i, L in enumerate(vals):
                co.extend([i, L[axis]])
            c.keyframe_points.foreach_set("co", co)
            for kp in c.keyframe_points:
                kp.interpolation = "LINEAR"
    if action.slots:
        rig.animation_data.action_slot = action.slots[0]
    sc = bpy.context.scene
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 0, T - 1
    return action


def idle_clip(seconds=6.0):
    """Relaxed stance that breathes: chest rise, tiny weight shift, soft head drift.
    Every motion is a whole number of cycles over the clip, so it loops seamlessly."""
    relax = relaxed_pose()
    poses = []
    T = int(seconds * FPS)
    for i in range(T):
        t = i / T * 2 * math.pi
        q = {}
        breathe = Quaternion(Vector((1, 0, 0)), math.radians(1.3) * math.sin(t * 1))
        sway = Quaternion(Vector((0, 1, 0)), math.radians(0.8) * math.sin(t * 1 + 1.1))
        nod = Quaternion(Vector((1, 0, 0)), math.radians(1.5) * math.sin(t * 2 + 0.4)) @ Quaternion(Vector((0, 0, 1)), math.radians(2.0) * math.sin(t * 1 + 2.0))
        for n in order:
            p = parent[n]
            short = n.removeprefix(P)
            base = relax[n] if p is None else q[p] @ relax[p].inverted() @ relax[n]
            if short == "Spine1":
                base = sway @ base
            elif short == "Spine2":
                base = breathe @ base
            elif short == "Head":
                base = nod @ base
            elif short.endswith("ForeArm"):
                base = Quaternion(Vector((1, 0, 0)), math.radians(1.2) * math.sin(t * 1 + 0.6)) @ base
            q[n] = base
        poses.append(q)
    return poses


args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if args == ["idle"]:
    poses = idle_clip()
    action = bake("ready-idle", poses)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    path = OUT / "ready-idle.glb"
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", use_selection=True, export_animations=True,
                              export_frame_range=True, export_force_sampling=True, export_yup=True)
    import hashlib
    (OUT / "ready-idle.json").write_text(json.dumps({"id": "ready-idle", "label": "Поза ожидания", "duration": (len(poses) - 1) / FPS,
                                                      "revision": hashlib.sha256(path.read_bytes()).hexdigest()[:12],
                                                      "review": "procedural-idle", "method": "idle-v1"}, ensure_ascii=False))
    print("IDLE_DONE", flush=True)
    sys.exit(0)
files = sorted(DATA.glob("word-*.json")) + sorted(DATA.glob("letter-*.json"))
if args and args != ["all"]:
    files = [f for f in files if f.stem in args]
if os.environ.get("BATCH"):
    i, nb = map(int, os.environ["BATCH"].split("/"))
    files = files[i::nb]
done = 0
for f in files:
    try:
        cap = json.loads(f.read_text())
        poses = solve_clip(cap)
    except Exception as e:
        print("SKIP", f.stem, e, flush=True)
        if os.environ.get("TRACE"):
            import traceback; traceback.print_exc()
        continue
    action = bake(f.stem, poses)
    if os.environ.get("KEEP_BLEND"):
        bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "art/realistic-male/build" / (f.stem + "-video.blend")), copy=True)
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.gltf(filepath=str(OUT / (f.stem + ".glb")), export_format="GLB", use_selection=True,
                              export_animations=True, export_frame_range=True, export_force_sampling=True, export_yup=True)
    (OUT / (f.stem + ".json")).write_text(json.dumps({"duration": (len(poses) - 1) / FPS, "label": cap["entry"]["label"],
                                                      "source": cap["entry"]["video"], "method": os.environ.get("SOLVE_METHOD", "video-solve-v1"),
                                                      "poseCoverage": cap.get("poseCoverage"),
                                                      "review": "Solved from video landmarks; not teacher-validated."}, ensure_ascii=False))
    rig.animation_data.action = None
    bpy.data.actions.remove(action)
    done += 1
    print("SOLVED", f.stem, len(poses), flush=True)
print("SOLVE_DONE", done, flush=True)
