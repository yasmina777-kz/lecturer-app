"""Consensus handshape of every RSL fingerspelling letter, from many signers.

One alphabet video per letter is too little: the hand is small in the frame and
the tracked fingers wander, so Alex's letters came out with twisted fingers.
This runs WiLoR on up to N signers per letter from the Bukva set (the signing
hand, middle of the annotated span), puts every hand into its own palm frame
(right-hand geometry, scale = wrist to middle knuckle) and takes the per-joint
median. solve_video.py uses it for the letter clips: the tracked palm keeps its
position and orientation, the fingers take the consensus shape.

  cd ml/wilor/src && TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1 ../.venv/bin/python ../letter_shapes.py
Writes art/realistic-male/letter-shapes.json
"""
import csv, json, sys
from pathlib import Path
import cv2, numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from capture_hands import hands_in  # noqa: E402  (loads WiLoR)

ROOT = HERE.parents[1]
DATA = ROOT / "ml/rsl/data"
OUT = ROOT / "art/realistic-male/letter-shapes.json"
PER_LETTER = 14
FRAMES = 5


def palm_frame(j):
    y = j[9] - j[0]
    y /= np.linalg.norm(y)
    a = j[5] - j[17]
    x = a - y * a.dot(y)
    x /= np.linalg.norm(x)
    return np.stack([x, y, np.cross(x, y)], 1)  # columns x, y, z


rows = list(csv.DictReader((DATA / "annotations.tsv").read_text().splitlines(), delimiter="\t"))
by_letter = {}
for r in rows:
    if (DATA / "alphabet" / f"{r['attachment_id']}.mp4").exists():
        by_letter.setdefault(r["text"], []).append(r)
result = {}
for letter, rs in sorted(by_letter.items()):
    seen, samples = set(), []
    for r in rs:
        if r["user_id"] in seen or len(seen) >= PER_LETTER:
            continue
        cap = cv2.VideoCapture(str(DATA / "alphabet" / f"{r['attachment_id']}.mp4"))
        b, e = int(r["begin"]), int(r["end"])
        if e <= b:
            continue
        got = []
        for f in np.linspace(b + 0.3 * (e - b), b + 0.7 * (e - b), FRAMES).astype(int):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(f))
            ok, img = cap.read()
            if not ok:
                continue
            hands = hands_in(img)
            if not hands:
                continue
            h = min(hands, key=lambda h: h["image"][0][1])  # the raised (signing) hand
            j = np.array(h["world"], float)
            if h["side"] == "Right":  # a left hand: back to right-hand geometry
                j[:, 0] *= -1
            s = np.linalg.norm(j[9] - j[0])
            if s < 1e-4:
                continue
            local = (j - j[0]) @ palm_frame(j) / s
            got.append(local)
        cap.release()
        if got:
            seen.add(r["user_id"])
            samples.append(np.median(got, 0))
    if len(samples) < 3:
        print("LETTER", letter, "too few", len(samples), flush=True)
        continue
    S = np.array(samples)
    med = np.median(S, 0)
    spread = float(np.median(np.linalg.norm(S - med, axis=2)))
    result[letter] = {"points": np.round(med, 4).tolist(), "signers": len(samples), "spread": round(spread, 3)}
    print("LETTER", letter, "signers", len(samples), "spread", round(spread, 3), flush=True)
OUT.write_text(json.dumps(result, ensure_ascii=False))
print("SHAPES_DONE", len(result), flush=True)
