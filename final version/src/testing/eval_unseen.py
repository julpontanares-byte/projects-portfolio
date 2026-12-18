"""
Evaluate the trained model on the UNSEEN set (robot-camera images never used in training or validation).

Two views of the same images:
  1. Standard detection metrics (Ultralytics val): mAP50, mAP50-95, precision, recall, per-class,
     confusion matrix and PR curves  ->  <out>/<name>/val/
  2. "Robot view" at the live threshold (default conf 0.5, the same one live_buzzbee.py uses):
     every ground-truth sign is CORRECT, WRONG CLASS or MISSED, and extra boxes are FALSE ALARMS.
     -> <out>/<name>/robot_view_*.csv / .png / .txt, plus annotated pictures of the mistakes.

Usage (from the 'final version' folder):
    python src/testing/eval_unseen.py                                   # dataset/unseen -> results/unseen/orig
    python src/testing/eval_unseen.py --images dataset/unseen_aug --name aug20
    python src/testing/eval_unseen.py --device 0                        # GPU
"""
import argparse, csv, sys, tempfile
from pathlib import Path

NAMES = ["exit", "mens_restroom", "womens_restroom", "no_entry", "slippery_floor"]
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def iou(a, b):
    ax1, ay1, ax2, ay2 = a; bx1, by1, bx2, by2 = b
    iw = max(0.0, min(ax2, bx2) - max(ax1, bx1)); ih = max(0.0, min(ay2, by2) - max(ay1, by1))
    inter = iw * ih
    u = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter
    return inter / u if u > 0 else 0.0


def load_small(path, longest=1600):
    """Decode big phone photos at reduced size (JPEG draft mode) so they do not eat all the RAM.
    Boxes are normalised, so the labels still fit."""
    import numpy as np
    from PIL import Image
    im = Image.open(path)
    im.draft("RGB", (longest, longest))
    im = im.convert("RGB")
    im.thumbnail((longest, longest))
    return np.ascontiguousarray(np.asarray(im)[:, :, ::-1])   # BGR for Ultralytics/OpenCV


def read_gt(label_path, w, h):
    out = []
    if label_path.exists():
        for line in label_path.read_text().splitlines():
            p = line.split()
            if len(p) == 5:
                c, x, y, bw, bh = int(p[0]), *map(float, p[1:])
                out.append((c, ((x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="models/best.pt")
    ap.add_argument("--images", default="dataset/unseen", help="folder with images/ and labels/")
    ap.add_argument("--out", default="results/unseen")
    ap.add_argument("--name", default="orig", help="sub-folder name, e.g. orig or aug20")
    ap.add_argument("--conf", type=float, default=0.5, help="robot-view threshold (live_buzzbee.py uses 0.5)")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--device", default="cpu")
    a = ap.parse_args()

    from ultralytics import YOLO
    import cv2

    root = Path(a.images).resolve()
    img_dir, lbl_dir = root / "images", root / "labels"
    imgs = sorted(p for p in img_dir.iterdir() if p.suffix.lower() in IMG_EXT)
    if not imgs:
        sys.exit(f"No images in {img_dir}")
    out = Path(a.out) / a.name
    out.mkdir(parents=True, exist_ok=True)
    model = YOLO(a.weights)

    # ---------------- 1. standard metrics
    with tempfile.TemporaryDirectory() as td:
        y = Path(td) / "unseen.yaml"
        y.write_text(f"path: {root}\ntrain: images\nval: images\ntest: images\nnc: 5\nnames: {NAMES}\n")
        m = model.val(data=str(y), split="val", imgsz=a.imgsz, device=a.device, conf=0.001, iou=0.6,
                      project=str(out.resolve()), name="val", exist_ok=True, plots=True, verbose=False, workers=0)
    lines = [f"UNSEEN evaluation: {a.images} ({len(imgs)} images)  weights={a.weights}", "",
             "Standard metrics (conf 0.001, IoU 0.5 / 0.5-0.95):",
             f"  mAP50    {m.box.map50:.3f}", f"  mAP50-95 {m.box.map:.3f}",
             f"  precision {m.box.mp:.3f}   recall {m.box.mr:.3f}", "  per class mAP50:"]
    for i, c in enumerate(m.box.ap_class_index):
        lines.append(f"    {NAMES[int(c)]:16s} {m.box.ap50[i]:.3f}")

    # ---------------- 2. robot view
    n = len(NAMES)
    cm = [[0] * (n + 1) for _ in range(n + 1)]      # rows: true class (+ background), cols: predicted (+ missed)
    rows, bad_dir = [], out / "mistakes"
    bad_dir.mkdir(exist_ok=True)
    for p in imgs:
        r = model.predict(load_small(p), conf=a.conf, imgsz=a.imgsz, device=a.device, verbose=False)[0]
        h, w = r.orig_shape
        gts = read_gt(lbl_dir / (p.stem + ".txt"), w, h)
        preds = [(int(b.cls), float(b.conf), tuple(b.xyxy[0].tolist())) for b in r.boxes]
        used, verdict = set(), []
        for gc, gb in gts:
            best, bi = 0.0, None
            for i, (pc, pf, pb) in enumerate(preds):
                if i in used:
                    continue
                o = iou(gb, pb)
                if o >= 0.5 and (pc == gc or o > best) and (bi is None or pc == gc):
                    best, bi = o, i
                    if pc == gc:
                        break
            if bi is None:
                cm[gc][n] += 1; verdict.append(("MISSED", gc, None, 0.0))
            else:
                used.add(bi); pc, pf, _ = preds[bi]
                cm[gc][pc] += 1
                verdict.append(("CORRECT" if pc == gc else "WRONG_CLASS", gc, pc, pf))
        extra = [(pc, pf) for i, (pc, pf, _) in enumerate(preds) if i not in used]
        for pc, pf in extra:
            cm[n][pc] += 1
        ok = all(v[0] == "CORRECT" for v in verdict) and not extra
        for v in verdict:
            rows.append([p.name, NAMES[v[1]], v[0], NAMES[v[2]] if v[2] is not None else "", f"{v[3]:.2f}", len(extra)])
        if not verdict:
            rows.append([p.name, "", "NO_LABEL", "", "", len(extra)])
        if not ok:
            cv2.imwrite(str(bad_dir / p.name), r.plot(line_width=3, font_size=1.2))

    with open(out / "robot_view_per_image.csv", "w", newline="") as f:
        wr = csv.writer(f); wr.writerow(["image", "true_class", "result", "predicted_class", "confidence", "false_alarm_boxes"]); wr.writerows(rows)
    with open(out / "robot_view_confusion.csv", "w", newline="") as f:
        wr = csv.writer(f); wr.writerow(["true \\ predicted"] + NAMES + ["MISSED"])
        for i, rw in enumerate(cm):
            wr.writerow([NAMES[i] if i < n else "background (false alarm)"] + rw)

    tot = sum(cm[i][j] for i in range(n) for j in range(n + 1))
    corr = sum(cm[i][i] for i in range(n))
    fa = sum(cm[n])
    lines += ["", f"Robot view at conf >= {a.conf} (IoU >= 0.5), {tot} signs:",
              f"  correct {corr}/{tot} = {corr / tot:.1%}   wrong class {sum(cm[i][j] for i in range(n) for j in range(n) if i != j)}"
              f"   missed {sum(cm[i][n] for i in range(n))}   false-alarm boxes {fa}", "  per class (correct / total):"]
    for i in range(n):
        t = sum(cm[i])
        lines.append(f"    {NAMES[i]:16s} {cm[i][i]:3d} / {t:3d}" + (f" = {cm[i][i] / t:.0%}" if t else ""))
    lines.append(f"  mistakes saved as pictures in {bad_dir}/")
    (out / "summary.txt").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))

    try:  # confusion-matrix picture
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
        lab_r = NAMES + ["background"]; lab_c = NAMES + ["missed"]
        fig, ax = plt.subplots(figsize=(7.5, 6.5)); ax.imshow(cm, cmap="RdPu")
        ax.set_xticks(range(n + 1), lab_c, rotation=35, ha="right"); ax.set_yticks(range(n + 1), lab_r)
        for i in range(n + 1):
            for j in range(n + 1):
                if cm[i][j]:
                    ax.text(j, i, cm[i][j], ha="center", va="center", color="white" if cm[i][j] > max(map(max, cm)) / 2 else "black")
        ax.set_xlabel("predicted"); ax.set_ylabel("true"); ax.set_title(f"Unseen set, robot view (conf >= {a.conf})")
        fig.tight_layout(); fig.savefig(out / "robot_view_confusion.png", dpi=150)
    except Exception as e:
        print("confusion picture skipped:", e)


if __name__ == "__main__":
    main()
