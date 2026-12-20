# Demonstration evidence

The videos are hosted externally on Google Drive.

**Demonstration videos (Google Drive):** [BuzzBee demonstration videos](https://drive.google.com/drive/folders/1j2QRshOjRoA0z-gqRZyg61fpgn7TmiSX?usp=sharing)

## The robot

<table>
  <tr>
    <td align="center"><img src="../assets/buzzbee_side.jpg" alt="BuzzBee robot, side view" width="300"></td>
    <td align="center"><img src="../assets/buzzbee_front.jpg" alt="BuzzBee robot, front view" width="300"></td>
  </tr>
  <tr>
    <td align="center"><em>Side view</em></td>
    <td align="center"><em>Front view</em></td>
  </tr>
</table>

Components, wiring and the current build: [`BuzzBee Delivery Robot Build.pdf`](BuzzBee%20Delivery%20Robot%20Build.pdf).

## Required items checklist

| Required evidence | File or link | Done |
|---|---|---|
| Robot components and current build | [`BuzzBee Delivery Robot Build.pdf`](BuzzBee%20Delivery%20Robot%20Build.pdf) | Yes |
| Photographs of the completed robot | `../assets/` (front and side, shown above). | Yes |
| Screenshots of Computer Vision output (detections, live interface in each state) | [`screenshots/`](screenshots/) (9 screenshots, listed below) | Yes |
| Video: delivery of both targets, then the exit | [Google Drive folder](https://drive.google.com/drive/folders/1Haui9Vb5imHyioo6NdFLqbry-nZ_-aPk?usp=drive_link) | Yes |
| Obstacle avoidance: screenshot of the floor guard overlay (red = not floor) and of the robot turning away from a wall | Overlay shown in Figure 10 of the [final report](../report/). | Yes |
| Evidence of the full SEE -> DECIDE -> ACT process | see below | Yes |
| Final testing results | [`../results/tests/`](../results/tests/README.md), [`../results/unseen/`](../results/unseen/README.md), [final report](../report/) | Yes |

## SEE -> DECIDE -> ACT evidence

- **SEE:** the screenshots below show the live interface with the camera frame, the detected sign, its confidence and its box height (`h=`).
- **DECIDE:** the banner and the state shown on the interface (for example "BuzzBee is Slowing Down", state `RUNNING`, command `SLOW`),
  and the log `results/tests/run_<time>.csv`, which records every state change with the detections that caused it.
- **ACT:** the command sent to the ESP32 (printed as `[CMD] ...` and logged), shown together with the robot moving in the demonstration video.
  The terminal also prints `[LED] R/OFF` (red LED at a delivery) and `[FLOOR] blocked ... -> TURN/TURNL` / `[FLOOR] clear` when the floor guard turns the robot.

### Screenshots of the live interface

These nine screenshots were taken with **S** while still images were replayed through the program (`--source <image folder>`).
The replay checks the SEE -> DECIDE logic without the robot. The file name and `(truth: ...)` under each frame are the replayed image, and the FPS shown is the
replay limit (5 FPS), not the robot's speed. The robot itself, driving with the live phone camera, is shown in the demonstration video.

| State | Screenshot |
|---|---|
| Standby, waiting for SPACE | <img src="screenshots/buzzbee_20261219_104440_178.png" width="360"> |
| First delivery done (men's restroom, stop + beep + LED) | <img src="screenshots/buzzbee_20261219_104458_410.png" width="360"> |
| All deliveries done (women's restroom) | <img src="screenshots/buzzbee_20261219_104501_274.png" width="360"> |
| Heading to the exit | <img src="screenshots/buzzbee_20261219_104505_268.png" width="360"> |
| Delivered target seen again ("BuzzBee's Done There") | <img src="screenshots/buzzbee_20261219_104510_774.png" width="360"> |
| Slippery floor: slowing down | <img src="screenshots/buzzbee_20261219_104528_849.png" width="360"> |
| No entry: stopped | <img src="screenshots/buzzbee_20261219_104544_180.png" width="360"> |
| No entry: turning away | <img src="screenshots/buzzbee_20261219_104546_260.png" width="360"> |
| Exit reached: "Done for the Day" | <img src="screenshots/buzzbee_20261219_104602_514.png" width="360"> |

Screenshots of the replay on the unseen photos go to `../results/unseen_test/screenshots/`.