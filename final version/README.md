# BuzzBee: Vision-Based Autonomous Delivery Robot

> Computer Vision course, Final Project. Repository for the **Final** submission.
> The Midterm work is kept untouched in [`../midterm version/`](../midterm%20version/).

## Bumblebee na Pink Group

| Member |
|---|
| Ven John Lavapie |
| Ivy Pauline Muit |
| Ayelyn Janne Panliboton |
| Juliet Pontanares |
| Rhea Lizza Sanglay |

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

## System overview

```
 SEE                         DECIDE                          ACT
 phone camera (on robot) --> YOLOv8n sign detector --> delivery state machine --> command --> ESP32 --> motors
   live Wi-Fi video          5 sign classes              src/vision/live_buzzbee.py   GO / SLOW / STOP / TURN / BEEP
```

1. **SEE** - A smartphone mounted on the robot streams live video over Wi-Fi to a laptop (IP Webcam or DroidCam app).
2. **DECIDE** - On the laptop, a YOLOv8n model detects the signs. A state machine turns the detections into a
   behaviour (below). A sign must be seen in several frames in a row before it counts, so one wrong frame cannot
   cause an action.
3. **ACT** - The laptop sends one of five commands (`GO`, `SLOW`, `STOP`, `TURN`, `BEEP`) to the ESP32 as short UDP packets over Wi-Fi (port 4210). The ESP32 drives the motors through the L298N driver and switches the LED and buzzer for the delivery signal.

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

**Safety:** the robot starts stopped (READY) and moves only after **SPACE**. **E** is a software emergency stop.
If no camera frame arrives for 1 s the program sends `STOP`. Turning ends by what the camera sees; a turn that cannot
clear the sign within 20 s ends in `STOP`. The laptop repeats the current command every 0.1 s, and the ESP32 firmware stops the motors if it hears nothing for 0.5 s
(laptop crash, Wi-Fi loss). TODO: confirm this in the firmware and describe the physical emergency stop (the rocker switch, once confirmed).

## Hardware used

Full component list with photos and the current build: [`demonstration/BuzzBee_Delivery_Robot_Build.pdf`](demonstration/BuzzBee_Delivery_Robot_Build.pdf).

| # | Component | Role in BuzzBee |
|---|---|---|
| 1 | 4WD robot chassis (acrylic, four yellow DC gear motors with wheels) | Body of the robot; carries everything |
| 2 | ESP32 development board with expansion board and heat sink | Receives the commands (`GO`, `SLOW`, `STOP`, `TURN`, `BEEP`) from the laptop and controls the motors, LED and buzzer. Programmed over a USB Type-C data cable; the laptop needs the CH340 USB-serial driver. Commands arrive as UDP packets over Wi-Fi (port 4210) |
| 3 | L298N dual H-bridge motor driver | Drives the DC motors from the ESP32 signals |
| 4 | Rocker switch | Power switch. TODO: say which supply it switches; if it cuts the motor battery it is the physical emergency stop |
| 5 | Resistor assortment (1%, 10 ohm to 1 Mohm) | The 220 ohm one is used for the LED |
| 6 | Jumper wires, 20 cm (female-female and male-female) | Wiring |
| 7 | Active buzzer module (VCC, I/O, GND pins) | Audible delivery signal. TODO: confirm whether it triggers on a high or a low signal |
| 8 | Red LED, 5 mm (with 220 ohm resistor) | Visual delivery signal |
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
Google Colab (T4 GPU) for training, Roboflow Universe (source datasets), IP Webcam / DroidCam (phone camera streaming), ESP32 firmware tool (TODO: Arduino IDE or PlatformIO).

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
| Unseen | TODO | collected with the robot camera, kept out of training and validation |

## Model / algorithm used

YOLOv8n, weights in [`models/best.pt`](models/best.pt). Details and loading instructions: [`models/README.md`](models/README.md).

| Split | mAP50 | mAP50-95 | Precision | Recall | F1 |
|---|---|---|---|---|---|
| Validation | 0.989 | 0.818 | 0.965 | 0.960 | 0.962 |
| Test | 0.962 | 0.758 | 0.944 | 0.932 | 0.938 |
| Unseen (robot camera) | TODO | TODO | TODO | TODO | TODO |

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
 phone camera --Wi-Fi--> live_buzzbee.py: detect -> confirm -> state machine -> command --> ESP32 --> motors
                                  |
                        results/tests/run_*.csv  (log of every state change: SEE -> DECIDE -> ACT)
```

## Repository layout

```
final version/
  README.md
  requirements.txt
  src/
    vision/live_buzzbee.py      live detection + decision logic + commands
    training/                   count_raw.py, prepare_dataset.py, augment_train.py, train_colab.ipynb
    testing/                    evaluation scripts (TODO: unseen-set evaluation)
    robot/                      ESP32 firmware and robot control (TODO)
  dataset/                      prepared dataset + README
  models/                       best.pt + README
  results/                      training, validation, tests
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

# 5. Full robot: phone camera + commands to the ESP32 (IP address shown in the ESP32 Serial Monitor)
python src/vision/live_buzzbee.py --app ipwebcam --phone-ip 192.168.1.5 --esp-ip 192.168.1.60

# Choose the destination: both (default) | mens | womens | exit
python src/vision/live_buzzbee.py --app ipwebcam --phone-ip 192.168.1.5 --esp-ip 192.168.1.60 --dest womens
```

Without `--esp-ip` the commands are only printed (dry run), so everything above can be tried without the robot.

Keys: **SPACE** start / start again, **D** change destination (only while stopped), **E** emergency stop, **S** screenshot (saved to `demonstration/screenshots/`),
**F** fullscreen, **Q** or **Esc** quit. Distance thresholds (`--reach-h`, `--noentry-h`, `--slow-h`) must be calibrated
on the real robot with the phone mounted; the box height is shown on each detection as `h=`.
Every state change is logged to `results/tests/run_<time>.csv`.

To rebuild the dataset or retrain, see [`dataset/README.md`](dataset/README.md) and `src/training/train_colab.ipynb`.

## Sample results

| | |
|---|---|
| Test confusion matrix | `results/validation/v1/test/` (TODO: confirm file name) |
| Training curves | `results/training/v1/results.png` |
| Live interface screenshots | `demonstration/screenshots/` |

Known limits: on the test split the only errors were 4 wrong-class predictions out of 106 boxes (2 `no_entry` and 1 `womens_restroom` predicted as another class, and 1 `slippery_floor` as `no_entry`). `no_entry` has the fewest original photos and is
the weakest class. The test split comes from the same sources as the training data, so the unseen-set result is the
fair measure of real-world performance. TODO: add the unseen result and the outcome of the delivery test runs.

## Links to required materials

| Material | Where |
|---|---|
| Source code | [`src/`](src/) |
| Dataset information | [`dataset/README.md`](dataset/README.md) |
| Trained model | [`models/`](models/README.md) |
| Specialization test (delivery): runs, logs, video | [`results/tests/README.md`](results/tests/README.md) - video: TODO link |
| Photos, screenshots, SEE-DECIDE-ACT evidence | [`demonstration/README.md`](demonstration/README.md) |
| Robot components and current build | [`demonstration/BuzzBee_Delivery_Robot_Build.pdf`](demonstration/BuzzBee_Delivery_Robot_Build.pdf) |
| Final report | [`report/`](report/) (TODO) |

## Licence and attribution

Code: TODO (choose a licence). Datasets are from Roboflow Universe under **CC BY 4.0**; see [`dataset/README.md`](dataset/README.md) for the required attribution.
