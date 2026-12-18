# Dataset

## Sources (all licensed CC BY 4.0, downloaded from Roboflow Universe in YOLOv8 format)

| Short name | Dataset | Author / workspace | Version | Used classes |
|---|---|---|---|---|
| kpdl2 | [kpdl-the-indoor-signs-2](https://universe.roboflow.com/g-lcuz4/kpdl-the-indoor-signs-2/dataset/3) | g-lcuz4 | 3 | `exit`, `khong phan su mien vao` (no entry), `san tron truot` (slippery floor), `wc nam` (men's), `wc nu` (women's) |
| exit_nspectra | [exit-sign-wpguc](https://universe.roboflow.com/nspectra/exit-sign-wpguc/dataset/1) | nspectra | 1 | `exit` |
| iium_signage | [signage-detection](https://universe.roboflow.com/international-islamic-university-malaysia-gqhje/signage-detection/dataset/5) | International Islamic University Malaysia | 5 | `floor sign` (checked by eye: wet-floor signs) -> `slippery_floor` |

All other classes in these datasets (`cam hut thuoc`, `cam lua`, `room sign`, and class `0` of exit-sign-wpguc) were **dropped**.
Changes made to the originals: classes renamed and remapped by name, polygon labels converted to boxes, images without a
wanted class removed, duplicates removed, images re-split, and saved augmented copies added to the training split.
These modifications are ours; the original authors do not endorse them.

The Midterm used a different dataset (KPDL v11, CC BY-NC-SA). It is **not** used in the Final.
The Final also has a separate **unseen** set that we photographed ourselves (see below).

## Target classes

| ID | Class | Meaning |
|---|---|---|
| 0 | `exit` | End destination |
| 1 | `mens_restroom` | Target destination 1 |
| 2 | `womens_restroom` | Target destination 2 |
| 3 | `no_entry` | Do not enter: stop and turn around |
| 4 | `slippery_floor` | Slow down |

## Number of samples

Preparation funnel (`src/training/prepare_dataset.py`): 2,778 raw images read -> 643 dropped (no wanted class) ->
49 exact duplicates removed -> 2,086 pictures in 687 groups of the same photo or look-alikes -> split.
Because every original photo comes with several augmented copies, the number of **different photos** is much smaller
than the image counts; that is why the validation and test splits keep **one picture per group**.

| Split | Images | exit | mens_restroom | womens_restroom | no_entry | slippery_floor |
|---|---|---|---|---|---|---|
| Training (images containing the class) | 1,499 | 300 | 300 | 300 | 300 | 300 |
| Validation | 100 | 43 | 13 | 17 | 6 | 21 |
| Testing | 102 | 45 | 11 | 16 | 7 | 23 |
| Unseen (our photos) | 67 | 20 | 10 | 11 | 20 | 6 |
| Unseen, balanced copy (`unseen_aug`) | 100 | 20 | 20 | 20 | 20 | 20 | TODO |

Training split before balancing: exit 598, mens 230, womens 155, no_entry 131, slippery 347 (1,460 images).
`augment_train.py` then moved 345 extra images (exit 298, slippery 47) to `dataset_raw/_trimmed_from_train/` and added 384 augmented
copies (`*_aug###`: mens 70, womens 145, no_entry 169). Validation and test contain no augmented images.
Counts are "images containing the class"; one image can contain two classes.

## Folder layout

```
dataset/
  data.yaml          class list and split paths (used by YOLO)
  manifest.csv       every image: split, file, source, original split/file, classes, group id
  train/ valid/ test/   images/ and labels/ (YOLO txt: class x_center y_center width height, normalised)
  unseen/            our own photos, images/ + labels/ (YOLO txt), NOT referenced by data.yaml, never used for training or validation
  unseen_aug/        the same photos (resized to 1600 px) plus augmented copies so that every class has 20 images (test 2)
```

## How the dataset was built

1. Download the three sources from the links above (Download dataset, YOLOv8 format, no augmentation) and unzip each into `dataset_raw/` (not in the repo).
2. `python src/training/count_raw.py dataset_raw` counts images per class per source.
3. `python src/training/prepare_dataset.py` (dry run) then `--write`: remap, de-duplicate, group, split 70/15/15 (seed 42).
4. `python src/training/augment_train.py` (dry run) then `--write`: balance the training split to 300 per class.
5. Unseen set: `python src/testing/eval_unseen.py` evaluates `dataset/unseen/` (test 1). `python src/testing/augment_unseen.py --write` builds
   `dataset/unseen_aug/` (test 2), and `python src/testing/eval_unseen.py --images dataset/unseen_aug --name aug20` evaluates it. Results go to `results/unseen/`.

## Unseen set

67 photos taken by the team with TODO: phone model, held TODO: mounting height / how, in TODO: locations, under TODO: lighting.
Each photo contains one sign and was labelled with one box in makesense.ai (YOLO format; the class order was checked against `data.yaml`).
The photos are in `dataset/unseen/` and were never used for training or validation. A near-duplicate check against all train, valid and
test images found no overlap.

| Class | Photos |
|---|---|
| exit | 20 |
| mens_restroom | 10 |
| womens_restroom | 11 |
| no_entry | 20 |
| slippery_floor | 6 |

The signs include designs that are not in the training data (for example a "Comfort Room" plaque and MALE/FEMALE tags), so this set measures how
well the model copes with signs it has never seen.

**Balanced copy (test 2).** `src/testing/augment_unseen.py` copies all 67 photos (resized to at most 1600 px) into `dataset/unseen_aug/` and adds augmented
copies of the under-represented classes (10 mens, 9 womens, 14 slippery_floor) until every class has 20 images (100 in total). The copies are made only
from the unseen photos, with a random rotation (up to 12 degrees), zoom (0.75 to 1.25), shift, brightness, contrast, colour, blur and noise, and no mirroring.
The box is moved with the picture. Because the copies come from the same photos they are not new samples, so test 1 (the 67 originals) is the main result and test 2 is a
robustness check. Results: [`../results/unseen/README.md`](../results/unseen/README.md).
