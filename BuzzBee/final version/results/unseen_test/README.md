# Unseen photos replayed through the decision logic

The unseen photos (`dataset/unseen/images/`) were played through `live_buzzbee.py` like a camera, one photo after another, to show how the complete
SEE -> DECIDE chain (YOLOv8n, 3-frame confirmation, state machine) reacts to signs it has never seen. This is a replay of still images: no robot moved,
so it is **not** the delivery test (that is in `../tests/`).

```bash
python src/vision/live_buzzbee.py --source dataset/unseen/images --log-dir results/unseen_test --shot-dir results/unseen_test/screenshots
```

Each photo is shown for 15 frames at 5 frames per second (`--hold 15 --fps 5`). Press SPACE to start. The floor guard is off for image replay.

- `run_<date_time>.csv`: one line for every state change (time, state, command, banner, event, detections as `class:confidence:box height`).
- `screenshots/`: screenshots taken with **S** (TODO: add a few).
- Run in this folder: TODO: how many photos were replayed, destination (`--dest`), and notes (for example where the replay was stopped with **E**).

The metrics for the same photos are in [`../unseen/README.md`](../unseen/README.md).
