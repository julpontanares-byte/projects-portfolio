"""
Build the balanced UNSEEN set for test 2: every class gets the same number of images (default 20).

  dataset/unseen/      (original, annotated robot-camera photos)  --- never modified
        |
        v
  dataset/unseen_aug/  images/ + labels/   = all originals (resized to <=1600 px)
                                             + augmented copies of the under-represented classes

Augmented copies are made ONLY from the unseen images themselves (nothing from train/valid/test), so the set
stays "never seen by the model". Each copy gets a random rotation (+-12 deg), zoom (0.75-1.25), shift, brightness /
contrast / colour change, blur and noise. No flip (left/right matters for the restroom icons). The box is moved
with the picture. Because the copies come from the same few photos, they are NOT independent new samples:
report test 1 (originals) as the main result and test 2 as a robustness check.

Usage (from the 'final version' folder):
    python src/testing/augment_unseen.py            # dry run: shows the plan
    python src/testing/augment_unseen.py --write
    python src/testing/augment_unseen.py --write --target 20 --seed 0 --force
"""
import argparse, random, shutil
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

NAMES = ["exit", "mens_restroom", "womens_restroom", "no_entry", "slippery_floor"]
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def load(path, longest=1600):
    from PIL import Image
    im = Image.open(path); im.draft("RGB", (longest, longest))
    im = im.convert("RGB"); im.thumbnail((longest, longest))
    return np.ascontiguousarray(np.asarray(im)[:, :, ::-1])


def read_box(lbl):
    p = lbl.read_text().split()
    return int(p[0]), float(p[1]), float(p[2]), float(p[3]), float(p[4])


def augment(img, box, rng):
    h, w = img.shape[:2]
    c, x, y, bw, bh = box
    corners = np.array([[(x - bw / 2) * w, (y - bh / 2) * h], [(x + bw / 2) * w, (y - bh / 2) * h],
                        [(x + bw / 2) * w, (y + bh / 2) * h], [(x - bw / 2) * w, (y + bh / 2) * h]], np.float32)
    for _ in range(40):
        ang, sc = rng.uniform(-12, 12), rng.uniform(0.75, 1.25)
        M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, sc)
        M[:, 2] += (rng.uniform(-0.10, 0.10) * w, rng.uniform(-0.10, 0.10) * h)
        pts = cv2.transform(corners[None], M)[0]
        x1, y1 = pts.min(0); x2, y2 = pts.max(0)
        full = (x2 - x1) * (y2 - y1)
        cx1, cy1, cx2, cy2 = max(x1, 0), max(y1, 0), min(x2, w), min(y2, h)
        if cx2 - cx1 < 8 or cy2 - cy1 < 8 or (cx2 - cx1) * (cy2 - cy1) < 0.85 * full:
            continue                                   # sign pushed (mostly) out of the picture: try again
        out = cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(114, 114, 114))
        break
    else:
        out, cx1, cy1, cx2, cy2 = img.copy(), x * w - bw * w / 2, y * h - bh * h / 2, x * w + bw * w / 2, y * h + bh * h / 2
    # colour / light
    o = out.astype(np.float32)
    o = o * rng.uniform(0.65, 1.35) + rng.uniform(-25, 25)                       # contrast + brightness
    hsv = cv2.cvtColor(np.clip(o, 0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 0] = (hsv[..., 0] + rng.uniform(-6, 6)) % 180
    hsv[..., 1] = np.clip(hsv[..., 1] * rng.uniform(0.7, 1.3), 0, 255)
    o = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)
    if rng.random() < 0.35:                                                       # camera blur
        k = rng.choice([3, 5, 7]); o = cv2.GaussianBlur(o, (k, k), 0)
    if rng.random() < 0.25:                                                       # motion blur (robot moving)
        k = rng.choice([5, 9]); ker = np.zeros((k, k), np.float32); ker[k // 2, :] = 1 / k
        o = cv2.filter2D(o, -1, ker)
    if rng.random() < 0.35:                                                       # sensor noise
        o = o + np.random.default_rng(rng.randrange(1 << 30)).normal(0, rng.uniform(3, 9), o.shape)
    out = np.clip(o, 0, 255).astype(np.uint8)
    nb = ((cx1 + cx2) / 2 / w, (cy1 + cy2) / 2 / h, (cx2 - cx1) / w, (cy2 - cy1) / h)
    return out, (c, *nb)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="dataset/unseen")
    ap.add_argument("--dst", default="dataset/unseen_aug")
    ap.add_argument("--target", type=int, default=20, help="images per class after balancing")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--force", action="store_true", help="overwrite an existing destination folder")
    a = ap.parse_args()

    src, dst = Path(a.src), Path(a.dst)
    by = defaultdict(list)
    for p in sorted((src / "images").iterdir()):
        if p.suffix.lower() in IMG_EXT and (src / "labels" / (p.stem + ".txt")).exists():
            by[read_box(src / "labels" / (p.stem + ".txt"))[0]].append(p)
    print(f"{'class':17s} originals  +copies  total")
    plan = {}
    for c, n in enumerate(NAMES):
        have = len(by[c]); add = max(0, a.target - have); plan[c] = add
        print(f"{n:17s} {have:9d} {add:8d} {have + add:6d}")
    if not a.write:
        print("\nDry run. Add --write to create", dst); return
    if dst.exists() and any(dst.iterdir()):
        if not a.force:
            raise SystemExit(f"{dst} already has files. Use --force to rebuild it.")
        shutil.rmtree(dst)
    (dst / "images").mkdir(parents=True); (dst / "labels").mkdir(parents=True)
    rng = random.Random(a.seed)
    for c, files in by.items():
        for p in files:                                                           # originals, resized copy
            cv2.imwrite(str(dst / "images" / (p.stem + ".jpg")), load(p), [cv2.IMWRITE_JPEG_QUALITY, 92])
            shutil.copy(src / "labels" / (p.stem + ".txt"), dst / "labels" / (p.stem + ".txt"))
        for i in range(plan[c]):                                                  # round-robin over the originals
            p = files[i % len(files)]
            img, box = augment(load(p), read_box(src / "labels" / (p.stem + ".txt")), rng)
            name = f"{p.stem}_aug{i // len(files) + 1}"
            cv2.imwrite(str(dst / "images" / (name + ".jpg")), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
            (dst / "labels" / (name + ".txt")).write_text("%d %.6f %.6f %.6f %.6f\n" % box)
    print(f"\nWrote {len(list((dst / 'images').iterdir()))} images to {dst}")


if __name__ == "__main__":
    main()
