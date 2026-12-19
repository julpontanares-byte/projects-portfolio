"""
augment_train.py - balances the TRAIN split to the same number of images per class (default 300).
Run AFTER prepare_dataset.py --write. valid/ and test/ are never touched.

  python src/training/augment_train.py                 # dry run: shows what it would add / trim
  python src/training/augment_train.py --write         # does it
  python src/training/augment_train.py --target 250 --write

Classes BELOW the target: new saved copies are made from existing train photos (named *_aug###).
  Each copy gets a random mix of: rotation +-10 deg, zoom 0.75-1.25x, shift +-10%, brightness/contrast,
  small colour change, blur / motion blur (the robot moves), noise, JPEG compression.
  NO left-right flip: mirrored text/arrows are never seen by the real camera.
  Boxes are moved with the picture; a copy is redrawn until every box is still fully visible.
  Copies are spread over as many different source photos as possible.
Classes ABOVE the target: extra images are MOVED (not deleted) to dataset_raw/_trimmed_from_train/,
  taking from the photos that have the most look-alikes first. Use --no-trim to keep them.

An image containing 2 classes counts for both, so "exactly" is best effort (the report shows real counts).
Run it only once per fresh dataset/. To redo: rerun prepare_dataset.py --write on an empty dataset/ folder.
"""
import argparse
import csv
import random
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

TARGETS = ["exit", "mens_restroom", "womens_restroom", "no_entry", "slippery_floor"]
EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def read_boxes(lab):
    rows = []
    for l in lab.read_text().splitlines():
        p = l.split()
        if len(p) == 5:
            rows.append((int(p[0]),) + tuple(float(x) for x in p[1:]))
    return rows


def augment(img, boxes, rng):
    """img BGR array, boxes [(cls,xc,yc,w,h)] normalised. Returns (new img, new boxes)."""
    H, W = img.shape[:2]
    out, nb = img, boxes
    for _ in range(25):                                    # redraw until all boxes stay visible
        ang, sc = rng.uniform(-10, 10), rng.uniform(0.75, 1.25)
        tx, ty = rng.uniform(-0.1, 0.1) * W, rng.uniform(-0.1, 0.1) * H
        M = cv2.getRotationMatrix2D((W / 2, H / 2), ang, sc)
        M[:, 2] += (tx, ty)
        res, ok = [], True
        for c, xc, yc, w, h in boxes:
            x0, x1, y0, y1 = (xc - w / 2) * W, (xc + w / 2) * W, (yc - h / 2) * H, (yc + h / 2) * H
            pts = np.array([[x0, y0, 1], [x1, y0, 1], [x1, y1, 1], [x0, y1, 1]]) @ M.T
            ax0, ay0, ax1, ay1 = pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max()
            bx0, by0, bx1, by1 = max(0, ax0), max(0, ay0), min(W, ax1), min(H, ay1)
            full = (ax1 - ax0) * (ay1 - ay0)
            if bx1 - bx0 < 0.02 * W or by1 - by0 < 0.02 * H or (bx1 - bx0) * (by1 - by0) < 0.9 * full:
                ok = False
                break
            res.append((c, (bx0 + bx1) / 2 / W, (by0 + by1) / 2 / H, (bx1 - bx0) / W, (by1 - by0) / H))
        if ok:
            out = cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT,
                                 borderValue=(114, 114, 114))
            nb = res
            break
    out = out.astype(np.float32)
    out = out * rng.uniform(0.7, 1.3) + rng.uniform(-40, 40)                     # contrast, brightness
    hsv = cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[..., 0] = (hsv[..., 0] + rng.uniform(-3, 3)) % 180                       # tiny hue shift
    hsv[..., 1] = np.clip(hsv[..., 1] * rng.uniform(0.7, 1.3), 0, 255)
    out = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)
    r = rng.random()
    if r < 0.35:
        k = rng.choice([3, 5])
        out = cv2.GaussianBlur(out, (k, k), 0)
    elif r < 0.6:                                                                 # motion blur
        k = rng.choice([5, 7, 9])
        ker = np.zeros((k, k), np.float32)
        ker[k // 2, :] = 1.0 / k
        Mr = cv2.getRotationMatrix2D((k / 2 - 0.5, k / 2 - 0.5), rng.uniform(0, 180), 1)
        ker = cv2.warpAffine(ker, Mr, (k, k))
        out = cv2.filter2D(out, -1, ker / max(ker.sum(), 1e-6))
    if rng.random() < 0.4:
        out = np.clip(out.astype(np.float32) + np.random.default_rng(rng.randrange(10**9)).normal(
            0, rng.uniform(3, 10), out.shape), 0, 255).astype(np.uint8)
    if rng.random() < 0.2:
        ok, enc = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, rng.randint(30, 70)])
        out = cv2.imdecode(enc, cv2.IMREAD_COLOR)
    return out, nb


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default="dataset")
    ap.add_argument("--raw", default="dataset_raw")
    ap.add_argument("--target", type=int, default=300)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--no-trim", action="store_true")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    ds = Path(a.dataset)
    idir, ldir = ds / "train" / "images", ds / "train" / "labels"
    if not idir.exists():
        sys.exit(f"{idir} not found - run prepare_dataset.py --write first")
    rng = random.Random(a.seed)

    man, group_of = [], {}
    mf = ds / "manifest.csv"
    if mf.exists():
        man = list(csv.DictReader(open(mf, encoding="utf-8")))
        group_of = {r["file"]: r["group_id"] for r in man if r["split"] == "train"}

    imgs = []
    for p in sorted(idir.iterdir()):
        if p.suffix.lower() not in EXT:
            continue
        lab = ldir / (p.stem + ".txt")
        if not lab.exists():
            continue
        if "_aug" in p.stem:
            sys.exit("train/ already contains *_aug files - augmentation was already run. "
                     "Recreate dataset/ with prepare_dataset.py first.")
        b = read_boxes(lab)
        imgs.append(dict(img=p, lab=lab, boxes=b, classes={x[0] for x in b}, group=group_of.get(p.name, p.stem)))
    count = Counter(c for it in imgs for c in it["classes"])
    print(f"train now (images containing class): " + ", ".join(f"{TARGETS[c]}={count[c]}" for c in range(5)))

    # ---- trim classes above target (only single-class images, biggest look-alike groups first)
    trim = []
    if not a.no_trim:
        for c in range(5):
            excess = count[c] - a.target
            if excess <= 0:
                continue
            cand = defaultdict(list)
            for it in imgs:
                if it["classes"] == {c}:
                    cand[it["group"]].append(it)
            for g in cand.values():
                rng.shuffle(g)
            while excess > 0 and any(len(g) > 0 for g in cand.values()):
                big = max(cand.values(), key=len)
                trim.append(big.pop())      # always from the group with the most look-alikes left
                excess -= 1
        drop = {id(t) for t in trim}
        for t in trim:
            for c in t["classes"]:
                count[c] -= 1
        imgs = [it for it in imgs if id(it) not in drop]
        print(f"trim: {len(trim)} images would move out of train -> " + ", ".join(
            f"{TARGETS[c]}={sum(1 for t in trim if c in t['classes'])}" for c in range(5)))

    # ---- plan augmentations for classes below target
    plan = []
    for c in sorted(range(5), key=lambda c: count[c]):
        if count[c] >= a.target:
            continue
        pool = [it for it in imgs if c in it["classes"]]
        single = [it for it in pool if it["classes"] == {c}]
        pool = single or pool
        by_group = defaultdict(list)
        for it in pool:
            by_group[it["group"]].append(it)
        groups = list(by_group.values())
        if not groups:
            print(f"WARNING: no train images for {TARGETS[c]}")
            continue
        order = []
        while count[c] < a.target:
            if not order:
                order = groups[:]
                rng.shuffle(order)
            src = rng.choice(order.pop())
            plan.append(src)
            for k in src["classes"]:
                count[k] += 1
    print(f"augment: {len(plan)} new images -> " + ", ".join(
        f"{TARGETS[c]}={sum(1 for s in plan if c in s['classes'])}" for c in range(5)))
    print("train after: " + ", ".join(f"{TARGETS[c]}={count[c]}" for c in range(5)))
    if not a.write:
        print("\nDRY RUN - nothing changed. Add --write to apply.")
        return

    if trim:
        tdir = Path(a.raw) / "_trimmed_from_train"
        (tdir / "images").mkdir(parents=True, exist_ok=True)
        (tdir / "labels").mkdir(parents=True, exist_ok=True)
        for t in trim:
            shutil.move(str(t["img"]), tdir / "images" / t["img"].name)
            shutil.move(str(t["lab"]), tdir / "labels" / t["lab"].name)
    new_rows, n = [], Counter()
    np_rng = random.Random(a.seed + 1)
    for src in plan:
        im = cv2.imdecode(np.fromfile(str(src["img"]), np.uint8), cv2.IMREAD_COLOR)
        if im is None:
            continue
        out, nb = augment(im, src["boxes"], np_rng)
        n[src["img"].stem] += 1
        name = f"{src['img'].stem}_aug{n[src['img'].stem]:03d}"
        ok, enc = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 95])
        (idir / (name + ".jpg")).write_bytes(enc.tobytes())
        (ldir / (name + ".txt")).write_text(
            "".join(f"{c} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n" for c, x, y, w, h in nb))
        new_rows.append(dict(split="train", file=name + ".jpg", source="augmented", source_split="train",
                             source_file=src["img"].name, classes="|".join(TARGETS[c] for c in sorted(src["classes"])),
                             group_id=src["group"]))
    if man:
        moved = {t["img"].name for t in trim}
        man = [r for r in man if r["file"] not in moved] + new_rows
        with open(mf, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["split", "file", "source", "source_split", "source_file", "classes", "group_id"])
            w.writeheader()
            w.writerows(man)
    final = Counter()
    for lab in ldir.glob("*.txt"):
        for c in {b[0] for b in read_boxes(lab)}:
            final[c] += 1
    print(f"\nDONE: +{len(new_rows)} augmented, -{len(trim)} trimmed. Final train: " + ", ".join(
        f"{TARGETS[c]}={final[c]}" for c in range(5)))


if __name__ == "__main__":
    main()
