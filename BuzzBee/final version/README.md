# BuzzBee: Vision-Based Autonomous Delivery Robot

> Computer Vision course, Final Project. Repository for the **Final** submission.
> The Midterm work is kept untouched in [`../midterm version/`](../midterm%20version/).

## Bumblebee na Pink Group

| Member | GitHub profile |
|---|---|
| Ven John Rey Lavapie | [github.com/username](https://github.com/username) |
| Ivy Pauline Muit | [github.com/pau-827](https://github.com/pau-827) |
| Ayelyn Janne Panliboton | [github.com/username](https://github.com/username) |
| Juliet Pontanares | [github.com/julpontanares-byte](https://github.com/julpontanares-byte) |
| Rhea Lizza Sanglay | [github.com/rhsanglay-gif](https://github.com/rhsanglay-gif) |

**Assigned Group Project Specialization:** Specialization 4 - Vision-Based Autonomous Delivery Robot.

## Project description

BuzzBee is a small delivery robot that **looks at indoor signs and decides what to do**. It has two delivery
targets, the **men's restroom** and the **women's restroom**, and it must reach **both**, in whichever order
the camera sees them first. After both deliveries it drives to the **exit** sign and stops for the day.
On the way it slows down at a **slippery floor** sign and stops and turns around at a **no entry** sign.

The robot is never driven by hand, by a prerecorded video, or by timed motor commands: every action comes from
what the live camera sees.

**Destination:** by default BuzzBee must reach both restrooms and then the exit (`--dest both`). The operator can instead choose
`--dest mens`, `--dest womens` (one restroom, then the exit) or `--dest exit` (straight to the exit), or press **D** while the robot is
stopped. A restroom sign that is not part of the chosen destination is shown but not delivered to.

### The BuzzBee Robot

<table>
  <tr>
    <td align="center"><img src="assets/buzzbee_side.jpg" alt="BuzzBee robot, side view" width="360"></td>
    <td align="center"><img src="assets/buzzbee_front.jpg" alt="BuzzBee robot, front view" width="360"></td>
  </tr>
  <tr>
    <td align="center"><em>Side view</em></td>
    <td align="center"><em>Front view</em></td>
  </tr>
</table>

<p align="center"><em>The finished BuzzBee delivery robot. The phone camera sits on top of the body, behind the front.</em></p>

## System overview

```
 SEE                         DECIDE                                      ACT
 phone camera (on robot) --> YOLOv8n sign detector --> delivery state machine --> floor guard --> command --> ESP32 --> motors
   live Wi-Fi video          5 sign classes              (sign rules)              (camera-only      GO / SLOW / STOP /     LED + buzzer
                                                                                    obstacle check)   TURN / TURNL / BEEP
```

1. **SEE** - A smartphone mounted on the robot streams live video over Wi-Fi to a laptop (IP Webcam or DroidCam app).
2. **DECIDE** - On the laptop, a YOLOv8n model detects the signs. A state machine turns the detections into a
   behaviour (below). A sign must be seen in several frames in a row before it counts, so one wrong frame cannot
   cause an action.
3. **ACT** - The laptop sends short UDP packets over Wi-Fi (port 4210) to the ESP32: the drive commands `GO`, `SLOW`, `STOP`, `TURN` (spin right) and `TURNL` (spin left, used only by the obstacle check), `BEEP`, and `LED:R` / `LED:OFF`. The ESP32 drives the motors through the L298N driver and switches the red LED and the buzzer for the delivery signal. Wiring, speeds and the failsafe are in [`src/robot/README.md`](src/robot/README.md).

### Behaviour rules

| Sign (class) | Meaning | What the robot does |
|---|---|---|
| `mens_restroom` | Target destination 1 | Reached: stop, beep, "First/All BuzzBee Delivery Done!", then continue |
| `womens_restroom` | Target destination 2 | Same. A target seen again after its delivery shows "BuzzBee's Done There" and is not delivered twice |
| `exit` | End destination | Only after both deliveries: stop, "BuzzBee's Done for the Day!". Before that it is ignored |
| `slippery_floor` | Hazard | `SLOW`, "BuzzBee is Slowing Down" |
| `no_entry` | Forbidden | `STOP`, "BuzzBee Can't Go Here", then `TURN` until the sign is out of view, then search again |

"Reached" means the sign's bounding box is at least a set fraction of the image height (`--reach-h`, default 0.30),
i.e. the sign is close. After the exit, signs are still displayed with "Press Start to use BuzzBee Delivery Again".

### Obstacle avoidance (camera only, no extra sensors)

A second camera-based check, the **floor guard**, sits between the decision logic and the command. Before driving, face a patch of
clear floor and press **C**: the robot learns the floor colour (CIELAB) from the area just in front of it. On every frame it compares a band
in the lower part of the image with that colour. If the floor share in the centre of the band drops below `--floor-min` (0.55) for two frames,
a wall or object is close, and `GO` / `SLOW` is replaced by a spin toward the side with more floor (`TURN` right or `TURNL` left) until the
centre is free again. If it cannot find a free path within `--avoid-timeout` (15 s) it stops. `STOP` and the sign-driven `TURN` pass through
unchanged, and **the robot refuses to drive until the floor has been learned** (it sends `STOP`). `--no-avoid` switches the guard off; it is
also off when still images are replayed. Re-learn the floor (**C**) when the room or the lighting changes.

**Safety:** the robot starts stopped (READY) and moves only after **SPACE**. **E** is a software emergency stop.
If no camera frame arrives for 1 s the program sends `STOP`. Turning ends by what the camera sees; a turn that cannot
clear the sign within 20 s ends in `STOP`. The laptop repeats the current command every 0.1 s, and the ESP32 firmware stops the motors if it hears no drive command for 0.5 s
(`FAILSAFE_MS = 500` in `firmware.ino`: laptop crash, Wi-Fi loss, frozen camera); the LED also goes dark if the laptop goes quiet. TODO: describe the physical
emergency stop (the rocker switch, once confirmed).

## Hardware used

Full component list with photos and the current build: [`demonstration/BuzzBee_Delivery_Robot_Build.pdf`](demonstration/BuzzBee_Delivery_Robot_Build.pdf).

| # | Component | Role in BuzzBee |
|---|---|---|
| 1 | 4WD robot chassis (acrylic, four yellow DC gear motors with wheels) | Body of the robot; carries everything |
| 2 | ESP32 development board with expansion board and heat sink | Receives the commands (`GO`, `SLOW`, `STOP`, `TURN`, `TURNL`, `BEEP`, `LED:R/OFF`) from the laptop and controls the motors, LED and buzzer (firmware: `src/robot/firmware/firmware.ino`). Programmed over a USB Type-C data cable; the laptop needs the CH340 USB-serial driver. Commands arrive as UDP packets over Wi-Fi (port 4210) |
| 3 | L298N dual H-bridge motor driver | Drives the DC motors from the ESP32 signals |
| 4 | Rocker switch | Power switch. TODO: say which supply it switches; if it cuts the motor battery it is the physical emergency stop |
| 5 | Resistor assortment (1%, 10 ohm to 1 Mohm) | The 220 ohm one is used for the LED |
| 6 | Jumper wires, 20 cm (female-female and male-female) | Wiring |
| 7 | Active buzzer module (VCC, I/O, GND pins) | Audible delivery signal on GPIO21. It is a low-level-trigger module (the firmware sounds it with `LOW`) |
| 8 | Red LED, 5 mm (with 220 ohm resistor) | Visual delivery signal on GPIO22: on while the robot is stopped at a reached destination, together with the beep |
| 9 | Lithium cells, **unprotected** (3-cell holder in the photo), with a USB single-bay charger | Motor power. These cells have no built-in protection against overcharge, over-discharge or short circuit, so handle and charge them with care. TODO: cell model and capacity, how many cells are in series, voltage at the L298N |
| 10 | Mini breadboard | Shared connections for the LED, buzzer and power |
| 11 | Phone holder (adjustable clamp) | Mounts the camera phone on the robot |
| 12 | **Power bank** | TODO: brand/model, capacity (mAh), output (V and A), and what it powers (ESP32, phone, or both) |
| 13 | Cable ties, white, 3.6 x 150 mm (100 pcs) | Mounting parts and tidying wires |
| 14 | Wire stripper (Mitsushi, 7 in) | Tool for building |
| 15 | Smartphone | The robot's camera, streaming over Wi-Fi. TODO: phone model, app (IP Webcam or DroidCam), resolution used |
| 16 | 4 x AA battery holder (extra) | Temporary supply for testing only |

Laptop that runs the vision program: TODO (CPU/GPU, to report FPS).
Photos of the finished robot: see [`demonstration/`](demonstration/README.md).

## Software and tools

Python 3.10+, [Ultralytics YOLOv8](https://docs.ultralytics.com/) (8.4.x), PyTorch, OpenCV, NumPy, PyYAML,
Google Colab (T4 GPU) for training, Roboflow Universe (source datasets), IP Webcam / DroidCam (phone camera streaming), Arduino IDE with the ESP32 board package (firmware).

## Computer Vision methodology

- **Task:** object detection of 5 indoor sign classes in live video.
- **Detector:** YOLOv8n (single-stage, anchor-free), fine-tuned from COCO-pretrained weights (transfer learning), 640x640 input.
- **Data preparation** (`src/training/`): classes remapped by name from three public datasets; duplicates removed;
  look-alike images grouped so a group never crosses train/valid/test; grouped, class-balanced 70/15/15 split;
  the training split balanced to 300 images per class with offline augmentation (rotation, zoom, shift, brightness,
  colour, blur, motion blur, noise, JPEG; **no mirroring**, because mirrored text is never seen by the camera).
- **Training:** up to 100 epochs, early stopping (patience 30), batch 16, `fliplr=0`.
- **Decision-making:** temporal confirmation (sign seen N frames in a row), distance proxy from bounding-box height,
  and the delivery state machine in `src/vision/live_buzzbee.py`.
- **Obstacle avoidance:** a camera-only floor guard (learned floor colour in CIELAB, share of floor in a near band of the image) that turns the robot away from walls and objects.
- **Evaluation:** precision, recall, F1, mAP50 and mAP50-95 on validation and test splits, per-class confusion matrices,
  and a separate **unseen** set of robot-camera images that was never used for training or validation.

## Dataset overview

Full details, licences and attribution: [`dataset/README.md`](dataset/README.md).

Classes: `exit`, `mens_restroom`, `womens_restroom`, `no_entry`, `slippery_floor`.

| Split | Images | Notes |
|---|---|---|
| Train | 1,499 | 300 images per class after balancing (includes saved augmented copies) |
| Validation | 100 | one picture per group of look-alikes, no augmented copies |
| Test | 102 | same |
| Unseen | 67 | photographed by us, kept out of training and validation (20 exit, 10 mens, 11 womens, 20 no_entry, 6 slippery). A balanced copy of 100 images (20 per class, augmented) is used as a second test |

## Model / algorithm used

YOLOv8n, weights in [`models/best.pt`](models/best.pt). Details and loading instructions: [`models/README.md`](models/README.md).

| Split | mAP50 | mAP50-95 | Precision | Recall | F1 |
|---|---|---|---|---|---|
| Validation | 0.989 | 0.818 | 0.965 | 0.960 | 0.962 |
| Test | 0.962 | 0.758 | 0.944 | 0.932 | 0.938 |
| Unseen (67 photos) | 0.734 | 0.608 | 0.844 | 0.652 | 0.736 |

On the unseen photos the model is much weaker than on the test split, mainly for the restroom and exit signs (details in
[Sample results](#sample-results) and [`results/unseen/README.md`](results/unseen/README.md)).

YOLOv8s was also trained on the same data with the same settings as a model-size comparison. It was not more accurate on the
test split (mAP50 0.950 against 0.962) and needs about twice the inference time, so YOLOv8n was kept.
Full comparison: [`models/README.md`](models/README.md#model-size-comparison-yolov8n-vs-yolov8s).

## System architecture / workflow

```
 dataset_raw (3 Roboflow exports, not in repo)
        |  src/training/prepare_dataset.py   remap, dedupe, group, split 70/15/15
        |  src/training/augment_train.py     balance train to 300 per class
        v
   dataset/ --> src/training/train_colab.ipynb (Colab T4) --> models/best.pt
                                                                  |
 phone camera --Wi-Fi--> live_buzzbee.py: detect -> confirm -> state machine -> floor guard -> command --> ESP32 --> motors
                                  |
                        results/tests/run_*.csv  (log of every state change: SEE -> DECIDE -> ACT)

 dataset/unseen (67 photos) --> src/testing/eval_unseen.py --> results/unseen/   (never used for training or validation)
```

## Repository layout

```
final version/
  README.md
  requirements.txt
  src/
    vision/live_buzzbee.py      live detection + decision logic + commands
    training/                   count_raw.py, prepare_dataset.py, augment_train.py, train_colab.ipynb
    testing/                    eval_unseen.py, augment_unseen.py (unseen-set evaluation)
    robot/                      firmware/firmware.ino (ESP32) + README (wiring, commands, failsafe)
  dataset/                      prepared dataset (train/valid/test), unseen/, unseen_aug/ + README
  models/                       best.pt + README
  results/                      training/, evaluation/ (valid, test), tests/ (delivery runs),
                                unseen/ (unseen-set metrics), unseen_test/ (replay of unseen photos)
  demonstration/                photos, screenshots, video link + README
  report/                       final report (PDF)
```

## Installation and setup

```bash
git clone <this repository>
cd "final version"
python -m venv .venv
.venv\Scripts\activate            # Windows   (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
```

## Running the system

```bash
# 1. Check the decision logic (no camera needed). Prints PASS/FAIL for each rule.
python src/vision/live_buzzbee.py --selftest

# 2. Laptop webcam
python src/vision/live_buzzbee.py --source 0

# 3. Phone stream (IP Webcam: port 8080, DroidCam: port 4747)
python src/vision/live_buzzbee.py --app ipwebcam --phone-ip 192.168.1.5
python src/vision/live_buzzbee.py --app droidcam --phone-ip 192.168.1.5

# 4. Replay still images, e.g. the test set (no camera)
python src/vision/live_buzzbee.py --source dataset/test/images --shuffle

# 5. Full robot: phone camera + commands to the ESP32
#    (the firmware uses the static IP 192.168.137.200; the Serial Monitor prints the IP after it connects)
python src/vision/live_buzzbee.py --app ipwebcam --phone-ip 192.168.137.50 --esp-ip 192.168.137.200

# Choose the destination: both (default) | mens | womens | exit
python src/vision/live_buzzbee.py --app ipwebcam --phone-ip 192.168.137.50 --esp-ip 192.168.137.200 --dest womens

# 6. Evaluate on the unseen set (results/unseen/orig), then on the balanced copy (results/unseen/aug20)
python src/testing/eval_unseen.py
python src/testing/augment_unseen.py --write
python src/testing/eval_unseen.py --images dataset/unseen_aug --name aug20

# 7. Replay the unseen photos through the decision logic (log in results/unseen_test)
python src/vision/live_buzzbee.py --source dataset/unseen/images --log-dir results/unseen_test --shot-dir results/unseen_test/screenshots
```

Without `--esp-ip` the commands are only printed (dry run), so everything above can be tried without the robot.
The phone IP above is an example; use the one shown in the camera app. **Before the robot drives, face clear floor and press C** (see
[Obstacle avoidance](#obstacle-avoidance-camera-only-no-extra-sensors)); without it the robot stays stopped. Add `--no-avoid` to turn the floor guard off.

Keys: **SPACE** start / start again, **C** learn the floor colour (face clear floor), **D** change destination (only while stopped), **E** emergency stop, **S** screenshot (saved to `demonstration/screenshots/`),
**F** fullscreen, **Q** or **Esc** quit. Distance thresholds (`--reach-h`, `--noentry-h`, `--slow-h`) must be calibrated
on the real robot with the phone mounted; the box height is shown on each detection as `h=`.
Every state change is logged to `results/tests/run_<time>.csv`.

To rebuild the dataset or retrain, see [`dataset/README.md`](dataset/README.md) and `src/training/train_colab.ipynb`.

## Sample results

### Training curves (YOLOv8n, 100 epochs, best epoch 89)

<p align="center"><img src="results/training/v1/results.svg" alt="YOLOv8n training curves" width="900"></p>

### Confusion matrices (normalised, YOLOv8n)

| Validation split (100 images) | Test split (102 images) |
|---|---|
| <img src="results/evaluation/v1/valid/confusion_matrix_normalized.svg" alt="Validation confusion matrix" width="420"> | <img src="results/evaluation/v1/test/confusion_matrix_normalized.svg" alt="Test confusion matrix" width="420"> |

The "background" row and column come from the very low confidence (0.001) that Ultralytics uses when it evaluates; the robot itself only acts on detections of 0.5 or more.
Counts instead of fractions: `results/evaluation/v1/valid/confusion_matrix.svg` and `results/evaluation/v1/test/confusion_matrix.svg`.

### Unseen set (67 photos taken by us, never used for training or validation)

| Confusion matrix at the robot's threshold (confidence 0.5) | Precision-recall curve (all classes) |
|---|---|
| <img src="results/unseen/orig/robot_view_confusion.png" alt="Unseen confusion matrix at conf 0.5" width="420"> | <img src="results/unseen/orig/val/BoxPR_curve.png" alt="Unseen PR curve" width="420"> |

### Precision-recall curves and predictions

| Test split PR curve | Validation split PR curve |
|---|---|
| <img src="results/evaluation/v1/test/BoxPR_curve.svg" alt="Test PR curve" width="420"> | <img src="results/evaluation/v1/valid/BoxPR_curve.svg" alt="Validation PR curve" width="420"> |

| Test split: model predictions | Unseen set: model predictions |
|---|---|
| <img src="results/evaluation/v1/test/val_batch0_pred.jpg" alt="Test predictions" width="420"> | <img src="results/unseen/orig/val/val_batch0_pred.jpg" alt="Unseen predictions" width="420"> |

### Where the files are

| | |
|---|---|
| Test confusion matrix (YOLOv8n) | `results/evaluation/v1/test/confusion_matrix.svg` |
| Training curves (YOLOv8n) | `results/training/v1/results.svg` |
| Unseen-set confusion matrix and metrics | `results/unseen/orig/` (summary.txt, robot_view_confusion.png, `val/`) |
| Pictures of every unseen-set mistake | `results/unseen/orig/mistakes/` |
| Live interface screenshots | `demonstration/screenshots/` |

**Test split:** the only errors were 4 wrong-class predictions out of 106 boxes (2 `no_entry` and 1 `womens_restroom` predicted as another class, and 1 `slippery_floor` as `no_entry`).

**Unseen set (67 photos taken by us, never used for training or validation):** mAP50 0.734 (test split: 0.962). At the robot's threshold (confidence 0.5)
37 of 67 signs were found correctly (55%): `slippery_floor` 6/6, `no_entry` 19/20, `exit` 10/20, `mens_restroom` 2/10, `womens_restroom` 0/11.
Most misses are signs the model finds in the right place but with low confidence (0.1 to 0.4), and two men's signs were read as `exit`.
The unseen signs have designs that the training data does not contain (for example a "Comfort Room" plaque, MALE/FEMALE tags and a red EXIT sticker),
and lowering the threshold to 0.25 only raises the result to 42/67. So the weak point is generalisation to new sign designs, not the threshold.
On the balanced copy (100 images, 20 per class) the result is similar (mAP50 0.719, 52/100); those copies are augmented versions of the same
photos, so test 1 is the main result. TODO: add the outcome of the delivery test runs, and the result after any retraining.

## Links to required materials

| Material | Where |
|---|---|
| Source code | [`src/`](src/) |
| Dataset information | [`dataset/README.md`](dataset/README.md) |
| Trained model | [`models/`](models/README.md) |
| Specialization test (delivery): runs, logs| [`results/tests/README.md`](results/tests/README.md) -demo video link found in final report appendix [`report/`](report/)|
| Unseen-set evaluation (67 photos) | [`results/unseen/README.md`](results/unseen/README.md), replay logs in [`results/unseen_test/`](results/unseen_test/README.md) |
| ESP32 firmware, wiring and commands | [`src/robot/README.md`](src/robot/README.md) |
| Photos, screenshots, SEE-DECIDE-ACT evidence | [`demonstration/README.md`](demonstration/README.md) |
| Robot components and current build | [`demonstration/BuzzBee_Delivery_Robot_Build.pdf`](demonstration/BuzzBee_Delivery_Robot_Build.pdf) |
| Final report | [`report/`](report/) |

## Licence and attribution

**Code and documentation:** Copyright (c) 2026 Bumblebee na Pink. All rights reserved.
Created for coursework (Computer Vision, BS Computer Science 4A). This applies to our own code in `src/` and our documentation.
It does not apply to the datasets or to Ultralytics YOLO, which keep their own licences below.

**Datasets (cited as required):** the training images come from three public datasets on Roboflow Universe, all licensed
**CC BY 4.0** (https://creativecommons.org/licenses/by/4.0/). We modified them: classes remapped by name,
duplicates removed, images regrouped and split 70/15/15, and the training split balanced with offline augmentation.

1. g-lcuz4. (2026). *KPDL - The Indoor Signs 2* (Version 3). Roboflow Universe. https://universe.roboflow.com/g-lcuz4/kpdl-the-indoor-signs-2/dataset/3
2. nspectra. (2026). *Exit Sign* (Version 1). Roboflow Universe. https://universe.roboflow.com/nspectra/exit-sign-wpguc/dataset/1
3. International Islamic University Malaysia. (2026). *Signage Detection* (Version 5). Roboflow Universe. https://universe.roboflow.com/international-islamic-university-malaysia-gqhje/signage-detection/dataset/5

The **unseen** test photos (`dataset/unseen/`) were taken and annotated by our group (annotation tool: makesense.ai).

**Model and tools:** `models/best.pt` is YOLOv8n from [Ultralytics](https://github.com/ultralytics/ultralytics) (AGPL-3.0), fine-tuned by us.
The Midterm version used a different dataset (KPDL v11, CC BY-NC-SA 4.0); see `../midterm version/README.md`.
