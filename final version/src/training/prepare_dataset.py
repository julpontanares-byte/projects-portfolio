"""
prepare_dataset.py - merges the raw Roboflow exports in dataset_raw/ into ONE dataset with our 5 classes.

Run from the "final version" folder. It is a DRY RUN by default: it prints what it WOULD produce and writes nothing.

  python src/training/prepare_dataset.py                       # dry run (safe, writes nothing)
  python src/training/prepare_dataset.py --preview             # contact sheets to eyeball suspicious source classes
  python src/training/prepare_dataset.py --cap exit=300        # dry run with at most 300 exit-only photos
  python src/training/prepare_dataset.py --cap exit=300 --write   # really write dataset/ (train/valid/test + data.yaml)

What it does (in order):
  1. Reads every source, remaps classes BY NAME (MAP in count_raw.py), drops all other boxes.
     Polygon rows are converted to boxes. Images left with no wanted box are dropped.
  2. Removes exact duplicates (same picture + same boxes).
  3. Groups near-identical pictures: same original photo (Roboflow ".rf.<hash>" copies) or look-alike by
     image hash, inside one source OR across sources. A group is never split across train/valid/test.
  4. Optional --cap: trims an over-represented class (exit-only photos) BEFORE the split.
  5. Splits GROUPS into train/valid/test (default 70/15/15), balanced per class.
     valid/test keep ONE picture per group, so they are not padded with copies. train keeps all of them.
  6. Writes images, labels, data.yaml and manifest.csv.  Unseen test images are NOT touched here.
"""
import argparse
import csv
import random
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from count_raw import EXT, MAP, SPLITS, TARGETS  # noqa: E402  (same folder)

TID = {t: i for i, t in enumerate(TARGETS)}
# (project, source class) pairs worth looking at with your own eyes before trusting them
PREVIEW_CHECKS = [
    ("signage-detection", "floor sign"),
    ("exit-sign-wpguc", "0"),
    ("exit-sign-wpguc", "exit"),
    ("kpdl-the-indoor-signs-2", "khong phan su mien vao"),
    ("kpdl-the-indoor-signs-2", "san tron truot"),
]


# ----------------------------------------------------------------------------- reading
def parse_row(parts):
    """YOLO row -> (class id, xc, yc, w, h). Polygon rows become their bounding box. None if unusable."""
    try:
        cid = int(parts[0])
        v = [float(x) for x in parts[1:]]
    except ValueError:
        return None
    if len(v) == 4:
        xc, yc, w, h = v
        x0, x1, y0, y1 = xc - w / 2, xc + w / 2, yc - h / 2, yc + h / 2
    elif len(v) >= 6 and len(v) % 2 == 0:
        xs, ys = v[0::2], v[1::2]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    else:
        return None
    x0, y0, x1, y1 = max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1)
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return None
    return cid, (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0


def dhash(path):
    """64-bit perceptual hash. Raises if the image cannot be opened."""
    with Image.open(path) as im:
        g = im.convert("L").resize((9, 8), Image.LANCZOS)
        px = list(g.get_flattened_data() if hasattr(g, "get_flattened_data") else g.getdata())
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | int(px[r * 9 + c] > px[r * 9 + c + 1])
    return bits


def load_sources(root, need_hash=True):
    items, stats = [], Counter()
    for yml in sorted(root.glob("*/data.yaml")):
        cfg = yaml.safe_load(yml.read_text())
        project = (cfg.get("roboflow") or {}).get("project", yml.parent.name)
        names = cfg["names"] if isinstance(cfg["names"], list) else [cfg["names"][k] for k in sorted(cfg["names"])]
        names = [str(n) for n in names]
        mapping = MAP.get(project)
        if mapping is None:
            print(f"[skip] {yml.parent.name}: project '{project}' has no MAP entry")
            continue
        src = yml.parent.name
        for split in SPLITS:
            idir, ldir = yml.parent / split / "images", yml.parent / split / "labels"
            if not idir.exists():
                continue
            for img in sorted(idir.iterdir()):
                if img.suffix.lower() not in EXT:
                    continue
                stats["images_read"] += 1
                lf = ldir / (img.stem + ".txt")
                rows = [l.split() for l in lf.read_text().splitlines() if l.strip()] if lf.exists() else []
                allboxes, boxes = [], []
                for r in rows:
                    p = parse_row(r)
                    if p is None or not 0 <= p[0] < len(names):
                        stats["bad_rows"] += 1
                        continue
                    allboxes.append((names[p[0]],) + p[1:])
                    tgt = mapping.get(names[p[0]])
                    if tgt:
                        boxes.append((TID[tgt],) + p[1:])
                if not boxes:
                    stats["dropped_no_wanted_class"] += 1
                    if not need_hash:  # preview mode still wants dropped-class images
                        items.append(dict(src=src, project=project, img=img, boxes=[], allboxes=allboxes))
                    continue
                try:
                    h = dhash(img) if need_hash else 0
                except Exception:
                    stats["unreadable_image"] += 1
                    continue
                base = re.split(r"\.rf\.", img.stem)[0]
                items.append(dict(src=src, project=project, orig_split=split, img=img, base=base, hash=h,
                                  boxes=boxes, allboxes=allboxes))
    return items, stats


# ----------------------------------------------------------------------------- dedupe + grouping
def remove_exact_dupes(items):
    seen, kept = set(), []
    for it in items:
        key = (it["hash"], tuple(sorted((c, round(a, 3), round(b, 3), round(w, 3), round(h, 3))
                                        for c, a, b, w, h in it["boxes"])))
        if key in seen:
            continue
        seen.add(key)
        kept.append(it)
    return kept, len(items) - len(kept)


def make_groups(items, thr):
    parent = list(range(len(items)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    by_base = {}
    for i, it in enumerate(items):                     # same original photo (Roboflow copies)
        union(i, by_base.setdefault((it["src"], it["base"]), i))
    hashes = [it["hash"] for it in items]
    cross = 0
    for i in range(len(items)):                        # look-alike pictures, any source
        hi = hashes[i]
        for j in range(i + 1, len(items)):
            if bin(hi ^ hashes[j]).count("1") <= thr and find(i) != find(j):
                if items[i]["src"] != items[j]["src"]:
                    cross += 1
                union(i, j)
    groups = defaultdict(list)
    for i in range(len(items)):
        groups[find(i)].append(items[i])
    return list(groups.values()), cross


# ----------------------------------------------------------------------------- split
def split_groups(groups, ratios, rng):
    gclasses = [sorted({b[0] for it in g for b in it["boxes"]}) for g in groups]
    class_groups = Counter(c for cl in gclasses for c in cl)
    order = list(range(len(groups)))
    rng.shuffle(order)
    # rarest class first, so the scarce classes get their fair share of every split
    primary = {i: min(gclasses[i], key=lambda c: (class_groups[c], c)) for i in order}
    order.sort(key=lambda i: class_groups[primary[i]])
    have = {s: Counter() for s in ratios}
    assign = {}
    for i in order:
        p = primary[i]
        s = max(ratios, key=lambda s: (ratios[s] * class_groups[p] - have[s][p], s == "train"))
        assign[i] = s
        for c in gclasses[i]:
            have[s][c] += 1
    return assign


def pick_for_eval(group):
    return max(group, key=lambda it: (len(it["boxes"]), str(it["img"])))


# ----------------------------------------------------------------------------- reporting
def report(plan, title, flags=True):
    print(f"\n=== {title} ===")
    img, box = defaultdict(Counter), defaultdict(Counter)
    for split, it, _ in plan:
        for c in {b[0] for b in it["boxes"]}:
            img[split][c] += 1
        for b in it["boxes"]:
            box[split][b[0]] += 1
    print(f"{'class':18s}{'train':>8s}{'valid':>8s}{'test':>8s}{'TOTAL':>8s}   (images containing the class)")
    for t in TARGETS:
        row = [img[s][TID[t]] for s in ("train", "valid", "test")]
        tot = sum(row)
        note = "" if tot >= 150 else f"   <-- below 150 by {150 - tot}"
        weak = [s for s, n in zip(("valid", "test"), row[1:]) if n < 15] if flags else []
        if weak:
            note += f"   <-- few {'/'.join(weak)} images"
        print(f"{t:18s}{row[0]:8d}{row[1]:8d}{row[2]:8d}{tot:8d}{note}")
    n = Counter(s for s, _, _ in plan)
    print(f"{'files written':18s}{n['train']:8d}{n['valid']:8d}{n['test']:8d}{sum(n.values()):8d}")
    print("boxes per class (train): " + ", ".join(f"{t}={box['train'][TID[t]]}" for t in TARGETS))


# ----------------------------------------------------------------------------- preview
def preview(root, out):
    items, _ = load_sources(root, need_hash=False)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(0)
    T, COLS, ROWS = 160, 6, 4
    for project, cname in PREVIEW_CHECKS:
        crops = []
        for it in items:
            if it["project"] != project:
                continue
            for name, xc, yc, w, h in it["allboxes"]:
                if name == cname:
                    crops.append((it["img"], xc, yc, w, h))
        if not crops:
            continue
        rng.shuffle(crops)
        sheet = Image.new("RGB", (T * COLS, T * ROWS), "white")
        for k, (path, xc, yc, w, h) in enumerate(crops[:COLS * ROWS]):
            try:
                with Image.open(path) as im:
                    im = im.convert("RGB")
                    W, H = im.size
                    px, py = w * 0.15, h * 0.15
                    box = (max(0, (xc - w / 2 - px) * W), max(0, (yc - h / 2 - py) * H),
                           min(W, (xc + w / 2 + px) * W), min(H, (yc + h / 2 + py) * H))
                    tile = im.crop(tuple(int(v) for v in box)).resize((T, T))
            except Exception:
                continue
            sheet.paste(tile, ((k % COLS) * T, (k // COLS) * T))
        ImageDraw.Draw(sheet).rectangle((0, 0, T * COLS, 14), fill="black")
        ImageDraw.Draw(sheet).text((4, 1), f"{project} / '{cname}'  ({len(crops)} boxes, random 24)", fill="white")
        fn = out / f"preview_{project}_{re.sub(r'[^A-Za-z0-9]+', '_', cname)}.jpg"
        sheet.save(fn, quality=90)
        print(f"wrote {fn}")


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", default="dataset_raw")
    ap.add_argument("--out", default="dataset")
    ap.add_argument("--ratios", type=float, nargs=3, default=[0.70, 0.15, 0.15], metavar=("TRAIN", "VALID", "TEST"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--hash-thr", type=int, default=3, help="max hash distance (0-64) to call two pictures look-alikes")
    ap.add_argument("--cap", action="append", default=[], metavar="CLASS=N",
                    help="keep at most N photos that contain ONLY this class, e.g. exit=300 (repeatable)")
    ap.add_argument("--write", action="store_true", help="actually write files (default is a dry run)")
    ap.add_argument("--force", action="store_true", help="allow writing into a non-empty dataset/ folder")
    ap.add_argument("--preview", action="store_true", help="make contact sheets of suspicious source classes and stop")
    a = ap.parse_args()
    root, out = Path(a.raw), Path(a.out)
    if not root.exists():
        sys.exit(f"{root} not found - run this from the 'final version' folder")
    if abs(sum(a.ratios) - 1) > 1e-6:
        sys.exit("--ratios must add up to 1")
    ratios = dict(zip(("train", "valid", "test"), a.ratios))

    if a.preview:
        preview(root, root / "_preview")
        print("\nOpen the .jpg files in dataset_raw/_preview/ and check that the crops really are the sign you expect.")
        return

    rng = random.Random(a.seed)
    items, st = load_sources(root)
    print(f"read {st['images_read']} images | dropped (no wanted class): {st['dropped_no_wanted_class']} | "
          f"unreadable: {st['unreadable_image']} | unusable label rows skipped: {st['bad_rows']}")
    items, n_dup = remove_exact_dupes(items)
    print(f"exact duplicates removed: {n_dup} | pictures left: {len(items)}")
    groups, n_cross = make_groups(items, a.hash_thr)
    print(f"groups of the same photo / look-alikes: {len(groups)} "
          f"(avg {len(items) / max(1, len(groups)):.2f} pictures per group, {n_cross} cross-source look-alike pairs merged)")

    for spec in a.cap:
        cname, n = spec.split("=")
        cid, n = TID[cname], int(n)
        only = [g for g in groups if {b[0] for it in g for b in it["boxes"]} == {cid}]
        if len(only) > n:
            rng.shuffle(only)
            drop = {id(g) for g in only[n:]}
            groups = [g for g in groups if id(g) not in drop]
            print(f"--cap {cname}={n}: trimmed {len(drop)} {cname}-only photos (groups) before the split")

    plan_all = [("train", it, gi) for gi, g in enumerate(groups) for it in g]
    report(plan_all, "BEFORE split: everything pooled (after duplicate removal and --cap)", flags=False)

    assign = split_groups(groups, ratios, rng)
    plan = []
    for gi, g in enumerate(groups):
        s = assign[gi]
        for it in (g if s == "train" else [pick_for_eval(g)]):
            plan.append((s, it, gi))
    report(plan, f"AFTER split {a.ratios}  (valid/test hold one picture per group)")

    if not a.write:
        print("\nDRY RUN - nothing written. Add --write to create the dataset.")
        return

    if not a.force and any(f.suffix.lower() in EXT for s in ratios for f in (out / s / "images").glob("*")):
        sys.exit(f"{out}/train, valid or test already has images. Use --force to write anyway (it does not delete anything).")
    used, rows = set(), []
    for s, it, gi in plan:
        stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{it['src']}__{it['img'].stem}")
        name, k = stem, 1
        while (s, name) in used:
            k += 1
            name = f"{stem}_{k}"
        used.add((s, name))
        (out / s / "images").mkdir(parents=True, exist_ok=True)
        (out / s / "labels").mkdir(parents=True, exist_ok=True)
        shutil.copy2(it["img"], out / s / "images" / (name + it["img"].suffix.lower()))
        (out / s / "labels" / (name + ".txt")).write_text(
            "".join(f"{c} {x:.6f} {y:.6f} {w:.6f} {h:.6f}\n" for c, x, y, w, h in it["boxes"]))
        rows.append([s, name + it["img"].suffix.lower(), it["src"], it["orig_split"], it["img"].name,
                     "|".join(TARGETS[c] for c in sorted({b[0] for b in it["boxes"]})), gi])
    with open(out / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["split", "file", "source", "source_split", "source_file", "classes", "group_id"])
        w.writerows(rows)
    (out / "data.yaml").write_text(yaml.safe_dump(
        {"train": "train/images", "val": "valid/images", "test": "test/images",
         "nc": len(TARGETS), "names": TARGETS}, sort_keys=False))
    print(f"\nWROTE {len(plan)} images + labels to {out}/  (data.yaml, manifest.csv included)")


if __name__ == "__main__":
    main()