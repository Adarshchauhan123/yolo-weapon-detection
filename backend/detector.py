import cv2
import logging
import os
from pathlib import Path
import numpy as np
from ultralytics import YOLO
from backend.config import settings, BASE_DIR

logger = logging.getLogger("detector")


def _resolve_model_path(requested: str) -> str:
    """
    Try a few sensible locations for best.pt so the app keeps working
    even if the user drops the weights file in the 'wrong' folder.
    """
    candidates = [
        Path(requested),
        BASE_DIR / "best.pt",
        BASE_DIR / "backend" / "best.pt",
        BASE_DIR / "models" / "best.pt",
        BASE_DIR / "weights" / "best.pt",
    ]
    for p in candidates:
        if p.exists() and p.is_file():
            return str(p)
    # Return original so YOLO raises a clear "file not found" error
    return str(requested)


class WeaponDetector:
    def __init__(self, model_path=None, device=None):
        raw_path = model_path or settings.MODEL_PATH
        self.model_path = _resolve_model_path(raw_path)

        if self.model_path != str(raw_path):
            logger.info(f"Model file wasn't at '{raw_path}', found it at '{self.model_path}' instead.")

        # Fallback to CPU if cuda requested but torch has no CUDA available.
        import torch
        requested_device = device or settings.DEVICE
        if "cuda" in requested_device or requested_device.isdigit():
            if not torch.cuda.is_available():
                logger.warning("CUDA requested but not available. Falling back to CPU.")
                requested_device = "cpu"

        self.device = requested_device
        self.model = None
        self.names = {}
        self.load_model()

    def load_model(self):
        try:
            if not Path(self.model_path).exists():
                logger.error("=" * 60)
                logger.error(f"❌ MODEL FILE NOT FOUND: {self.model_path}")
                logger.error(f"   Expected at one of:")
                logger.error(f"     • {BASE_DIR / 'best.pt'}   (preferred — project root)")
                logger.error(f"     • {BASE_DIR / 'backend' / 'best.pt'}")
                logger.error(f"     • {BASE_DIR / 'models' / 'best.pt'}")
                logger.error(f"   Or set WEAPON_MODEL_PATH in your .env file.")
                logger.error("=" * 60)
                return

            logger.info(f"Loading YOLO model from {self.model_path} on device {self.device}")
            self.model = YOLO(self.model_path)
            self.names = self.model.names
            logger.info("=" * 60)
            logger.info(f"✅ Model loaded. Detected classes: {self.names}")
            logger.info(f"   If none of your classes map to 'knife/gun/rifle/pistol',")
            logger.info(f"   they'll be treated as generic 'weapon' (threshold: "
                        f"{settings.CLASS_CONF.get('weapon', 0.45)}).")
            logger.info("=" * 60)
        except Exception as e:
            logger.error(f"Failed to load model: {e}")
            self.model = None
            
    def predict(self, frame, min_conf=0.25, debug=False):
        """Run inference and return list of valid detections."""
        if self.model is None or frame is None:
            return []

        # Inference threshold is the *lower* of the two so we can still
        # apply the class-specific threshold below (passing min_conf here
        # would drop everything under it in YOLO itself).
        inference_conf = max(0.1, min(min_conf, 0.25))

        results = self.model(
            frame,
            conf=inference_conf,
            iou=0.5,
            imgsz=settings.YOLO_IMG_SIZE,
            verbose=False,
            device=self.device,
            half=(self.device != "cpu")
        )

        detections = []
        raw_dump = []
        result = results[0]

        if result.boxes is not None and len(result.boxes) > 0:
            for box in result.boxes:
                cls_id = int(box.cls.item())
                conf = float(box.conf.item())
                raw_name = self.names.get(cls_id, f"class_{cls_id}")
                weapon_type = settings.canonical_weapon_label(raw_name)

                raw_dump.append({"raw": raw_name, "mapped": weapon_type, "conf": round(conf, 3)})

                # Apply class-specific threshold
                class_thresh = settings.CLASS_CONF.get(weapon_type, settings.DEFAULT_CONF_THRESHOLD)
                effective_thresh = max(class_thresh, min_conf)

                if conf < effective_thresh:
                    continue

                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                detections.append({
                    "type": weapon_type,
                    "raw": raw_name,
                    "conf": conf,
                    "box": (x1, y1, x2, y2)
                })

        if debug:
            return detections, raw_dump
        return detections

    def annotate(self, frame, detections, fps=None, active_alerters=0):
        """Draw bounding boxes, labels, and stats overlay on frame."""
        annotated = frame.copy()
        
        for det in detections:
            x1, y1, x2, y2 = det["box"]
            color = settings.CLASS_COLORS.get(det["raw"].lower(), settings.DEFAULT_COLOR)
            conf_pct = det["conf"] * 100
            
            # Draw box
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 3)
            
            # Draw label
            label = f"{det['type'].upper()} {conf_pct:.1f}%"
            # Add tracker ID if present
            if 'track_id' in det:
                label += f" ID:{det['track_id']}"
                
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
            cv2.rectangle(annotated, (x1, max(0, y1 - th - 14)), (x1 + tw + 10, y1), color, -1)
            cv2.putText(annotated, label, (x1 + 5, y1 - 7),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
                        
            # Confidence bar
            bar_len = int((x2 - x1) * det["conf"])
            cv2.rectangle(annotated, (x1, y2 + 4), (x1 + bar_len, y2 + 12), color, -1)
            cv2.rectangle(annotated, (x1, y2 + 4), (x2, y2 + 12), color, 1)

        # Draw overlays
        if fps is not None:
             cv2.putText(annotated, f"FPS: {fps:.1f}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        
        # Detection count overlay
        if detections:
            cv2.putText(annotated, f"WEAPONS DETECTED: {len(detections)}",
                        (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
                        
        return annotated
