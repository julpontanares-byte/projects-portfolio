# Unseen-set results

The unseen set is 67 photos we took ourselves (`dataset/unseen/`). They were never used for training or validation, and a near-duplicate check against
train, valid and test found no overlap. Model: YOLOv8n, `models/best.pt`.
Produced by `python src/testing/eval_unseen.py` (test 1) and `python src/testing/eval_unseen.py --images dataset/unseen_aug --name aug20` (test 2).

| | Test 1: 67 original photos (`orig/`) | Test 2: balanced copy, 100 images (`aug20/`) |
|---|---|---|
| mAP50 | 0.734 | 0.719 |
| mAP50-95 | 0.608 | 0.580 |
| Precision / recall | 0.844 / 0.652 | 0.850 / 0.645 |
| Correct at the robot's threshold (confidence 0.5) | 37 / 67 (55%) | 52 / 100 (52%) |

For comparison, the test split of the main dataset gives mAP50 0.962.

Per-class mAP50 (standard metrics, confidence 0.001):

| Class | Test 1 | Test 2 |
|---|---|---|
| exit | 0.650 | 0.645 |
| mens_restroom | 0.458 | 0.449 |
| womens_restroom | 0.581 | 0.520 |
| no_entry | 0.988 | 0.985 |
| slippery_floor | 0.995 | 0.995 |

"Robot view" at confidence 0.5 (what the live program uses; a sign counts as correct if the class is right and the box overlaps the label with IoU of at least 0.5):

| Class | Test 1 correct | Test 2 correct |
|---|---|---|
| exit | 10 / 20 | 10 / 20 |
| mens_restroom | 2 / 10 | 3 / 20 |
| womens_restroom | 0 / 11 | 1 / 20 |
| no_entry | 19 / 20 | 19 / 20 |
| slippery_floor | 6 / 6 | 19 / 20 |
| **All** | **37 / 67** (2 wrong class, 28 missed, 2 false-alarm boxes) | **52 / 100** (3 wrong class, 45 missed, 2 false-alarm boxes) |

## What the results show

- `no_entry` and `slippery_floor` transfer well to new photos.
- `exit`, `mens_restroom` and `womens_restroom` do not. In most misses the model finds the sign in the right place but with a low confidence (about 0.1 to 0.4),
  so it falls under the 0.5 threshold. Two men's signs were read as `exit` with confidence 0.75.
- The unseen photos include designs that the training data does not contain (a "Comfort Room" plaque, MALE/FEMALE tags, a red EXIT sticker, a green exit light box).
- Lowering the threshold does not fix it: at 0.25 the robot view gives 42 / 67 (for diagnosis only; the threshold was not tuned on this set).
- On the robot, a restroom sign that scores below 0.5 is never confirmed, so a delivery would not happen. More training photos of different sign designs are the real fix.

## Test 2 is a robustness check, not new evidence

`dataset/unseen_aug/` adds augmented copies (rotation, zoom, shift, brightness, colour, blur, noise, no mirroring) of the under-represented classes
(mens 10 -> 20, womens 11 -> 20, slippery_floor 6 -> 20). The copies come from the same photos, so they are not independent samples. Test 1 is the
headline result.

## Files in `orig/` and `aug20/`

| File | Content |
|---|---|
| `summary.txt` | all numbers above for that run |
| `robot_view_confusion.png` / `.csv` | confusion matrix at confidence 0.5 (rows: true class plus "background", columns: predicted class plus "missed") |
| `robot_view_per_image.csv` | result (correct, wrong class, missed) for every image |
| `val/` | Ultralytics output: confusion matrix, PR / F1 / P / R curves |
| `mistakes/` | each image with a wrong, missed or extra detection, drawn with the predictions |
