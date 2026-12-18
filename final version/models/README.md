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

Comparison: YOLOv8s (11.1 M parameters) reached test mAP50 0.950 and F1 0.921 at about 1.5x the time per image, so YOLOv8n was kept.

## Loading and using the model

```python
from ultralytics import YOLO
model = YOLO("models/best.pt")
results = model.predict("some_image.jpg", conf=0.5)   # conf 0.5 is what the robot uses
for box in results[0].boxes:
    print(model.names[int(box.cls)], float(box.conf), box.xyxy.tolist())
```

Or run the full robot program: `python src/vision/live_buzzbee.py --model models/best.pt --source 0`.
