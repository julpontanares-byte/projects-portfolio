# Juliet Pontanares: Projects Portfolio

BS Computer Science, 4th Year
GitHub profile: [github.com/julpontanares-byte](https://github.com/julpontanares-byte)

This repository collects the team projects, collaborations, and laboratory activities I worked on, with the source code, documentation, and results for each one. The main computer vision project is **BuzzBee**, the other two projects are software development collaborations, and the Computer Vision laboratory activities are in [`cv-labs/`](cv-labs/).

---

## Projects at a glance

| Project | Type | What it does | Main tech | Folder | Original repo |
|---|---|---|---|---|---|
| **BuzzBee** | Computer Vision (team) | Autonomous 4WD delivery robot with real-time sign detection, delivery decisions, and obstacle avoidance | Python, YOLOv8, PyTorch, OpenCV, ESP32 | [`BuzzBee/`](BuzzBee/) | [pau-827/BuzzBee](https://github.com/pau-827/BuzzBee) |
| **campusKubo** | Application Development (team) | Boarding house and bedspace finder for students, with Tenant, Manager, and Admin portals | Python, Flet, SQLite, Argon2 | [`campusKubo/`](campusKubo/) | [ferenimedez-stab/campusKubo-Boarding-Bedspace-Finder-for-Students](https://github.com/ferenimedez-stab/campusKubo-Boarding-Bedspace-Finder-for-Students) |
| **FocusBreaker** | Desktop app (team) | Customizable productivity timer with scheduled breaks, streaks, and work modes | Python, PySide6 / Flet, SQLite | [`focusBreakerv2/`](focusBreakerv2/) | [ferenimedez-stab/focusBreakerv2](https://github.com/ferenimedez-stab/focusBreakerv2) |

---

## 1. BuzzBee: Vision-Based Autonomous 4WD Delivery Robot

**Course:** Computer Vision, BS Computer Science 4A · **Instructor:** Elena Clarexe Gulane

**Team:** Ven John Rey Lavapie, Ivy Pauline Muit, Ayelyn Janne Panliboton, Juliet Pontanares, Rhea Lizza Sanglay

### Overview

BuzzBee is a camera-based autonomous delivery robot that recognizes five indoor sign classes and uses real-time detections to determine its movements. It navigates toward assigned delivery destinations, avoids restricted areas and obstacles, and stops at the exit after completing its deliveries.

| Class | Meaning |
|---|---|
| `exit` | Final destination after completing deliveries |
| `mens_restroom` | Delivery destination |
| `womens_restroom` | Delivery destination |
| `no_entry` | Restricted area (stop and turn away) |
| `slippery_floor` | Hazard (slow down) |

### Methodology

1. **Dataset:** Three public Roboflow datasets, cleaned and balanced into 1,499 training images, 100 validation images, and 102 test images, with 67 independently collected unseen photos.
2. **Preprocessing:** Duplicate removal, class balancing, image augmentation, and 640×640 input resizing.
3. **Model:** YOLOv8n fine-tuned from COCO-pretrained weights using transfer learning on Google Colab, with up to 100 training epochs and early stopping.
4. **Evaluation:** Precision, recall, F1-score, mAP, and confusion matrices across validation, test, and unseen datasets.
5. **Decision-making:** Real-time sign detection, consecutive-frame confirmation, destination tracking, and camera-based obstacle avoidance.
6. **Robot control:** Wi-Fi communication between the vision system and ESP32 for motor control, LED indicators, and buzzer signals.

### Results

| Set | Precision | Recall | F1-score | mAP@0.5 | mAP@0.5:0.95 |
|---|---|---|---|---|---|
| Validation (100 images) | 0.965 | 0.960 | 0.962 | 0.989 | 0.818 |
| Test split (102 images) | 0.944 | 0.932 | 0.938 | 0.962 | 0.758 |
| Unseen set (67 images) | 0.844 | 0.652 | 0.736 | 0.734 | 0.608 |

The final model achieved strong performance on the validation and test datasets. Performance decreased on independently collected robot-camera images, particularly for unfamiliar restroom and exit signs. This highlights the need for more diverse training data to improve real-world generalization.

### Status

Final-stage implementation integrates the SEE → DECIDE → ACT workflow, including live sign recognition, autonomous delivery logic, camera-based obstacle avoidance, and ESP32 motor control. Further testing is needed to evaluate delivery reliability under different indoor conditions.

**Details, setup, and usage:**
- [Final Version](BuzzBee/final%20version/README.md)
- [Midterm Version](BuzzBee/midterm%20version/README.md)

---

## 2. campusKubo: Boarding and Bedspace Finder for Students

**Team:** BoardGirls

### Overview
A Flet (Python) application that helps students find boarding houses while giving property managers and administrators the tools to run the platform safely. It has three role-based portals:

- **Tenant:** advanced filtering, reservations with automatic capacity updates, notifications, and an AI-assisted recommendation widget.
- **Manager:** listing creation and editing, amenities and capacity management.
- **Admin:** listing approvals, role-based access control, user management, and audit logging.

### Highlights
- Argon2 password hashing, password policy, account lockout, and audit logs
- SQLite storage with WAL journaling and seeded demo data
- Analytics cards and charts for bookings, revenue, and occupancy
- Pytest suite with 8 tests (3 unit and 5 integration/functional)

**Details, setup, and usage:** [`campusKubo/README.md`](campusKubo/README.md)

---

## 3. FocusBreaker: Productivity Timer

### Overview
A customizable productivity timer inspired by the Pomodoro technique. It schedules automated breaks, tracks streaks, and offers three work modes:

- **Normal:** 25-minute work intervals and 5-minute breaks, with snooze and skip.
- **Strict:** 52-minute work intervals, 17-minute breaks, and full-screen overlays.
- **Focused:** deep work with no breaks until the end, followed by mandatory breaks.

### Highlights
- Randomized break media (videos and images) and a streak and quality-score system
- Session history and analytics dashboard
- System tray integration and a settings panel
- Test suite covering the timer, scheduler, session manager, streaks, and mode controller

**Details, setup, and usage:** [`focusBreakerv2/README.md`](focusBreakerv2/README.md)

---

## Computer Vision laboratory activities

Individual Google Colab notebooks from the Computer Vision course are in [`cv-labs/`](cv-labs/). The full list of activities, with a summary of each, is in [`cv-labs/README.md`](cv-labs/README.md).

---

## Repository structure

```
projects-portfolio/
├── README.md
├── BuzzBee/
│   ├── midterm version/    # Indoor sign recognition
│   └── final version/      # Autonomous delivery robot
├── campusKubo/             # Boarding house finder
├── focusBreakerv2/         # Productivity timer app
└── cv-labs/                # Computer Vision laboratory activities
```

Each project contains documentation, source code, installation steps, and usage instructions.

## Topics

`computer-vision` · `yolov8` · `object-detection` · `deep-learning` · `opencv` · `python` · `robotics` · `esp32` · `iot` · `autonomous-robot` · `portfolio`

## Notes and attribution

- These projects were developed with teammates. Each project's folder was imported with its full commit history, so the original contributors are credited in the Git log.
- The BuzzBee project uses publicly available Roboflow datasets and independently collected unseen test images. Dataset sources, licenses, and attribution are documented in the [Dataset README](BuzzBee/final%20version/dataset/README.md).
- Ultralytics YOLOv8 and OpenCV are used under their respective licenses.
