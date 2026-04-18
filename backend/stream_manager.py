import cv2
import time
import logging
import threading
import os
from collections import deque
from pathlib import Path

logger = logging.getLogger("stream_manager")

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tiff"}


class StreamManager:
    def __init__(self, source):
        self.source = source
        self.cap = None
        self.running = False
        self.is_file = False
        self.is_image = False          # still image source
        self.image_frame = None        # cached still
        self.is_browser = False
        self.fps = 30.0
        self.frame_delay = 1.0 / 30.0
        self.frame_queue = deque(maxlen=5)

        self.set_source(source)
        self.lock = threading.Lock()

    def set_source(self, source):
        self.source = source
        self.is_file = False
        self.is_image = False
        self.image_frame = None
        self.is_browser = False

        if str(source).lower() == "browser":
            self.is_browser = True
            return

        # Try to parse as integer (webcam index)
        try:
            self.source = int(self.source)
        except ValueError:
            self.is_file = True
            # Detect a still image vs video
            ext = Path(str(self.source)).suffix.lower()
            if ext in IMAGE_EXTS:
                self.is_image = True
            
        
    def push_frame(self, frame):
        """Used by the WebSocket endpoint to inject frames."""
        if self.is_browser and self.running:
            self.frame_queue.append(frame)
            
    def start(self):
        with self.lock:
            if self.running:
                return True

            if self.is_browser:
                self.frame_queue.clear()
                self.fps = 30.0
                self.running = True
                logger.info("Started Browser Camera Queue")
                return True

            # Still image — load once, replay as a 10-fps stream
            if self.is_image:
                img = cv2.imread(str(self.source))
                if img is None:
                    logger.error(f"Failed to read image: {self.source}")
                    return False
                self.image_frame = img
                self.fps = 10.0
                self.frame_delay = 1.0 / 10.0
                self.running = True
                logger.info(f"Opened still image {self.source} ({img.shape[1]}x{img.shape[0]})")
                return True

            self.cap = cv2.VideoCapture(self.source)
            if not self.cap.isOpened():
                if self.is_file:
                    self.cap = cv2.VideoCapture(self.source, cv2.CAP_ANY)
                else:
                    self.cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)

            if not self.cap.isOpened():
                logger.error(f"Failed to open source: {self.source}")
                return False

            if self.is_file:
                self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
                self.frame_delay = 1.0 / self.fps
                logger.info(f"Opened file {self.source} @ {self.fps} FPS")
            else:
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
                logger.info(f"Opened camera {self.source}")

            self.running = True
            return True

    def read(self):
        """Read frame with optional file pacing."""
        if not self.running:
            return False, None

        if self.is_browser:
            if len(self.frame_queue) > 0:
                return True, self.frame_queue.popleft()
            return False, None

        # Still image: return the same frame on every read, throttled
        if self.is_image:
            time.sleep(self.frame_delay)
            return (self.image_frame is not None), (
                self.image_frame.copy() if self.image_frame is not None else None
            )

        if self.cap is None:
            return False, None

        if self.is_file:
            ret, frame = self.cap.read()
            if not ret:
                logger.info("End of file reached. Looping…")
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ret, frame = self.cap.read()
            return ret, frame

        return self.cap.read()
        
    def stop(self):
        with self.lock:
            self.running = False
            if self.cap is not None:
                self.cap.release()
                self.cap = None
            logger.info("Stream Manager stopped.")
