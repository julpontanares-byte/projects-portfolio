# Demonstration evidence

Videos may be hosted externally (Google Drive, YouTube); put the links below.

## Required items checklist

| Required evidence | File or link | Done |
|---|---|---|
| Robot components and current build | `BuzzBee_Delivery_Robot_Build.pdf` (copy the build document here) | TODO |
| Photographs of the completed robot (front, side, top, camera mount, ESP32 and wiring) | `photos/` | TODO |
| Screenshots of Computer Vision output (detections, live interface in each state) | `screenshots/` | TODO |
| Video: delivery of both targets, then the exit | TODO link | TODO |
| Obstacle avoidance: screenshot of the floor guard overlay (red = not floor) and of the robot turning away from a wall | `screenshots/` | TODO |
| Close-up of the red LED and buzzer wiring, and the ESP32 Serial Monitor output | `photos/` | TODO |
| Evidence of the full SEE -> DECIDE -> ACT process | see below | TODO |
| Final testing results | `../results/` | TODO |

## SEE -> DECIDE -> ACT evidence

- **SEE:** screenshots of the live interface showing the phone camera frame with the detected signs, confidence and box height (`h=`).
- **DECIDE:** the banner and state shown on the interface (for example "BuzzBee is Slowing Down", state `RUNNING`, command `SLOW`),
  and the log `results/tests/run_<time>.csv`, which records every state change with the detections that caused it.
- **ACT:** the command sent to the ESP32 (printed as `[CMD] ...` and logged) together with the robot visibly doing it in the delivery video.
  The terminal also prints `[LED] R/OFF` (red LED at a delivery) and `[FLOOR] blocked ... -> TURN/TURNL` / `[FLOOR] clear` when the obstacle check turns the robot.

Suggested screenshots (press **S** in the program): slippery floor slowing, no entry turning, first delivery, all deliveries, exit "Done for the Day",
and the floor guard turning away from a wall. Screenshots of the replay on the unseen photos go to `../results/unseen_test/screenshots/`.
The `[CMD] ...` lines in the terminal and the ESP32 Serial Monitor output are good ACT evidence too.
