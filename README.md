# BuzzBee: Vision-Based Autonomous Delivery Robot

BuzzBee is a delivery robot that reads indoor signs with a camera and decides what to do. A YOLOv8n model recognizes five signs
(`exit`, `mens_restroom`, `womens_restroom`, `no_entry`, `slippery_floor`) and turns each one into a driving decision.

**Course:** Computer Vision, BS Computer Science – 4A · **Group Project Specialization 4:** Vision-Based Autonomous Delivery Robot ·
**Instructor:** Elena Clarexe Gulane

| Member | GitHub profile |
|---|---|
| Ven John Rey Lavapie | [github.com/ven-62](https://github.com/ven-62) |
| Ivy Pauline Muit | [github.com/pau-827](https://github.com/pau-827) |
| Ayelyn Janne Panliboton | [github.com/vapieee](https://github.com/vapieee) |
| Juliet Pontanares | [github.com/julpontanares-byte](https://github.com/julpontanares-byte) |
| Rhea Lizza Sanglay | [github.com/rhsanglay-gif](https://github.com/rhsanglay-gif) |

## Meet Our BuzzBee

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

<p align="center"><em>BuzzBee, our vision-based 4WD delivery robot, in its finished body.</em></p>

## What is in this repository

The repository has two folders, one for each stage of the course project. Each one is complete on its own and has its own README.

| | [Midterm version](midterm%20version/) | [Final version](final%20version/) |
|---|---|---|
| **Stage** | SEE → RECOGNIZE | SEE → RECOGNIZE → DECIDE → ACT |
| **What it does** | Recognizes the five signs from an image or webcam and shows the result with a simulated decision (nothing moves) | The same detector drives a real 4WD robot: a phone camera streams to a laptop, a state machine decides, and an ESP32 moves the motors, LED and buzzer |
| **Dataset** | KPDL Indoor Signs v11, 686 images | Three Roboflow datasets rebuilt into 1,701 images (balanced to 300 per class in training, split by groups) |
| **Model** | YOLOv8n, 50 epochs | YOLOv8n, 100 epochs (YOLOv8s was compared and not chosen) |
| **Unseen test** | 35 photos | 67 photos (plus a 100-image balanced copy as a robustness check) |
| **Main program** | `src/vision/live_demo.py` | `src/vision/live_buzzbee.py` (and `src/robot/firmware/firmware.ino` for the ESP32) |
| **Start reading** | [`midterm version/README.md`](midterm%20version/README.md) | [`final version/README.md`](final%20version/README.md) |

Folders inside each version (same layout in both): `dataset/`, `models/` (trained `best.pt`), `src/` (code), `results/` (training, evaluation and test results),
`demonstration/` (screenshots and evidence), and `requirements.txt`.

## The five signs and what the robot does

| Class | Meaning | Robot behavior in the Final |
|---|---|---|
| `mens_restroom`, `womens_restroom` | Delivery targets | Stop, beep and light the red LED at each one (both must be reached, in any order), then continue |
| `exit` | End destination | After all deliveries: stop for the day |
| `slippery_floor` | Hazard | Slow down while the sign is visible |
| `no_entry` | Restricted area | Stop, turn away until the sign is out of view, then search again |

## Results at a glance

![mAP@0.5 of the Midterm and Final models on the test split and on unseen photos](assets/midterm_vs_final.png)

| | Midterm | Final |
|---|---|---|
| Test split: mAP@0.5 / mAP@0.5:0.95 | 0.957 / 0.812 | 0.962 / 0.758 |
| Test split: precision / recall / F1 | 0.923 / 0.932 / 0.928 | 0.944 / 0.932 / 0.938 |
| Unseen photos: mAP@0.5 / mAP@0.5:0.95 | 0.327 / 0.211 (35 photos) | 0.734 / 0.608 (67 photos) |
| Unseen photos: signs found correctly at confidence 0.5 | not measured | 37 of 67 (55%) |

Both models score high on their test split, which comes from the same sources as the training data. The unseen photos are the fair measure of real-world
performance, and the Final model is much better there than the Midterm model. It is still weak on restroom and exit signs with designs it has not seen
(`no_entry` and `slippery_floor` transfer well). The two unseen sets are different, so the unseen numbers are not a like-for-like comparison. Details are in each version's `models/README.md`
and in [`final version/results/unseen/README.md`](final%20version/results/unseen/README.md).

### Midterm evaluation images

| Training curves | Test split: confusion matrix (normalized) | Unseen set: confusion matrix (normalized) |
|---|---|---|
| <img src="midterm%20version/results/training/results.png" width="320"> | <img src="midterm%20version/results/evaluation/test/confusion_matrix_normalized.png" width="320"> | <img src="midterm%20version/results/evaluation/unseen/confusion_matrix_normalized.png" width="320"> |

More: [`midterm version/results/`](midterm%20version/results/) (PR and F1 curves, sample predictions, live-demo screenshots).

### Final evaluation images

| Training curves | Test split: confusion matrix (normalized) | Validation split: confusion matrix (normalized) |
|---|---|---|
| <img src="final%20version/results/training/v1/results.svg" width="320"> | <img src="final%20version/results/evaluation/v1/test/confusion_matrix_normalized.svg" width="320"> | <img src="final%20version/results/evaluation/v1/valid/confusion_matrix_normalized.svg" width="320"> |

The "background" column in these Ultralytics matrices counts low-confidence guesses (the evaluation uses a threshold of 0.001). The robot itself only uses detections above 0.5.

| Unseen photos at the robot's threshold (0.5) | Unseen photos: precision–recall curve | Test split: precision–recall curve |
|---|---|---|
| <img src="final%20version/results/unseen/orig/robot_view_confusion.png" width="320"> | <img src="final%20version/results/unseen/orig/val/BoxPR_curve.png" width="320"> | <img src="final%20version/results/evaluation/v1/test/BoxPR_curve.svg" width="320"> |

More: [`final version/results/`](final%20version/results/) has `training/`, `evaluation/`, `unseen/` (including pictures of every mistake) and `tests/` (logs of the robot runs).
The YOLOv8s comparison is in `training/v2` and `evaluation/v2`.

## How to run

Install once, then run the commands from inside the folder of the version you want.

```bash
git clone https://github.com/pau-827/BuzzBee.git
cd BuzzBee
pip install -r "final version/requirements.txt"        # the Midterm folder has its own requirements.txt
```

| Version | Check it works (no camera or robot needed) | Live program |
|---|---|---|
| Midterm (`cd "midterm version"`) | `python src/vision/live_demo.py --source dataset/test/images` | `python src/vision/live_demo.py` (laptop webcam) |
| Final (`cd "final version"`) | `python src/vision/live_buzzbee.py --selftest` | `python src/vision/live_buzzbee.py --app ipwebcam --phone-ip <phone IP> --esp-ip <ESP32 IP>` |

Without `--esp-ip` the Final program only prints its commands (dry run). The full list of options, keys and safety behavior is in
[`final version/README.md`](final%20version/README.md).

## Project materials

| Material | Location |
|---|---|
| Midterm report | [`midterm version/report/`](https://github.com/pau-827/BuzzBee/tree/main/midterm%20version/report) |
| Final report | TODO: [`final version/report/`](https://docs.google.com/document/d/1_ccVRJrJ1Umh2-S-eBz2RlaitZrZPLVCnJYRb-Z7wts/edit?usp=sharing)|
| Final test logs and evidence | [`final version/results/tests/`](final%20version/results/tests/README.md) and [`final version/demonstration/`](final%20version/demonstration/README.md) |
| Robot hardware, wiring and firmware | [`final version/src/robot/README.md`](final%20version/src/robot/README.md) |
| Datasets and licenses | [`final version/dataset/README.md`](final%20version/dataset/README.md) (three Roboflow datasets, CC BY 4.0) and [`midterm version/dataset/README.md`](midterm%20version/dataset/README.md) (KPDL v11, CC BY-NC-SA 4.0) |

## Repository structure

```
BuzzBee/
├── README.md                this file
├── assets/                  image used in this README
├── midterm version/         Midterm: SEE → RECOGNIZE (README, dataset, models, src, results, demonstration)
└── final version/           Final: SEE → DECIDE → ACT (README, dataset, models, src, results, demonstration)
```
