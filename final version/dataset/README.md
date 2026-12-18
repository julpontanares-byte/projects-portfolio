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
| Unseen (robot camera) | TODO | TODO | TODO | TODO | TODO | TODO |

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
  unseen_test/       robot-camera images, NOT referenced by data.yaml, never used for training or validation
```

## How the dataset was built

1. Download the three sources from the links above (Download dataset, YOLOv8 format, no augmentation) and unzip each into `dataset_raw/` (not in the repo).
2. `python src/training/count_raw.py dataset_raw` counts images per class per source.
3. `python src/training/prepare_dataset.py` (dry run) then `--write`: remap, de-duplicate, group, split 70/15/15 (seed 42).
4. `python src/training/augment_train.py` (dry run) then `--write`: balance the training split to 300 per class.

## Unseen set

TODO: how many images, which phone and mounting height, which locations and lighting, how the boxes were labelled,
and confirmation that none of these images was used in training or validation.
