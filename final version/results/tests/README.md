# Tests: Vision-Based Autonomous Delivery (Group Specialization)

The robot must identify its destinations from live camera input, navigate, stop at the correct zone and signal with
an LED or buzzer. BuzzBee has two target destinations (men's and women's restroom) and must reach both, then the exit.

- Program: `src/vision/live_buzzbee.py` (decision rules, obstacle avoidance and options in the main README)
- Before each run: face clear floor and press **C** so the floor guard can learn the floor (the robot does not drive without it), then press **SPACE**.
  Note the floor, lighting and whether `--no-avoid` was used.
- Run logs: `run_<date_time>.csv` in this folder, written automatically on every run. Columns: time, state, command, banner, event, detections.
- Video: TODO link
- Course layout and where the signs were placed: TODO
- Destination used in each run (`--dest both|mens|womens|exit`) and the ESP32 firmware version: TODO
- Attempts and outcomes (fill in after the test runs):

| Run | Date | Destination | Sequence seen | Delivered all? | Stopped at exit? | Floor guard turned it? | Notes |
|---|---|---|---|---|---|---|---|
| 1 | TODO | TODO | TODO | TODO | TODO | TODO | TODO |

Other result folders: `../unseen/` (metrics on our unseen photos), `../unseen_test/` (the unseen photos replayed through the decision logic, no robot), `../evaluation/` and `../training/` (model).
