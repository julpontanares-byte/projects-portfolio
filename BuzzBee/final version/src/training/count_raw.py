"""
count_raw.py - counts images per class in the raw Roboflow exports (YOLOv8 format), BEFORE any merging.
"""
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

TARGETS = ["exit", "mens_restroom", "womens_restroom", "no_entry", "slippery_floor"]
# source project -> {source class name: target class}. Anything not listed is dropped.
MAP = {
    "kpdl-the-indoor-signs-2": {"exit": "exit", "wc nam": "mens_restroom", "wc nu": "womens_restroom",
                                "khong phan su mien vao": "no_entry", "san tron truot": "slippery_floor"},
    "exit-sign-wpguc": {"exit": "exit"},
    "signage-detection": {"floor sign": "slippery_floor"},      # UNVERIFIED: check the images first
}
UNVERIFIED = {("signage-detection", "floor sign")}
SPLITS = ["train", "valid", "test"]
EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def scan(folder, names, mapping):
    raw_imgs, raw_boxes = Counter(), Counter()     # by source class name
    tgt_imgs = Counter()                           # by target class (images containing it)
    split_imgs = defaultdict(Counter)              # target -> split -> images
    n_images = n_unlabeled = n_dropped = n_poly = 0
    for split in SPLITS:
        img_dir, lab_dir = folder / split / "images", folder / split / "labels"
        if not img_dir.exists():
            continue
        for img in img_dir.iterdir():
            if img.suffix.lower() not in EXT:
                continue
            n_images += 1
            lf = lab_dir / (img.stem + ".txt")
            rows = [l.split() for l in lf.read_text().splitlines() if l.strip()] if lf.exists() else []
            if not rows:
                n_unlabeled += 1
                continue
            seen_src, seen_tgt = set(), set()
            for r in rows:
                if len(r) != 5:
                    n_poly += 1
                try:
                    name = names[int(r[0])]
                except (ValueError, IndexError):
                    continue
                raw_boxes[name] += 1
                seen_src.add(name)
                if name in mapping:
                    seen_tgt.add(mapping[name])
            raw_imgs.update(seen_src)
            tgt_imgs.update(seen_tgt)
            for t in seen_tgt:
                split_imgs[t][split] += 1
            if not seen_tgt:
                n_dropped += 1
    return raw_imgs, raw_boxes, tgt_imgs, split_imgs, n_images, n_unlabeled, n_dropped, n_poly


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else "dataset_raw")
    total = Counter()
    found = 0
    for yml in sorted(root.glob("*/data.yaml")):
        cfg = yaml.safe_load(yml.read_text())
        project = (cfg.get("roboflow") or {}).get("project", yml.parent.name)
        names = cfg["names"] if isinstance(cfg["names"], list) else [cfg["names"][k] for k in sorted(cfg["names"])]
        names = [str(n) for n in names]
        mapping = MAP.get(project)
        found += 1
        if mapping is None:
            print(f"\n[{yml.parent.name}] project '{project}' has no mapping in MAP - skipped")
            continue
        ri, rb, ti, si, n, nu, nd, npoly = scan(yml.parent, names, mapping)
        print(f"\n=== {yml.parent.name}  ({project}, licence {(cfg.get('roboflow') or {}).get('license', '?')}) ===")
        print(f"{n} images | {nu} with no labels | {nd} with only dropped classes | {npoly} polygon-style rows")
        print(f"{'source class':28s}{'images':>8s}{'boxes':>8s}   ->  target")
        for c in names:
            tgt = mapping.get(c, "(dropped)")
            flag = "  <-- UNVERIFIED" if (project, c) in UNVERIFIED else ""
            print(f"{c:28s}{ri[c]:8d}{rb[c]:8d}   ->  {tgt}{flag}")
        total.update(ti)
    if not found:
        sys.exit(f"No data.yaml found in sub-folders of {root}")
    print("\n=== TOTAL images per target class, all sources, BEFORE removing duplicates ===")
    for t in TARGETS:
        print(f"{t:18s}{total[t]:6d}   {'OK (>=150)' if total[t] >= 150 else 'below 150 by ' + str(150 - total[t])}")
    print("\nNote: overlapping sources (e.g. KPDL v11 vs KPDL-2) will shrink these numbers after de-duplication.")


if __name__ == "__main__":
    main()
