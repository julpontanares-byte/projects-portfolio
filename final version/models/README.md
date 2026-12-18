# Trained model

| | |
|---|---|
| Architecture | YOLOv8n (Ultralytics 8.4.244), 3.13 M parameters, 8.6 GFLOPs |
| Starting point | COCO-pretrained `yolov8n.pt`, fine-tuned on our 5-class dataset |
| Weights file | `best.pt` (the epoch with the best validation score) |
| Input size | 640 x 640 |
| Training | Google Colab, Tesla T4; up to 100 epochs, early stopping (patience 30), batch 16, `fliplr=0` |
| Notebook | `src/training/train_colab.ipynb` |

## Recognised classes

`0 exit`, `1 mens_restroom`, `2 womens_restroom`, `3 no_entry`, `4 slippery_floor`

## Results (best.pt)

| Split | mAP50 | mAP50-95 | Precision | Recall | F1 |
|---|---|---|---|---|---|
| Validation (100 images) | 0.989 | 0.818 | 0.965 | 0.960 | 0.962 |
| Test (102 images) | 0.962 | 0.758 | 0.944 | 0.932 | 0.938 |
| Unseen (robot camera) | TODO | TODO | TODO | TODO | TODO |

Speed on a Colab T4 GPU: about 3.6 ms preprocess + 5.5 ms inference + 3.4 ms postprocess per image. This is **not** the robot's speed:
TODO: FPS and latency measured on the laptop that runs the robot (shown in the status bar of `live_buzzbee.py`).

## Model size comparison: YOLOv8n vs YOLOv8s

Both models were fine-tuned from their COCO-pretrained weights on the **same dataset with the same settings** (100 epochs maximum,
early stopping with patience 30, batch 16, 640 px, `fliplr=0`, seed 0). Only the model size differs. Speed was measured by
Ultralytics validation on a Colab Tesla T4 GPU, per image.

| | YOLOv8n (chosen) | YOLOv8s |
|---|---|---|
| Parameters | 3.13 M | 11.13 M |
| Compute | 8.6 GFLOPs | 28.4 GFLOPs |
| Validation mAP50 / mAP50-95 | 0.989 / 0.818 | 0.986 / 0.839 |
| Validation precision / recall / F1 | 0.965 / 0.960 / 0.962 | 0.973 / 0.962 / 0.967 |
| **Test mAP50 / mAP50-95** | **0.962 / 0.758** | 0.950 / 0.749 |
| **Test precision / recall / F1** | **0.944 / 0.932 / 0.938** | 0.902 / 0.940 / 0.921 |
| Test inference time | 5.5 ms | 10.8 ms |
| Test total time (preprocess + inference + postprocess) | 12.5 ms | 19.0 ms |
| Unseen (robot camera) mAP50 | TODO | TODO |

Test mAP50 per class:

| Class | YOLOv8n | YOLOv8s |
|---|---|---|
| exit | 0.970 | 0.995 |
| mens_restroom | 1.000 | 1.000 |
| womens_restroom | 1.000 | 0.915 |
| no_entry | 0.861 | 0.891 |
| slippery_floor | 0.979 | 0.949 |

**Decision: YOLOv8n.** YOLOv8s was not more accurate on the test split (0.950 against 0.962 mAP50). The per-class differences go both
ways, and with 102 test images and a single run each, gaps of about 0.01 are within the noise. YOLOv8s needs about twice the
inference time and 3.3 times the compute, which matters on the laptop that runs the robot in real time. Equal accuracy at a lower cost
favours the smaller model. TODO: add the unseen-set result for both models, and the FPS of each on the robot's laptop.

Result files: `results/training/` (curves) and `results/validation/` (confusion matrices, metrics), folders `v1` for YOLOv8n and `s_v1` for YOLOv8s (TODO: confirm names).

## Loading and using the model

```python
from ultralytics import YOLO
model = YOLO("models/best.pt")
results = model.predict("some_image.jpg", conf=0.5)   # conf 0.5 is what the robot uses
for box in results[0].boxes:
    print(model.names[int(box.cls)], float(box.conf), box.xyxy.tolist())
```

Or run the full robot program: `python src/vision/live_buzzbee.py --model models/best.pt --source 0`.
