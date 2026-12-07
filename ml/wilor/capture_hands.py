"""Re-track the hands of existing motion captures with WiLoR (3D hand mesh
recovery) instead of MediaPipe Hand Landmarker. Body pose is kept as captured.

WiLoR reconstructs a whole MANO hand per detection, so the palm orientation
(the wrist roll) and the finger joints come from a hand model rather than from
21 independent 2D-lifted points; it also works on motion-blurred frames where
MediaPipe loses the hand.

  cd ml/wilor/src && ../.venv/bin/python ../capture_hands.py <capture ids or labels> | all

Reads  ml/rsl/data/motion/<id>.json (MediaPipe capture: times + body pose)
Writes ml/wilor/data/motion/<id>.json in the same format, "hands" replaced:
  image: 21 points normalised to the frame (x/w, y/h, depth relative to wrist)
  world: 21 points in metres, camera axes (x right, y down, z away), like
         MediaPipe world landmarks; OpenPose / MediaPipe joint order
  side:  MediaPipe-style (mirrored) handedness label, for solve_video's fallback
Needs pretrained_models/{wilor_final.ckpt,detector.pt} and mano_data/MANO_RIGHT.pkl.
Non-commercial licences (WiLoR CC BY-NC-ND 4.0, MANO).
"""
import json, os, sys, time
from pathlib import Path
import cv2, numpy as np, torch
# WiLoR's preview renderer asks for EGL (Linux); macOS has native OpenGL and we never render.
os.environ.setdefault("PYOPENGL_PLATFORM", "")
if not os.environ["PYOPENGL_PLATFORM"]:
    del os.environ["PYOPENGL_PLATFORM"]
    os.environ["PYOPENGL_PLATFORM"] = "osmesa" if sys.platform != "darwin" else "native"

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE / "src"))
sys.path.insert(0, str(ROOT / "ml/rsl"))
from reference_store import source_path  # noqa: E402
from wilor.models import load_wilor  # noqa: E402
from wilor.datasets.vitdet_dataset import ViTDetDataset  # noqa: E402
from wilor.utils.renderer import cam_crop_to_full  # noqa: E402
from ultralytics import YOLO  # noqa: E402

SRC = ROOT / "ml/rsl/data/motion"
OUT = Path(os.environ.get("WILOR_OUT", HERE / "data/motion"))
OUT.mkdir(parents=True, exist_ok=True)
os.chdir(HERE / "src")
device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
import wilor.models as _wm  # noqa: E402
_load = _wm.WiLoR.load_from_checkpoint
_wm.WiLoR.load_from_checkpoint = lambda *a, **k: _load(*a, init_renderer=False, **k)  # no preview renderer
model, cfg = load_wilor(checkpoint_path="./pretrained_models/wilor_final.ckpt", cfg_path="./pretrained_models/model_config.yaml")
model = model.to(device).eval()
detector = YOLO("./pretrained_models/detector.pt")


def hands_in(img):
    h, w = img.shape[:2]
    det = detector(img, conf=0.3, verbose=False)[0]
    if len(det) == 0:
        return []
    boxes = det.boxes.data.cpu().numpy()
    # at most one hand per side: the most confident one
    keep = {}
    for b in boxes:
        side = int(b[5])
        if side not in keep or b[4] > keep[side][4]:
            keep[side] = b
    boxes = np.stack(list(keep.values()))
    ds = ViTDetDataset(cfg, img, boxes[:, :4], boxes[:, 5], rescale_factor=2.0)
    batch = torch.utils.data.default_collate([ds[i] for i in range(len(ds))])
    batch = {k: (v.float() if v.dtype == torch.float64 else v).to(device) if torch.is_tensor(v) else v for k, v in batch.items()}
    with torch.no_grad():
        out = model(batch)
    right = batch["right"].float()
    cam = out["pred_cam"].clone()
    cam[:, 1] = (2 * right - 1) * cam[:, 1]
    size = batch["img_size"].float()
    focal = cfg.EXTRA.FOCAL_LENGTH / cfg.MODEL.IMAGE_SIZE * size.max()
    cam_t = cam_crop_to_full(cam, batch["box_center"].float(), batch["box_size"].float(), size, focal).cpu().numpy()
    focal = float(focal)
    res = []
    for n in range(len(boxes)):
        j = out["pred_keypoints_3d"][n].cpu().numpy().astype(float)
        r = int(right[n].item())
        j[:, 0] *= 2 * r - 1  # left hands were solved mirrored
        p = j + cam_t[n]
        u = focal * p[:, 0] / p[:, 2] + w / 2
        v = focal * p[:, 1] / p[:, 2] + h / 2
        image = np.stack([u / w, v / h, (p[:, 2] - p[0, 2]) * focal / w], 1)
        world = j - j[0]
        res.append({"image": np.round(image, 6).tolist(), "world": np.round(world, 6).tolist(),
                    # MediaPipe labels handedness as if the image were mirrored
                    "side": "Left" if r else "Right", "score": round(float(boxes[n][4]), 3)})
    return res


def capture(cid):
    src = json.loads((SRC / f"{cid}.json").read_text())
    video = source_path(src["entry"]["video"])
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS)
    want = {round(f["t"] * fps): f for f in src["frames"]}
    i, found, start = 0, 0, time.time()
    while want:
        ok, img = cap.read()
        if not ok:
            break
        f = want.pop(i, None)
        i += 1
        if f is None:
            continue
        f["hands"] = hands_in(img)
        found += len(f["hands"])
    cap.release()
    n = len(src["frames"])
    src["handTracker"] = "wilor"
    src["handCoverage"] = round(found / (2 * n), 3)
    (OUT / f"{cid}.json").write_text(json.dumps(src, ensure_ascii=False))
    print("WILOR", cid, src["entry"]["label"], f"hands {found}/{2 * n}", f"{time.time() - start:.0f}s", flush=True)


def main():
    args = sys.argv[1:]
    ids = sorted(p.stem for p in SRC.glob("word-*.json")) + sorted(p.stem for p in SRC.glob("letter-*.json"))
    if args and args != ["all"]:
        labels = {}
        for p in SRC.glob("*.json"):
            if p.stem.startswith(("word-", "letter-")):
                labels.setdefault(json.loads(p.read_text())["entry"]["label"], p.stem)
        ids = [a if a in ids else labels[a] for a in args]
    if os.environ.get("BATCH"):  # BATCH=i/n splits the work between processes
        k, nb = map(int, os.environ["BATCH"].split("/"))
        ids = ids[k::nb]
    for cid in ids:
        if (OUT / f"{cid}.json").exists() and not os.environ.get("FORCE"):
            continue
        try:
            capture(cid)
        except Exception as e:  # keep going; the old capture stays in use for this clip
            print("SKIP", cid, e, flush=True)
    print("WILOR_DONE", flush=True)


if __name__ == "__main__":
    main()
